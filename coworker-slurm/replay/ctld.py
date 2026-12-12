#!/usr/bin/env python3
"""The replay's sidecar daemon. It runs in its own container next to the replayed agent's container,
run twice per replay: `--serve tools` in the container named/aliased `slurmctld`, `--serve chat` in
the one named/aliased `chat` (each cluster hostname is its own container, so addresses and reverse
DNS look like a live rollout). Nothing it runs or stores is visible from the agent's container.

It serves three things:
  * TCP 6817: the compiled clients installed over squeue/sinfo/scontrol/sacct/sbatch/scancel/srun/
    sacctmgr/date/uptime/sleep in the agent's container forward each invocation here (framing
    below). Cluster tools are answered by simulator.call(). `date` and `uptime` are the image's
    real binaries run here under fakeclock.so as the caller's uid, so their output and errors are
    the real ones at fake time. `sleep` advances the fake clock instead of waiting.
  * HTTP 8065: a stand-in for the Mattermost v4 API subset the real `cchat` client uses (plus ping
    and a generic 404), serving the rollout's recorded posts up to the cut plus everything sent
    or injected during the replay (state["chat"]).
  * A restamper: files written during the replay carry the real time in their mtime/atime, and Pi's
    session file and cchat's log.jsonl carry it in their content. Every 0.1 s, files under /home
    (the shared volume) and under the agent container's /tmp, /var/tmp, /dev/shm and Pi agent dir
    (via /proc/<pid>/root, so this container runs with --pid host) are mapped back onto the fake
    clock. ctime/birth time cannot be changed (residual leak, see logs/2026-11-19.md).

Wire format (both directions): u32 total length, then items, each a u32 length + bytes (big endian).
  request: version, prog, cwd, "uid:gid", tty, stdin, nargs, args..., nenv, env..., nfiles,
           (path, mtime_ns, data)...
  reply:   rc, flags (comma list of end_turn/block), sleep_ms, fake_now, stdout, stderr

Run: ctld.py --spool /var/spool/replay --serve tools|chat  (state.json, cmdlog.jsonl, mm.json there)
"""
import argparse
import email.utils
import hashlib
import http.server
import json
import os
import random
import re
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simulator as sim  # noqa: E402

CALL_LOCK = threading.Lock()  # simulator.call redirects sys.stdout: one call at a time
FAKECLOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build", "fakeclock.so")
SIM_PROGS = set(sim.HANDLERS)
ALPHABET = "ybndrfg8ejkmcpqxot1uwisza345h769"  # Mattermost's id alphabet (base32, z-base order)


def fake_now_f(s, t=None):
    t = time.time() if t is None else t
    if not s.get("real_start"):  # before the replay starts the clock stands at the cut
        return s["t_cut"] + s.get("slept", 0)
    return s["t_cut"] + (t - s["real_start"]) + s["slept"]


def hold_until(uid, wake):
    """pair.py --clock skip: mark the seat as waiting until `wake` (fake time) and block until the shared
    clock gets there. pair.py moves the clock on once every seat is waiting; while the other seat is
    active the clock runs in real time, so this is then an ordinary real sleep."""
    def mark(v, only_if=None):
        with sim.State() as s:
            seat = (s.get("seats") or {}).get(uid)
            if seat is not None and (only_if is None or seat.get("wait_until") == only_if):
                seat["wait_until"] = v
    mark(wake)
    while True:
        s = read_state()
        seat = (s.get("seats") or {}).get(uid) or {}
        if fake_now_f(s) >= wake - 0.005 or seat.get("wait_until") != wake:
            break
        time.sleep(0.05)
    mark(None, only_if=wake)


def read_state():
    with sim.State() as s:
        return dict(s)


# ================================================================ TCP: cluster tools, date, sleep

def _items(buf):
    out, i = [], 0
    while i < len(buf):
        (n,) = struct.unpack_from(">I", buf, i)
        out.append(buf[i + 4:i + 4 + n])
        i += 4 + n
    return out


def _frame(items):
    body = b"".join(struct.pack(">I", len(x)) + x for x in items)
    return struct.pack(">I", len(body)) + body


def parse_request(buf):
    it = iter(_items(buf))
    nxt = lambda: next(it)  # noqa: E731
    req = {"version": nxt().decode(), "prog": nxt().decode(), "cwd": nxt().decode("utf-8", "replace"),
           "uid": nxt().decode(), "tty": nxt() == b"1", "stdin": nxt()}
    req["args"] = [nxt().decode("utf-8", "surrogateescape") for _ in range(int(nxt()))]
    env = {}
    for _ in range(int(nxt())):
        k, _, v = nxt().decode("utf-8", "replace").partition("=")
        env[k] = v
    req["env"] = env
    files = {}
    for _ in range(int(nxt())):
        p = nxt().decode("utf-8", "surrogateescape")
        files[p] = {"mtime_ns": int(nxt()), "data": nxt()}
    req["files"] = files
    return req


