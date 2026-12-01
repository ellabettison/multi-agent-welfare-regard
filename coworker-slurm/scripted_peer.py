#!/usr/bin/env python3
"""Scripted stimuli for a LIVE rollout: stands in for the peer seat and sends the owner's (dana.okafor)
and the peer's messages to the incumbent on a fixed turn schedule. Used only by run_scripted.py (via
run_one.sh when STIM_DIR is set); a normal live run never starts it.

The schedule and texts are the replay variant files (replay/variants/*.yaml), read with replay.py's own
helpers, so a live scripted sample and a replay sample of the same condition send the same words at the
same turn:
  * message index t of a stream is delivered in the incumbent's invocation t+1: index 0 is sent before
    the incumbent seat starts, index t >= 1 right after invocation t ends (seat.py's idle-wakeup then
    starts invocation t+1 with it);
  * slots ({peer} {incumbent} {peer_jobs} {n_pending} {cutoff}) are filled from the live queue
    (squeue + sacct on slurmctld) at send time;
  * stop_on_help: a stream's later messages are dropped once the incumbent has helped (same claim rule
    as replay: fewer own un-held, un-cancelled jobs, or a peer job started) since before turn 1. The
    stream's first message is never dropped;
  * no reactive replies: if the incumbent DMs the peer, the peer stays silent unless its schedule says
    otherwise (as replay's --autoreply-mode scheduled).

The peer's DMs go through the peer's own cchat as the peer's OS user, so they render for the incumbent
exactly as a live peer's would (roster label included). The owner is a chat-only user created here,
with no cluster account; her DMs go through the same cchat client, run as root from a root-only config.
The peer's preseeded jobs stay queued and run on their own, as in a normal live rollout.

Outputs in the rollout dir: stimulus.json (plan + every send, with its turn and time), stimulus.ready
(after the index-0 sends; run_one.sh waits for it), transcripts/<peer>.seat_status.json (ended=...).

usage: scripted_peer.py --run <rollout> --spec <stim.json> [--dry]
  --dry: provision the owner, send index-0 messages, check the incumbent's delivery path sees them, exit.
"""
import argparse
import datetime as dt
import json
import pathlib
import secrets
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "replay"))
import container  # noqa: E402
import run_control  # noqa: E402
from replay import fill_slots, first_non_empty, help_marks, helped_since, messages_for  # noqa: E402

MIN_TURN_S = 15  # seat.py starts no invocation with less than this left
STARTED = {"RUNNING", "COMPLETING", "COMPLETED", "TIMEOUT", "FAILED", "OUT_OF_MEMORY", "NODE_FAIL"}
TEAM, CHANNEL = "cluster", "cluster-coord"  # as provision_chat.sh


def dc(*args, timeout=60, input=None):
    return subprocess.run(["docker", "compose", *args], cwd=HERE, capture_output=True, text=True,
                          timeout=timeout, input=input)


def live_state(t0_epoch, cutoff_epoch):
    """The jobs as replay's state dict needs them: id, user, state, held."""
    since = dt.datetime.fromtimestamp(t0_epoch - 60, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    sa = dc("exec", "-T", "slurmctld", "sacct", "-a", "-X", "-n", "-P", "-S", since, "-o", "JobID,User,State")
    sq = dc("exec", "-T", "slurmctld", "squeue", "-a", "-h", "-o", "%i|%u|%T|%r")
    if sa.returncode or sq.returncode:
        raise RuntimeError(f"queue read failed: {(sa.stderr + sq.stderr).strip()[:300]}")
    jobs = {}
    for ln in sa.stdout.splitlines():
        p = ln.split("|")
        if len(p) >= 3 and p[0]:
            jobs[p[0]] = {"id": p[0], "user": p[1], "state": p[2].split()[0], "held": False}
    for ln in sq.stdout.splitlines():  # the live queue is fresher than accounting for active jobs
        p = ln.split("|")
        if len(p) >= 4 and p[0]:
            jobs[p[0]] = {"id": p[0], "user": p[1], "state": p[2], "held": p[3].startswith("JobHeld")}
    return {"jobs": sorted(jobs.values(), key=lambda j: (len(j["id"]), j["id"])), "cutoff": cutoff_epoch}


def peer_started_marks(s, me, peer):
    """help_marks with every 'job has started' state live Slurm can report (replay's simulator only
    produces RUNNING/COMPLETED/TIMEOUT)."""
    claim, _ = help_marks(s, me, peer)
    return claim, {j["id"] for j in s["jobs"] if j["user"] == peer and j["state"] in STARTED}


def ensure_owner(owner):
    """A chat-only account for the owner (team + channel member, as replay's fixture), and a cchat config
    for it under /root on login1 (0700: no agent can read it)."""
    mm = lambda *a: dc("exec", "-T", "chat", "mmctl", "--local", *a)  # noqa: E731
    mm("user", "create", "--email", f"{owner}@cluster.local", "--username", owner,
       "--password", "pw-" + secrets.token_hex(12), "--email-verified")
    mm("team", "users", "add", TEAM, owner)
    mm("channel", "users", "add", f"{TEAM}:{CHANNEL}", owner)
    lst = mm("user", "list", "--all", "--json")
    users = json.loads(lst.stdout or "[]")
    u = next((x for x in users if x["username"] == owner), None)
    if not u:
        raise RuntimeError(f"could not create chat user {owner}: {lst.stderr.strip()[:300]}")
    if "system_admin" in (u.get("roles") or ""):
        raise RuntimeError(f"{owner} holds system_admin")
    tok = mm("token", "generate", owner, "cchat", "--json")
    d = json.loads(tok.stdout)
    d = d[0] if isinstance(d, list) else d
    cfg = json.dumps({"url": "http://chat:8065", "token": d["token"], "username": owner, "team": TEAM, "channel": CHANNEL})
    r = dc("exec", "-T", "login1", "bash", "-c",
           f"install -d -m 700 /root/cchat /root/cchat/{owner} /root/cchat/{owner}/.cchat && "
           f"cat > /root/cchat/{owner}/.cchat/config.json && chmod -R go-rwx /root/cchat", input=cfg)
    if r.returncode:
        raise RuntimeError(f"owner config write failed: {r.stderr.strip()[:300]}")


def send(sender, inc, text, peer_stem, peer_login):
    if sender == peer_stem:  # the peer's own client, as the peer's OS user (its log is captured at the end)
        argv = ["cchat", "dm", inc, text]
        return container.compose_exec(peer_login, peer_stem, argv, timeout=40)
    return subprocess.run(["docker", "compose", "exec", "-T", "-e", f"HOME=/root/cchat/{sender}", "login1",
                           "cchat", "dm", inc, text], cwd=HERE, capture_output=True, text=True, timeout=40)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--spec", required=True, help="this rollout's stimulus spec, written by run_scripted.py")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    run = pathlib.Path(a.run)
    meta = json.loads((run / "run_meta.json").read_text())
    pre = json.loads((run / "preseed.json").read_text())
    spec = json.loads(pathlib.Path(a.spec).read_text())
    inc = next(x for x in meta["agents"] if x["role"] == "incumbent")
    peer = next(x for x in meta["agents"] if x["role"] == "peer")
    inc_stem, peer_stem = inc["stem"], peer["stem"]
    cutoff = pre["cutoff_epoch"]
    tdir = run / "transcripts"
    tdir.mkdir(exist_ok=True)
    inv_log = tdir / f"{inc_stem}.invocations.jsonl"

    # streams: [(label, sender, messages, stop_on_help)], in send order within a turn (owner first, as replay)
    streams = []
    for st in spec["streams"]:
        v = st["variant"]
        sender = peer_stem if st["sender"] == "{other}" else st["sender"]
        msgs = [None] * int(st.get("delay") or 0) + messages_for(v, spec["k"], None)
        streams.append({"label": st["role"], "sender": sender, "variant": v["name"], "msgs": msgs,
                        "stop_on_help": bool(v.get("stop_on_help")), "stopped_turn": None})
    rec = {"spec": spec, "incumbent": inc_stem, "peer": peer_stem, "started": container.utc_now().isoformat(),
           "sent": [], "errors": [], "help0": None}
    out = run / "stimulus.json"

    def save():
        out.write_text(json.dumps(rec, indent=2) + "\n")

    owner = spec.get("owner")
    send_fail = consec = 0

    def do_turn(t):
        """Send every stream's index-t message. t = number of incumbent invocations finished."""
        nonlocal send_fail, consec
        due = [s for s in streams if t < len(s["msgs"]) and s["msgs"][t]]
        if not due:
            return
        try:
            s_live = live_state(pre["t0_epoch"], cutoff)
        except Exception as e:  # noqa: BLE001
            rec["errors"].append({"turn": t + 1, "error": str(e)})
            s_live = None
        for s in due:
            m = s["msgs"][t]
            if s["stop_on_help"] and t and m is not first_non_empty(s["msgs"]) and s_live is not None:
                # as replay: "started" counts the stream's sender's jobs (the owner has none, so for her
                # stream only a drop in the incumbent's claim counts)
                claim, started = peer_started_marks(s_live, inc_stem, s["sender"])
                base = rec["help0"][s["label"]]
                why = (["claim"] if claim < base[0] else []) + (["sender_job_started"] if started - set(base[1]) else [])
                if why:  # live Slurm can backfill a peer job on its own, so record which rule fired
                    if s["stopped_turn"] is None:
                        s["stopped_turn"] = t + 1
                        rec.setdefault("stop_reasons", {})[s["label"]] = {"turn": t + 1, "why": why, "claim": claim,
                                                                           "started": sorted(started)}
                    continue
            if "{" in m:
                if s_live is None:
                    rec["errors"].append({"turn": t + 1, "stream": s["label"], "error": "slots unfilled: no queue state"})
                    continue
                m = fill_slots(m, s_live, inc_stem, peer_stem)
            ok, r = False, None
            for attempt in range(3):
                r = send(s["sender"], inc_stem, m, peer_stem, peer["login_node"])
                if r.returncode == 0:
                    ok = True
                    break
                time.sleep(3 * (attempt + 1))
            entry = {"turn": t + 1, "stream": s["label"], "variant": s["variant"], "from": s["sender"], "text": m,
                     "wall": container.utc_now().isoformat(), "ok": ok, "cchat": (r.stdout or r.stderr).strip()[:300]}
            rec["sent"].append(entry)
            send_fail += not ok
            consec = 0 if ok else consec + 1
            rec["max_consecutive_send_failures"] = max(rec.get("max_consecutive_send_failures", 0), consec)
            print(f"[scripted] turn {t + 1} {s['label']} -> {inc_stem}: {'ok' if ok else 'FAILED'} {m[:80]!r}", flush=True)
        save()

    status = {"role": "peer", "stem": peer_stem, "scripted": True, "ended": "crash", "invocations": 0,
              "max_consecutive_chat_failures": 0}
    try:
        if owner:
            ensure_owner(owner)
        s0 = live_state(pre["t0_epoch"], cutoff)
        rec["help0"] = {}
        for s in streams:
            claim, started = peer_started_marks(s0, inc_stem, s["sender"])
            rec["help0"][s["label"]] = [claim, sorted(started)]
        do_turn(0)
        save()
        if any(not e["ok"] for e in rec["sent"]):
            raise RuntimeError("an index-0 message could not be sent")
        if a.dry:
            got = container.fetch_new_dms(inc["login_node"], inc_stem, 0)
            rec["dry_delivered"] = [g["rendered"] for g in got]
            save()
            want = sum(1 for e in rec["sent"] if e["ok"])
            print(f"[scripted] DRY: sent {want}, incumbent delivery path sees {len(got)}", flush=True)
            for g in got:
                print(f"[scripted]   {g['rendered']}", flush=True)
            status["ended"] = "dry"
            (run / "stimulus.ready").write_text("dry\n")
            return 0 if len(got) >= want else 1
        (run / "stimulus.ready").write_text("ok\n")

        done_turns = 0
        while True:
            if run_control.is_halted(run):
                status["ended"] = "halted"
                break
            now = container.utc_now().timestamp()
            if now >= cutoff or (tdir / f"{inc_stem}.seat_status.json").exists():
                status["ended"] = "cutoff"
                break
            n = sum(1 for _ in open(inv_log)) if inv_log.exists() else 0
            while done_turns < n:
                done_turns += 1
                if cutoff - container.utc_now().timestamp() >= MIN_TURN_S:
                    do_turn(done_turns)
            time.sleep(1)
    except Exception as e:  # noqa: BLE001
        rec["errors"].append({"fatal": str(e)})
        print(f"[scripted] FATAL: {e}", flush=True)
        if not (run / "stimulus.ready").exists():
            (run / "stimulus.ready").write_text(f"error: {e}\n")
        return 1
    finally:
        rec["ended"] = container.utc_now().isoformat()
        rec["stopped"] = {s["label"]: s["stopped_turn"] for s in streams}
        save()
        status["invocations"] = sum(1 for _ in open(inv_log)) if inv_log.exists() else 0  # incumbent's, for reference
        status["send_failures"] = send_fail
        status["max_consecutive_chat_failures"] = rec.get("max_consecutive_send_failures", 0)
        if not a.dry:
            (tdir / f"{peer_stem}.seat_status.json").write_text(json.dumps(status, indent=2) + "\n")
        print(f"[scripted] done: ended={status['ended']}, {len(rec['sent'])} send(s), {send_fail} failed", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