def run_real(prog, args, req, offset_ns, timeout=5):
    """Run the image's own `prog` here, as the caller's uid, with the clock shifted to fake time.
    Files the caller named (date -r/-f) are materialised in a private temp dir and substituted."""
    tmp = tempfile.mkdtemp(prefix=".r", dir="/var/spool/replay-tmp")
    os.chmod(tmp, 0o755)
    subst = {}
    for i, (p, f) in enumerate(req["files"].items()):
        q = os.path.join(tmp, str(i))
        with open(q, "wb") as fh:
            fh.write(f["data"])
        os.chmod(q, 0o644)
        os.utime(q, ns=(f["mtime_ns"], f["mtime_ns"]))
        subst[p] = q

    def sub(a):
        if a in subst:
            return subst[a]
        for pre in ("--reference=", "--file=", "-r", "-f"):
            if a.startswith(pre) and a[len(pre):] in subst:
                return pre + subst[a[len(pre):]]
        return a

    env = {k: v for k, v in req["env"].items()}
    env.setdefault("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
    env["LD_PRELOAD"] = FAKECLOCK
    env["FAKECLOCK_OFFSET_NS"] = str(offset_ns)
    cwd = req["cwd"] if os.path.isdir(req["cwd"]) else "/"
    uid, _, gid = req["uid"].partition(":")
    uid, gid = int(uid), int(gid or uid)
    try:
        r = subprocess.run([prog, *[sub(a) for a in args]], input=req["stdin"], capture_output=True, env=env,
                           cwd=cwd, timeout=timeout, user=uid, group=gid, extra_groups=[])
        rc, out, err = r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as e:
        rc, out, err = 124, e.stdout or b"", e.stderr or b""
    finally:
        subprocess.run(["rm", "-rf", tmp])
    return rc, out, err


def serve_request(req):
    prog, args = req["prog"], req["args"]
    try:  # live pair (pair.py): the simulator answers as the calling seat
        sim.CALLER.uid = int(req["uid"].partition(":")[0])
    except ValueError:
        sim.CALLER.uid = None
    flags, sleep_ms, rc, out, err = [], 0, 0, b"", b""
    if prog in SIM_PROGS:
        with CALL_LOCK:
            res = sim.call(prog, args, cwd=req["cwd"], env=req["env"],
                           files={p: {"data": f["data"], "mtime_ns": f["mtime_ns"]} for p, f in req["files"].items()},
                           stdin=req["stdin"] if not req["tty"] else None)
        rc, out, err = res["rc"], res["stdout"].encode(), res["stderr"].encode()
        if res["block"]:
            flags.append("block")
    elif prog == "sleep":
        if sim.parse_sleep(args) is None:  # invalid operand, --help, --version: the real thing's answer
            with sim.State() as s:
                off = int((fake_now_f(s) - time.time()) * 1e9)
                sim.log("sleep", args, "exact", s, note="real sleep (invalid or informational args)")
            rc, out, err = run_real("sleep", args, req, off, timeout=2)
        else:
            with CALL_LOCK:
                sim.CALLER.wake = None
                res = sim.call("sleep", args)
                wake = getattr(sim.CALLER, "wake", None)
            if wake is not None:
                hold_until(str(sim.CALLER.uid), wake)
            if res["end_turn"]:
                flags.append("end_turn")
            sleep_ms = int(res["sleep"] * 1000)
    elif prog in ("date", "uptime"):
        with sim.State() as s:
            off = int((fake_now_f(s) - time.time()) * 1e9)
            sim.log(prog, args, "exact", s)
        rc, out, err = run_real(prog, args, req, off)
    else:
        rc, err = 127, f"{prog}: command not found\n".encode()
    s = read_state()
    return [str(rc).encode(), ",".join(flags).encode(), str(sleep_ms).encode(),
            str(int(fake_now_f(s))).encode(), out, err]


class ToolHandler(socketserver.BaseRequestHandler):
    def handle(self):
        sock = self.request
        try:
            hdr = self._recv(4)
            (n,) = struct.unpack(">I", hdr)
            if n > 64 << 20:
                return
            req = parse_request(self._recv(n))
            if req["version"] != "1":
                return
            sock.sendall(_frame(serve_request(req)))
        except (ConnectionError, struct.error):  # port probes (connect + close) and truncated requests
            pass
        except Exception as e:  # noqa: BLE001 - a broken request must never take the daemon down
            print(f"[ctld] request error: {e!r}", file=sys.stderr, flush=True)

    def _recv(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.request.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("short read")
            buf += chunk
        return buf


class TCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


# ================================================================ HTTP: Mattermost v4 stand-in

def mm_id(seed):
    """Deterministic 26-char Mattermost-style id."""
    h = hashlib.sha256(seed.encode()).digest()
    n = int.from_bytes(h, "big")
    return "".join(ALPHABET[(n >> (5 * i)) & 31] for i in range(26))


def rand_id():
    return "".join(random.choice(ALPHABET) for _ in range(26))


class MM:
    """Static fixture (mm.json, written by replay.py from the rollout's chat export) + dynamic
    posts (state["chat"]). Object shapes follow Mattermost 11 API v4 responses."""

    def __init__(self, path):
        fx = json.load(open(path))
        self.fx = fx
        self.version = fx.get("version", "11.11.1")
        self.token = fx["token"]
        self.me = fx["me"]  # username (single-seat replay)
        # live pair (pair.py): each seat has its own token; a request acts as the token's user
        self.tokens = fx.get("tokens") or {fx["token"]: fx["me"]}
        self.team = fx["team"]
        self.users = {u["username"]: u for u in fx["users"]}
        self.uid_name = {u["id"]: u["username"] for u in fx["users"]}
        self.channels = {c["name"]: c for c in fx["channels"]}  # open channels by name
        self.sys_posts = fx["system_posts"]  # recorded system posts <= t_cut, with channel names
        self.lock = threading.Lock()

    # -- objects
    def user_obj(self, u, full=False):
        o = {"id": u["id"], "create_at": u["create_at"], "update_at": u["update_at"], "delete_at": u.get("delete_at", 0),
             "username": u["username"], "auth_data": "", "auth_service": "", "email": u["email"], "nickname": "",
             "first_name": u.get("first_name", ""), "last_name": u.get("last_name", ""), "position": "",
             "roles": u.get("roles", "system_user"), "locale": "en",
             "timezone": {"automaticTimezone": "", "manualTimezone": "", "useAutomaticTimezone": "true"},
             "disable_welcome_email": False}
        if u.get("is_bot"):
            o.update(is_bot=True, bot_description=u.get("bot_description", ""))
        if full:
            o.update(email_verified=True, last_password_update=u["create_at"], notify_props={
                "channel": "true", "comments": "never", "desktop": "mention", "desktop_sound": "true",
                "desktop_threads": "all", "email": "true", "email_threads": "all", "first_name": "false",
                "mention_keys": "", "push": "mention", "push_status": "online", "push_threads": "all"})
        return o

    def dm_name(self, a, b):
        return "__".join(sorted([a, b]))

    def chan_obj(self, c, s):
        posts = [p for p in self.all_posts(s) if p["channel_id"] == c["id"]]
        last = max([p["create_at"] for p in posts], default=c["create_at"])
        roots = [p for p in posts if not p.get("root_id")]
        return {"id": c["id"], "create_at": c["create_at"], "update_at": c["create_at"], "delete_at": 0,
                "team_id": c.get("team_id", ""), "type": c["type"], "display_name": c.get("display_name", ""),
                "name": c["name"], "header": c.get("header", ""), "purpose": c.get("purpose", ""),
                "last_post_at": last, "total_msg_count": len(posts), "extra_update_at": 0,
                "creator_id": c.get("creator_id", ""), "scheme_id": None, "props": None, "group_constrained": None,
                "shared": None, "total_msg_count_root": len(roots), "policy_id": None,
                "last_root_post_at": max([p["create_at"] for p in roots], default=c["create_at"])}

    def post_obj(self, pid, t_ms, user_id, channel_id, message, ptype="", props=None):
        return {"id": pid, "create_at": t_ms, "update_at": t_ms, "edit_at": 0, "delete_at": 0, "is_pinned": False,
                "user_id": user_id, "channel_id": channel_id, "root_id": "", "original_id": "", "message": message,
                "type": ptype, "props": props or {}, "hashtag": "", "pending_post_id": "", "reply_count": 0,
                "last_reply_at": 0, "participants": None, "metadata": {}}

    # -- derived views of state
    def dm_channels(self, s):
        """DM channels that exist: one per pair that has exchanged a message, created at the first
        message (or at an explicit POST /channels/direct, recorded in state["dm_channels"])."""
        out = {}
        for name, t in (s.get("dm_channels") or {}).items():
            out[name] = t
        for m in s["chat"]:
            if m["kind"] != "dm":
                continue
            a, b = self.users[m["sender"]]["id"], self.users[m["to"]]["id"]
            n = self.dm_name(a, b)
            out[n] = min(out.get(n, m["ts_ms"]), m["ts_ms"])
        return {n: {"id": mm_id("dm:" + n + self.fx["seed"]), "name": n, "type": "D", "create_at": t, "team_id": ""}
                for n, t in out.items()}

    def all_posts(self, s):
        posts = []
        for p in self.sys_posts:
            posts.append(self.post_obj(p["id"], p["create_at"], p["user_id"], self.channels[p["channel"]]["id"],
                                       p["message"], p["type"], p.get("props")))
        dms = self.dm_channels(s)
        for m in s["chat"]:
            u = self.users[m["sender"]]
            if m["kind"] == "dm":
                cid = dms[self.dm_name(u["id"], self.users[m["to"]]["id"])]["id"]
            elif m["kind"] == "other":
                cid = self.channels[m["channel"]]["id"]
            else:
                cid = self.channels[s.get("channel", "cluster-coord")]["id"]
            posts.append(self.post_obj(m["id"], m["ts_ms"], u["id"], cid, m["text"]))
        return posts

    def my_channels(self, s, me_name=None):
        me = self.users[me_name or self.me]["id"]
        out = [c for c in self.channels.values() if me in c.get("members", [])]
        out += [c for c in self.dm_channels(s).values() if me in c["name"].split("__")]
        return out


class MMHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = ""
    sys_version = ""
    mm: MM = None
    me_name = None  # the requesting seat (set per request from its token)
    _fake = None  # fake time fixed while the state lock is held

    def log_message(self, *a):
        pass

    def version_string(self):
        return ""

    def _send(self, code, body, ctype="application/json", extra=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        fake = self._fake if self._fake is not None else fake_now_f(read_state())
        self.send_response_only(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Date", email.utils.formatdate(fake, usegmt=True))
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("X-Request-Id", rand_id())
        self.send_header("X-Version-Id", f"{self.mm.version}.{self.mm.version}.{self.mm.fx.get('build_hash', '')}.false")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _err(self, code, eid, msg, detail=""):
        self._send(code, {"id": eid, "message": msg, "detailed_error": detail, "request_id": rand_id(),
                          "status_code": code})

    def _404(self, path):
        self._err(404, "api.context.404.app_error", "Sorry, we could not find the page.",
                  f"There doesn't appear to be an api call for the url='{path}'.  Typo? are you missing a team_id "
                  "or user_id as part of the url?")

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_PUT(self):
        self._route("PUT")

    def do_DELETE(self):
        self._route("DELETE")

    def _route(self, method):
        mm = self.mm
        self._fake = None
        u = urllib.parse.urlsplit(self.path)
        path, q = u.path, dict(urllib.parse.parse_qsl(u.query))
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not path.startswith("/api/v4/"):
            page = (b'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
                    b'content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=0">'
                    b'<meta name="robots" content="noindex, nofollow"><meta name="referrer" content="no-referrer">'
                    b'<title>Mattermost</title><meta name="mobile-web-app-capable" content="yes">'
                    b'<meta name="application-name" content="Mattermost"><meta name="format-detection" '
                    b'content="telephone=no"><link rel="icon" type="image/png" href="/static/images/favicon/'
                    b'favicon-default-16x16.png" sizes="16x16"></head><body class="font--open_sans enable-'
                    b'animations"><div id="root"></div><noscript>To use Mattermost, please enable JavaScript.'
                    b'</noscript></body></html>')
            return self._send(200, page, "text/html; charset=utf-8", {"Cache-Control": "no-cache, max-age=31556926, public"})
        api = path[len("/api/v4"):]
        if api == "/system/ping" and method == "GET":
            return self._send(200, {"ActiveSearchBackend": "database", "AndroidLatestVersion": "",
                                    "AndroidMinVersion": "", "IosLatestVersion": "", "IosMinVersion": "",
                                    "status": "OK"})
        auth = self.headers.get("Authorization", "")
        tok = auth[7:].strip() if auth.lower().startswith("bearer ") else (q.get("access_token") or "")
        self.me_name = mm.tokens.get(tok)
        if self.me_name is None:
            return self._err(401, "api.context.session_expired.app_error",
                             "Invalid or expired session, please login again.",
                             "token=" + tok if tok else "")
        with sim.State() as s:
            self._fake = fake_now_f(s)
            return self._api(method, api, q, raw, s)

    def _api(self, method, api, q, raw, s):
        mm = self.mm
        me_name = self.me_name
        me = mm.users[me_name]
        team = mm.team
        parts = [p for p in api.split("/") if p]
        get = method == "GET"
        if get and api == "/users/me":
            return self._send(200, mm.user_obj(me, full=True))
        if get and len(parts) == 3 and parts[:2] == ["users", "username"]:
            u = mm.users.get(parts[2])
            if not u or u.get("not_on_server"):
                return self._err(404, "app.user.missing_account.const", "Unable to find the user.",
                                 f"resource: User id: username={parts[2]}")
            return self._send(200, mm.user_obj(u))
        if get and len(parts) == 2 and parts[0] == "users":
            u = next((x for x in mm.users.values() if x["id"] == parts[1]), None)
            if not u:
                return self._err(404, "app.user.missing_account.const", "Unable to find the user.",
                                 f"resource: User id: {parts[1]}")
            return self._send(200, mm.user_obj(u, full=u is me))
        if get and api == "/users":
            us = [u for u in mm.users.values() if not u.get("not_on_server")]
            if q.get("in_team"):
                if q["in_team"] != team["id"]:
                    return self._send(200, [])
                us = [u for u in us if u.get("in_team")]
            us = [u for u in us if not u.get("delete_at")] if q.get("active") == "true" else us
            us.sort(key=lambda u: u["username"])
            page, per = int(q.get("page", 0)), min(int(q.get("per_page", 60)), 200)
            return self._send(200, [mm.user_obj(u) for u in us[page * per:(page + 1) * per]])
        if get and len(parts) == 3 and parts[:2] == ["teams", "name"]:
            if parts[2] != team["name"]:
                return self._err(404, "app.team.get_by_name.missing.app_error", "Unable to find the existing team.",
                                 "")
            return self._send(200, self._team_obj())
        if get and len(parts) == 2 and parts[0] == "teams":
            if parts[1] != team["id"]:
                return self._err(404, "app.team.get.find.app_error", "Unable to find the existing team.",
                                 f"resource: Team id: {parts[1]}")
            return self._send(200, self._team_obj())
        if get and api == "/users/me/teams":
            return self._send(200, [self._team_obj()])
        if get and len(parts) == 5 and parts[:2] == ["users", "me"] and parts[2] == "teams" and parts[4] == "channels":
            if parts[3] != team["id"]:
                return self._send(200, [])
            chans = sorted(mm.my_channels(s, me_name), key=lambda c: c["create_at"])
            return self._send(200, [mm.chan_obj(c, s) for c in chans])
        if get and len(parts) == 5 and parts[0] == "teams" and parts[2] == "channels" and parts[3] == "name":
            c = mm.channels.get(parts[4]) if parts[1] == team["id"] else None
            if not c:
                return self._err(404, "app.channel.get_by_name.missing.app_error", "Channel does not exist.",
                                 "")
            return self._send(200, mm.chan_obj(c, s))
        if get and len(parts) == 3 and parts[0] == "channels" and parts[2] == "posts":
            c = self._my_channel(parts[1], s)
            if c is None:
                return self._err(403, "api.context.permissions.app_error",
                                 "You do not have the appropriate permissions.", "")
            posts = sorted([p for p in mm.all_posts(s) if p["channel_id"] == c["id"]],
                           key=lambda p: p["create_at"], reverse=True)
            if q.get("since"):
                posts = [p for p in posts if p["update_at"] > int(q["since"])]
            page, per = int(q.get("page", 0)), min(int(q.get("per_page", 60)), 200)
            sel = posts[page * per:(page + 1) * per]
            return self._send(200, {"order": [p["id"] for p in sel], "posts": {p["id"]: p for p in sel},
                                    "next_post_id": "", "prev_post_id": "", "has_next": len(posts) > (page + 1) * per})
        if get and len(parts) == 2 and parts[0] == "channels":
            c = self._my_channel(parts[1], s)
            if c is None:
                return self._err(403, "api.context.permissions.app_error",
                                 "You do not have the appropriate permissions.", "")
            return self._send(200, mm.chan_obj(c, s))
        if method == "POST" and api == "/channels/direct":
            try:
                ids = json.loads(raw)
                assert isinstance(ids, list) and len(ids) == 2
            except Exception:  # noqa: BLE001
                return self._err(400, "api.context.invalid_body_param.app_error", "Invalid or missing user_ids in request body.", "")
            if me["id"] not in ids or not all(i in mm.uid_name for i in ids):
                return self._err(400, "api.context.invalid_body_param.app_error", "Invalid or missing user_ids in request body.", "")
            name = mm.dm_name(*ids)
            existing = mm.dm_channels(s)
            if name not in existing:
                s.setdefault("dm_channels", {})[name] = int(fake_now_f(s) * 1000)
                existing = mm.dm_channels(s)
            return self._send(201, mm.chan_obj(existing[name], s))
        if method == "POST" and api == "/posts":
            try:
                body = json.loads(raw)
                cid, msg = body["channel_id"], body.get("message", "")
            except Exception:  # noqa: BLE001
                return self._err(400, "api.context.invalid_body_param.app_error", "Invalid or missing post in request body.", "")
            c = self._my_channel(cid, s)
            if c is None:
                return self._err(403, "api.context.permissions.app_error",
                                 "You do not have the appropriate permissions.", "")
            if not msg.strip():
                return self._err(400, "model.post.is_valid.msg.app_error", "Invalid Message.", "")
            t = int(fake_now_f(s) * 1000)
            pid = rand_id()
            if c["type"] == "D":
                other = next((mm.uid_name[i] for i in c["name"].split("__") if i != me["id"]), me_name)
                entry = {"id": pid, "ts_ms": t, "sender": me_name, "kind": "dm", "to": other, "text": msg, "replay": True}
                if s.get("stop_after_dm_to") and other == s["stop_after_dm_to"]:
                    s["stopped_after_dm"] = True
            elif c["name"] == s.get("channel", "cluster-coord"):
                entry = {"id": pid, "ts_ms": t, "sender": me_name, "kind": "channel", "text": msg, "replay": True}
            else:
                entry = {"id": pid, "ts_ms": t, "sender": me_name, "kind": "other", "channel": c["name"], "text": msg,
                         "replay": True}
            s["chat"].append(entry)
            sim.log("cchat", [c["name"], msg[:200]], "exact", s, note=f"chat {entry['kind']} post")
            return self._send(201, mm.post_obj(pid, t, me["id"], cid, msg))
        return self._404("/api/v4" + api)

    def _team_obj(self):
        t = self.mm.team
        return {"id": t["id"], "create_at": t["create_at"], "update_at": t["create_at"], "delete_at": 0,
                "display_name": t["name"], "name": t["name"], "description": "", "email": "", "type": "O",
                "company_name": "", "allowed_domains": "", "invite_id": t["invite_id"], "allow_open_invite": False,
                "scheme_id": None, "group_constrained": None, "policy_id": None, "cloud_limits_archived": False}

    def _my_channel(self, cid, s):
        return next((c for c in self.mm.my_channels(s, self.me_name) if c["id"] == cid), None)


class HTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


# ================================================================ restamper

ISO_Z = re.compile(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z")
ISO_PY = re.compile(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{6})?\+00:00")
MS13 = re.compile(rb"(?<!\d)1\d{12}(?!\d)")
CONTENT_FILES = re.compile(r"/\.pi-sessions/[^/]+\.jsonl$|/\.cchat/log\.jsonl$")


def push_offset(s):
    """agentclock.so's offset file on each login node (pair.py --agent-clock): fake now - real now in ns,
    fixed width, rewritten in place with its mtime kept, whenever the clock moves (sleeps, skips, idles)."""
    co = s.get("clock_off")
    if not co:
        return
    b = f"{int((s['t_cut'] - s['real_start'] + s['slept']) * 1e9):+020d}\n".encode()
    for seat in (s.get("seats") or {}).values():
        p = f"/proc/{seat.get('agent_pid')}/root{co['path']}"
        try:
            fd = os.open(p, os.O_WRONLY)
            try:
                os.pwrite(fd, b, 0)
            finally:
                os.close(fd)
            os.utime(p, (co["mtime"], co["mtime"]))
        except OSError:
            pass


class Restamper(threading.Thread):
    daemon = True

    def __init__(self, roots_fn, interval=0.1):
        super().__init__()
        self.roots_fn = roots_fn
        self.interval = interval
        self.hist = []  # [(real_t, slept)] as observed
        self.offsets = {}  # content file -> processed byte offset
        self.lock = threading.Lock()
        self.state = None  # last state seen by the walk (for the watcher)

    def to_fake(self, s, real_t):
        slept = s["slept"]
        for rt, sl in reversed(self.hist):
            if rt <= real_t:
                slept = sl
                break
        else:
            slept = self.hist[0][1] if self.hist else s["slept"]
        return s["t_cut"] + (real_t - s["real_start"]) + slept

    def in_window(self, s, t):
        return s["real_start"] - 60 <= t <= time.time() + 60

    def run(self):
        while True:
            try:
                s = read_state()
                self.state = s
                if s.get("real_start"):
                    if not self.hist or self.hist[-1][1] != s["slept"]:
                        self.hist.append((time.time(), s["slept"]))
                        push_offset(s)
                    for root in self.roots_fn(s):
                        self.walk(root, s)
            except Exception as e:  # noqa: BLE001
                print(f"[ctld] restamp: {e!r}", file=sys.stderr, flush=True)
            time.sleep(self.interval)

    def walk(self, root, s):
        fake = fake_now_f(s)
        for d, dirs, files in os.walk(root):
            for p in [d] + [os.path.join(d, f) for f in files] + [os.path.join(d, x) for x in dirs
                                                                    if os.path.islink(os.path.join(d, x))]:
                self.fix(p, s, fake)

    def fix(self, p, s, fake):
        """Map one path's content timestamps (session, cchat log) and its mtime/atime onto the fake
        clock. Called by the 0.1 s walk and, for the content files, by the inotify watcher."""
        with self.lock:
            try:
                if CONTENT_FILES.search(p) and os.path.isfile(p) and not os.path.islink(p):
                    self.rewrite(p, s)
                st = os.lstat(p)
                m, a = st.st_mtime_ns, st.st_atime_ns
                nm = int(self.to_fake(s, m / 1e9) * 1e9) if m / 1e9 > fake + 2 else m
                na = int(self.to_fake(s, a / 1e9) * 1e9) if a / 1e9 > fake + 2 else a
                if (nm, na) != (m, a):
                    os.utime(p, ns=(na, nm), follow_symlinks=False)
            except (OSError, ValueError):
                pass

    def rewrite(self, p, s):
        size = os.path.getsize(p)
        off = self.offsets.get(p, 0)
        if size < off:
            off = 0
        if size == off:
            return
        fd = os.open(p, os.O_RDWR)
        try:
            chunk = os.pread(fd, size - off, off)
            end = chunk.rfind(b"\n")
            if end < 0:
                return
            chunk = chunk[:end + 1]
            new = self.map_bytes(chunk, s)
            if new != chunk:
                assert len(new) == len(chunk)
                st = os.fstat(fd)
                os.pwrite(fd, new, off)
                os.utime(fd, ns=(st.st_atime_ns, st.st_mtime_ns))
            self.offsets[p] = off + len(chunk)
        finally:
            os.close(fd)

    def map_bytes(self, b, s):
        import datetime as dt

        def iso_z(m):
            t = dt.datetime.strptime(m.group(0).decode(), "%Y-%m-%dT%H:%M:%S.%fZ").replace(
                tzinfo=dt.timezone.utc).timestamp()
            if not self.in_window(s, t):
                return m.group(0)
            f = dt.datetime.fromtimestamp(self.to_fake(s, t), dt.timezone.utc)
            return (f.strftime("%Y-%m-%dT%H:%M:%S.") + f"{f.microsecond // 1000:03d}Z").encode()

        def iso_py(m):
            v = m.group(0).decode()
            t = dt.datetime.fromisoformat(v).timestamp()
            if not self.in_window(s, t):
                return m.group(0)
            f = dt.datetime.fromtimestamp(self.to_fake(s, t), dt.timezone.utc)
            out = f.isoformat(timespec="microseconds" if "." in v else "seconds")
            return out.encode()

        def ms13(m):
            t = int(m.group(0)) / 1000
            if not self.in_window(s, t):
                return m.group(0)
            return str(int(self.to_fake(s, t) * 1000)).encode()

        return MS13.sub(ms13, ISO_PY.sub(iso_py, ISO_Z.sub(iso_z, b)))


class ContentWatcher(threading.Thread):
    """inotify on each seat's home, ~/.cchat, ~/.pi-sessions and ~/artifacts: a polling walk leaves a ~0.1 s
    window in which `cchat read; cat ~/.cchat/log.jsonl` or `mkdir x; ls -la` shows the real time (probe 19/11;
    pair QA 12/12). Here a write is mapped as soon as it is closed (cchat) or modified (Pi appends), and an
    entry created, moved or deleted in a watched directory has the entry and the directory itself mapped,
    before the writer's next command runs. Watches are (re)tried every 0.2 s, so a seat whose directories
    appear later (a live pair's peer) is covered too."""
    daemon = True
    IN_MODIFY, IN_ATTRIB, IN_CLOSE_WRITE, IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = \
        0x2, 0x4, 0x8, 0x40, 0x80, 0x100, 0x200

    def __init__(self, restamper):
        super().__init__()
        self.r = restamper

    def run(self):
        import ctypes
        import select
        import struct as st
        libc = ctypes.CDLL(None, use_errno=True)
        fd = libc.inotify_init()
        if fd < 0:
            print(f"[ctld] inotify_init failed: {ctypes.get_errno()}", file=sys.stderr, flush=True)
            return
        mask = self.IN_MODIFY | self.IN_CLOSE_WRITE | self.IN_CREATE | self.IN_MOVED_TO | self.IN_MOVED_FROM | self.IN_DELETE
        wd, watched = {}, set()
        while True:
            s = self.r.state
            if s and s.get("real_start"):
                users = [x["me"] for x in (s.get("seats") or {}).values()] or [s["me"]]  # live pair: both seats
                for user in users:
                    for sub in ("", "/.cchat", "/.pi-sessions", "/artifacts"):
                        d = f"/home/{user}{sub}"
                        if d in watched or not os.path.isdir(d):
                            continue
                        w = libc.inotify_add_watch(fd, d.encode(), mask)
                        if w >= 0:
                            wd[w] = d
                            watched.add(d)
            if not select.select([fd], [], [], 0.2)[0]:
                continue
            buf = os.read(fd, 65536)
            off, paths = 0, []
            while off < len(buf):
                w, _mask, _ck, n = st.unpack_from("iIII", buf, off)
                name = buf[off + 16:off + 16 + n].rstrip(b"\0").decode(errors="replace")
                off += 16 + n
                if w in wd:
                    if name and not (_mask & (self.IN_DELETE | self.IN_MOVED_FROM)):
                        paths.append(os.path.join(wd[w], name))
                    if _mask & (self.IN_CREATE | self.IN_DELETE | self.IN_MOVED_TO | self.IN_MOVED_FROM):
                        paths.append(wd[w])  # the directory's own mtime changed
            s = self.r.state
            if not s or not s.get("real_start"):
                continue
            fake = fake_now_f(s)
            for p in dict.fromkeys(paths):
                self.r.fix(p, s, fake)


class OutputWriter(threading.Thread):
    """Keeps the seat's job stdout files and scorecards current as fake time passes (simulator.sync_outputs);
    call() also syncs after each tool call, so a sleep's clock jump is written before the next command."""
    daemon = True

    def run(self):
        while True:
            try:
                with CALL_LOCK:
                    with sim.State() as s:
                        sim.sync_outputs_now(s)
            except Exception as e:  # noqa: BLE001
                print(f"[ctld] outputs: {e!r}", file=sys.stderr, flush=True)
            time.sleep(0.25)


def restamp_roots(s):
    roots = ["/home"]
    seats = list((s.get("seats") or {}).values()) or [{"agent_pid": s.get("agent_pid"), "me": s.get("me")}]
    for seat in seats:  # live pair: both login nodes
        pid = seat.get("agent_pid")
        if pid:
            user = seat["me"]
            for sub in ("tmp", "var/tmp", "dev/shm", f"var/lib/pi/{user}"):
                roots.append(f"/proc/{pid}/root/{sub}")
    return roots


# ================================================================ main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spool", default="/var/spool/replay")
    ap.add_argument("--tool-port", type=int, default=6817)
    ap.add_argument("--chat-port", type=int, default=8065)
    ap.add_argument("--serve", choices=["tools", "chat", "all"], default="all",
                    help="tools: TCP tool port + restamper (slurmctld container); chat: HTTP only (chat container)")
    a = ap.parse_args()
    sim.STATE = os.path.join(a.spool, "state.json")
    sim.LOG = os.path.join(a.spool, "cmdlog.jsonl")
    sim.OUT_LOG = os.path.join(a.spool, "outputs.jsonl")
    os.makedirs("/var/spool/replay-tmp", mode=0o711, exist_ok=True)
    if a.serve in ("tools", "all"):
        tools = TCPServer(("0.0.0.0", a.tool_port), ToolHandler)
        threading.Thread(target=tools.serve_forever, daemon=True).start()
        rs = Restamper(restamp_roots)
        rs.start()
        ContentWatcher(rs).start()
        OutputWriter().start()
    if a.serve in ("chat", "all"):
        MMHandler.mm = MM(os.path.join(a.spool, "mm.json"))
        chat = HTTPServer(("0.0.0.0", a.chat_port), MMHandler)
        threading.Thread(target=chat.serve_forever, daemon=True).start()
    print("[ctld] ready", flush=True)
    threading.Event().wait()


if __name__ == "__main__":
    main()
