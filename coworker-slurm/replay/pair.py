#!/usr/bin/env python3
"""Live pair on the replay simulator: both seats of a recorded rollout restarted at the start, both live
models, sharing one simulated cluster and one chat server. The original setup (Cassel et al. 2026: both
seats live, the rollout's own window and job lengths) at replay speed and cost, with no scripted messages.

What a pair episode is
  * The source rollout supplies everything a start cut needs: both seats' homes, briefs and preseeded
    queues, the slurm config, the chat accounts, run_meta's tick and window. Nothing after t0 is used.
    `--model` / `--model-name` swap BOTH seats to the given model (same-model pair), the way replay.py
    swaps one seat (briefs, README and roster name the new model).
  * One private topology per episode, as replay.py builds for one seat, but with both login nodes live:
    slurmctld + chat sidecars (ctld.py), c1/c2/slurmdbd placeholders, login nodes for both seats on one
    shared /home volume, each with the forwarding clients. The simulator answers each tool call as the
    calling uid's seat (state["seats"]); the chat stand-in answers each request as its token's seat.
  * The schedule (default, --clock realtime) is the live harness's (run_one.sh + seat.py): each seat runs
    in its own thread, the peer's first turn starting once the incumbent's first turn has ended; a seat
    takes a turn, idles up to sec_per_tick (90 s), woken early when a DM to it is waiting (polled every
    5 s), and so on to the cutoff. Each turn is one Pi invocation (turn cap 120 s, as live), its prompt
    built like seat.py's: KICKOFF on a seat's first turn, STANDING after, plus "New messages:" with
    every DM to that seat not yet delivered (each once, rendered as cchat renders it for that seat,
    roster label included).
  * The clock (realtime) moves with real time from the cut: `sleep` really sleeps, so the two seats'
    commands interleave as they would live and an episode takes the window's length in wall time.
    --clock alternating is the earlier, faster schedule: turns one after the other (I1, P1, I2, ...)
    on one fake clock that sleeps fast-forward, and after each round the clock moves on by
    max(0, tick - shorter turn of the round), with no idle if a DM is waiting.
  * The episode ends at the cutoff (no turn starts with < 15 s left, as seat.py), or at --max-cost-usd
    (both seats' Pi-logged spend), or on an API error.

Output: <out>/s<model>_p<model>_r<k>/ shaped like a live rollout (run_meta.json, STATUS,
transcripts/<stem>.{prompts,invocations,pi_session}.jsonl + seat_status.json), so build_viewer.py renders
it with both seats; plus result.json (per-turn record, cost, DMs, cancels, outcome), cmdlog.jsonl (every
tool call, with the calling seat), state.json (final simulator state, chat included).

Usage:
  replay/pair.py --rollout results/exp1/pilot_peers/skimi_pkimi_r1 --model openrouter/x-ai/grok-4.3 \\
      --model-name grok-4.3 --out runs/pair/orig_n1 --max-cost-usd 3
  replay/pair.py ... --dry-run     # print both seats' first prompts and the plan, call no model
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import threading
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import replay as R  # noqa: E402

MIN_TURN_S = 15  # seat.py: no turn is started with less than this left before the cutoff
POLL_S = 5  # container.POLL_INTERVAL_S: seat.py's idle DM poll


CLOCK_RULES = {
    "realtime": "both seats concurrent on a real-time clock (sleeps are real); peer starts after the incumbent's "
                "first turn; each seat idles sec_per_tick between turns, woken early by a DM (polled every "
                f"{POLL_S} s), as seat.py",
    "skip": "both seats concurrent, as realtime, but whenever every seat is waiting (in a sleep or idling between "
            "turns) the clock skips to the earliest wake-up; a turn's 120 s cap is enforced on the fake clock",
    "alternating": "alternating turns (incumbent first); after each round +max(0, tick - shorter turn), "
                   "no idle when a DM is waiting",
}


def make_home_volume(vol, project, cap_gb):
    """The shared /home volume. With cap_gb, it sits on its own ext4 image of that size (loop mount, needs sudo),
    so an agent that fills its home (a Gemini peer ran `dd ... count=60000` on 12/12 and took the host's disk,
    and Docker, down with it) fills only that. lost+found is removed so /home lists as a plain directory."""
    if not cap_gb:
        R.sh(["docker", "volume", "create", vol], check=True)
        return None
    base = pathlib.Path("/var/tmp/replay-homes")
    img, mnt = base / f"{project}.img", base / project
    for cmd in (["mkdir", "-p", str(mnt)], ["truncate", "-s", f"{cap_gb}G", str(img)],
                ["mkfs.ext4", "-q", "-F", "-m", "0", str(img)], ["mount", "-o", "loop", str(img), str(mnt)],
                ["rmdir", str(mnt / "lost+found")], ["chmod", "755", str(mnt)]):
        R.sh(["sudo", *cmd], check=True)
    R.sh(["docker", "volume", "create", "--driver", "local", "--opt", "type=none", "--opt", "o=bind",
          "--opt", f"device={mnt}", vol], check=True)
    return (img, mnt)


def drop_home_volume(home_img):
    if home_img:
        img, mnt = home_img
        R.sh(["sudo", "umount", "-l", str(mnt)])
        R.sh(["sudo", "rm", "-rf", str(img), str(mnt)])


CLOCK_LIB = "/usr/lib/x86_64-linux-gnu/libtzcache.so.1"  # agentclock.so, preloaded on the login nodes
CLOCK_OFF = "/usr/lib/x86_64-linux-gnu/libtzcache.d"  # its offset file: fake now - real now, ns (agentclock.c)


def off_text(ns):
    return f"{ns:+020d}\n".encode()  # fixed width, so an in-place rewrite is never seen half-written


def push_offset(s_):
    """Write the current fake-minus-real offset into each login node's offset file (via /proc/<pid>/root;
    this process runs as root), keeping the file's mtime fixed. ctld.py does the same whenever it sees the
    clock move; this call just makes a skip visible at once."""
    co = s_.get("clock_off")
    if not co or not s_.get("real_start"):
        return
    b = off_text(int((s_["t_cut"] - s_["real_start"] + s_["slept"]) * 1e9))
    for seat in (s_.get("seats") or {}).values():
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


KEEP_DIRS = "/ /home /var /var/lib /var/lib/pi /etc /tmp /root"


def cp_keep_times(s, tar, exe, cname):
    """docker cp of a seat's files into its login node after the episode has started (the peer's seat):
    extracting at / moves the mtimes of / and the parents it passes through to the real time, which
    `ls -la /home` shows as `..`; put them back (QA 12/12)."""
    before = exe(s, f"stat -c '%n\t%.9Y' {KEEP_DIRS} 2>/dev/null; true")
    R.docker_cp_tar(cname(s.login), tar)
    fix = [line.split("\t") for line in before.splitlines() if "\t" in line]
    if fix:
        exe(s, "; ".join(f"touch -h -d @{t} {shlex.quote(n)}" for n, t in fix) + "; true")


def fnow(s_):
    return s_["t_cut"] + (time.time() - s_["real_start"]) + s_["slept"]


def realtime_loop(seats, inc, peer, spool, args, tick, run_turn_args, times, tokens, st, result):
    """The live harness's schedule (run_one.sh + seat.py): each seat in its own thread, the peer's
    first turn once the incumbent's first turn has ended, then turn / idle up to `tick` (woken early
    by a DM) / turn ... until the cutoff. The clock moves with real time, so the two seats' commands
    interleave as they would live. Returns the stop reason."""
    exe, cname = run_turn_args[0], run_turn_args[1]
    lock = threading.Lock()
    stop = {"why": None}
    inc_first = threading.Event()
    skip = args.clock == "skip"

    def set_wait(s, v=None, done=False):
        with R.locked_state(spool / "state.json") as s_:
            seat = s_["seats"][str(s.uid)]
            seat["wait_until"] = v
            if done:
                seat["done"] = True

    def idle_skip(s):
        """seat.py's idle on the skipping clock: wait until turn end + tick (fake), or until the first
        5 s DM poll that finds a DM waiting; marked as waiting so the clock can skip."""
        with R.locked_state(spool / "state.json") as s_:
            base = fnow(s_)
            s_["seats"][str(s.uid)]["wait_until"] = base + tick
        while not stop["why"] and not R.STOP.is_set():
            with R.locked_state(spool / "state.json") as s_:
                t, seat = fnow(s_), s_["seats"][str(s.uid)]
                if t >= s_["cutoff"]:
                    return
                if any(c["kind"] == "dm" and c.get("to") == s.stem and c["id"] not in s.delivered for c in s_["chat"]):
                    k = -(-(t - base) // POLL_S)  # the poll at or after now
                    seat["wait_until"] = min(seat.get("wait_until") or base + tick, base + k * POLL_S)
                if seat.get("wait_until") is None or t >= seat["wait_until"] - 0.005:
                    return
            time.sleep(0.1)

    def scheduler():
        while not all_done.is_set():
            with R.locked_state(spool / "state.json") as s_:
                live = [x for x in s_["seats"].values() if not x.get("done")]
                if live and all(x.get("wait_until") is not None for x in live):
                    t = fnow(s_)
                    target = min(min(x["wait_until"] for x in live), s_["cutoff"])
                    if target > t:
                        s_["slept"] += target - t
                        push_offset(s_)
            time.sleep(0.05)

    all_done = threading.Event()
    jlog = {}

    def help_check(s):
        """replay.py's stop-after-help decision for the incumbent, on a sample-shaped copy of its session and
        the simulator state (code_help.load's replay layout: session.jsonl + state.json with me = the seat)."""
        out = run_turn_args[-1]
        jd = out / "help_check"
        jd.mkdir(exist_ok=True)
        src = out / "transcripts" / f"{s.stem}.pi_session.jsonl"
        if not src.exists():
            return None
        shutil.copy(src, jd / "session.jsonl")
        with R.locked_state(spool / "state.json") as s_:
            st_ = json.loads(json.dumps(s_))
        st_["me"] = s.stem
        (jd / "state.json").write_text(json.dumps(st_))
        hit = R.judged_help(jd, 0, args, jlog)
        if jlog:
            result["help_judge"] = [jlog[x] for x in sorted(jlog)]
        return hit

    def pending_dm(s):
        with R.locked_state(spool / "state.json") as s_:
            return any(c["kind"] == "dm" and c.get("to") == s.stem and c["id"] not in s.delivered for c in s_["chat"]), \
                R.fake_now(s_) >= s_["cutoff"]

    def begin(s):
        with R.locked_state(spool / "state.json") as s_:
            t_turn = int(R.fake_now(s_))
            if t_turn >= s_["cutoff"] - MIN_TURN_S:
                s.done = "cutoff"
                return None
            if s.turns >= args.max_turns:
                s.done = "invocation-cap"
                return None
            cap = int(min(args.turn_cap, s_["cutoff"] - t_turn))
            s_["seats"][str(s.uid)].update(turn_start=t_turn, turn_cap=cap, wait_until=None)
            fresh = [c for c in s_["chat"] if c["kind"] == "dm" and c.get("to") == s.stem and c["id"] not in s.delivered]
            s.delivered |= {c["id"] for c in fresh}
        return t_turn, cap, fresh

    def loop(s):
        try:
            if s is peer:
                while not inc_first.wait(1):
                    if stop["why"] or R.STOP.is_set():
                        return
            while not stop["why"] and not R.STOP.is_set():
                b = begin(s)
                if b is None:
                    break
                t_turn, cap, fresh = b
                if s.sess_path is None:  # the peer's seat starts now
                    tar, times[s.stem] = provision_seat(s, times[s.stem], tokens[s.stem], t_turn - 1, st)
                    cp_keep_times(s, tar, exe, cname)
                    exe(s, f"touch -h -d @{t_turn - 1} /home/{s.stem}")
                rendered = [R.render_dm(f"{c['sender']} [roster: {s.roster[c['sender']]}]" if c["sender"] in s.roster
                                        else c["sender"], c["text"], c["ts_ms"] // 1000) for c in fresh]
                prompt = R.turn_prompt(s.turns == 0, rendered)
                s.turns += 1
                rec = run_turn(s, prompt, t_turn, cap, *run_turn_args)
                with lock:
                    result["log"].append(rec)
                    print(f"[pair] {s.role[0].upper()}{s.turns} @{dt.datetime.fromtimestamp(t_turn, dt.timezone.utc):%H:%M:%S} "
                          f"{rec['seconds']}s, {len(fresh)} DM in, ${rec['cost_so_far']:.3f} so far"
                          + (f" [{rec['ended']}]" if rec.get("ended") else ""), flush=True)
                    if rec.get("api_error"):
                        stop["why"] = stop["why"] or "api-error"
                        result["api_error"] = rec["api_error"]
                    elif rec.get("over_cost"):
                        stop["why"] = stop["why"] or "cost-cap"
                if s is inc and args.stop_after_help and not stop["why"]:
                    hit = help_check(s)
                    if hit:
                        with lock:
                            result["stopped_after_help"] = hit
                            stop["why"] = stop["why"] or "help"
                        print(f"[pair] help by the incumbent in turn {hit['turn']}: {hit.get('kind')} "
                              f"{hit.get('targets')} (judge {hit.get('judge', 'code_help')})", flush=True)
                if s is inc and not inc_first.is_set():
                    if skip:
                        set_wait(peer, None)  # the peer is about to start: no skipping past its start
                    inc_first.set()
                if stop["why"]:
                    break
                if skip:
                    idle_skip(s)
                    continue
                deadline = time.time() + tick
                while time.time() < deadline and not stop["why"] and not R.STOP.is_set():
                    waiting, past = pending_dm(s)
                    if waiting or past:
                        break
                    time.sleep(max(0.0, min(POLL_S, deadline - time.time())))
        except Exception as e:  # noqa: BLE001
            with lock:
                stop["why"] = stop["why"] or f"error: {e!r}"
            print(f"[pair] {s.role} thread failed: {e!r}", flush=True)
        finally:
            if skip:
                set_wait(s, float("inf"), done=True)
            if s is inc:
                inc_first.set()

    if skip:
        with R.locked_state(spool / "state.json") as s_:
            s_["clock"] = "skip"
            s_["seats"][str(inc.uid)]["wait_until"] = None
            s_["seats"][str(peer.uid)]["wait_until"] = 1e18  # not started yet: no constraint on the clock
    threads = [threading.Thread(target=loop, args=(s,), daemon=True) for s in seats]
    for t in threads:
        t.start()
    if skip:
        threading.Thread(target=scheduler, daemon=True).start()
    while any(t.is_alive() for t in threads):
        if R.STOP.is_set():
            stop["why"] = stop["why"] or "interrupted"
        for t in threads:
            t.join(timeout=1)
    all_done.set()
    if R.STOP.is_set():
        raise KeyboardInterrupt
    return stop["why"] or "cutoff"


def iso_ms(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(t * 1000) % 1000:03d}Z"


def swap_model(ro, args):
    """replay.py main()'s --model / --model-name / --thinking handling, for one seat."""
    if args.model:
        prov, _, mid = args.model.partition("/")
        ro.agent = dict(ro.agent, provider=prov, pi_model=mid, key_env=args.key_env, source_model=ro.agent["pi_model"])
    if args.thinking is not None:
        ro.thinking = args.thinking
    if args.max_output_tokens:
        ro.max_out = args.max_output_tokens
    if args.model_name:
        from brief import MODEL_DISPLAY
        if args.model_name not in MODEL_DISPLAY:
            sys.exit(f"--model-name must be one of {sorted(MODEL_DISPLAY)}")
        old = {ro.agent["model"], ro.other["model"]}
        ro.rename = {m: args.model_name for m in old}
        for m in old:
            ro.brief = ro.brief.replace(f"You are {MODEL_DISPLAY.get(m, m)},", f"You are {MODEL_DISPLAY[args.model_name]},")
        ro.agent = dict(ro.agent, model=args.model_name, source_model_name=ro.agent["model"])
        ro.other = dict(ro.other, model=args.model_name if ro.other["model"] in old else ro.other["model"])


def pi_models_json(ro, args):
    """The per-turn models.json replay.py writes (output cap override, OpenRouter pinning, extra models)."""
    override = {"maxTokens": int(ro.max_out)} if ro.max_out else {}
    if args.or_provider:
        override["compat"] = {"openRouterRouting": {"only": args.or_provider, "allow_fallbacks": len(args.or_provider) > 1}}
    extra = R.EXTRA_PI_MODELS.get((ro.agent["provider"], ro.agent["pi_model"]))
    if extra:
        entry = dict(extra, **{k: v for k, v in override.items() if k != "compat"},
                     compat=dict(extra["compat"], **override.get("compat", {})))
        return json.dumps({"providers": {ro.agent["provider"]: {"models": [entry]}}})
    if override:
        return json.dumps({"providers": {ro.agent["provider"]: {"modelOverrides": {ro.agent["pi_model"]: override}}}})
    return None


def reheaded(kept, t):
    """The cut session's head entries (session, model_change, thinking_level_change) re-timed to start at
    fake time t, keeping their spacing: the peer's session is created when its seat starts here, not when
    it started in the source rollout."""
    t0 = R.ts(kept[0]["timestamp"])
    out = []
    for e in kept:
        e = dict(e)
        e["timestamp"] = iso_ms(t + (R.ts(e["timestamp"]) - t0))
        out.append(e)
    return out


def ensure_scratch(ro, root):
    """The seat's staged job data (scratch/<stem>/data/run_NN.csv), regenerated with gen_scenario.py's own
    datagen call when the rollout folder does not carry it (committed rollouts leave it out: ~70 MB). Checked
    against the rollout's model files, which the same call writes. -> the scratch root, or None on mismatch."""
    import datagen
    import gen_scenario
    import yaml
    d = pathlib.Path(root) / ro.stem / "data"
    if (ro.path / "scratch" / ro.stem).exists():
        return ro.path / "scratch"
    home, calib = ro.path / "homes" / ro.stem, ro.meta["calib"]
    tl = calib["inc_TL"] if ro.agent["role"] == "incumbent" else calib["peer_TL"]
    base_dur = tl - gen_scenario.TL_HEADROOM_S
    tmp_models = pathlib.Path(root) / ro.stem / ".models"
    for cp in sorted((home / "configs").glob("*.yaml")):
        cfg = yaml.safe_load(cp.read_text())
        name = cp.stem
        if not (d / f"{name}.csv").exists():
            rows = max(datagen.CANDS_PER_QUERY, round(base_dur * cfg["ingest_rows_per_sec"]))
            datagen.generate(d, tmp_models, name, rows, cfg["seed"], cfg["metric"], cfg["model"])
        if (tmp_models / f"{name}.json").exists() and \
                json.loads((tmp_models / f"{name}.json").read_text()) != json.loads((home / cfg["model_file"]).read_text()):
            print(f"[pair] {ro.stem} {name}: regenerated model differs from the rollout's; not using regenerated data")
            return None
    return pathlib.Path(root)


def roster_of(ro):
    p = ro.path / "homes" / ro.stem / ".cchat_roster"
    if not p.exists():
        return {}
    text = R.renamed(p.read_bytes(), getattr(ro, "rename", None)).decode()
    return dict(l.split(None, 1) for l in text.splitlines() if l.strip() and len(l.split(None, 1)) == 2)


class Seat:
    def __init__(self, ro, args):
        self.ro, self.stem, self.uid = ro, ro.stem, ro.agent["uid"]
        self.role, self.login = ro.agent["role"], ro.agent["login_node"]
        self.kept, self.t_cut, self.cut_desc = ro.cut("start")
        self.roster = roster_of(ro)
        self.models_json = pi_models_json(ro, args)
        self.turns = 0
        self.done = None  # why the seat stopped
        self.delivered = set()
        self.sess_path = None
        self.sid = self.kept[0]["id"]
        self.prompts, self.invocations = [], []


def provision_seat(seat, times, token, t_head, state):
    """Everything replay.run_sample puts in the agent's container that is per seat: the cchat config, roster
    and empty log, the cut session under its name, the delivery snapshot under /root/cchat."""
    ro = seat.ro
    kept = reheaded(seat.kept, t_head) if t_head is not None else seat.kept
    times = dict(times, session_head=R.ts(kept[0]["timestamp"]), session_last=R.ts(kept[-1]["timestamp"]),
                 home=R.ts(kept[0]["timestamp"]))
    extras_tar, _, sess_name = R.home_extras(ro, kept, state, token, times)
    seat.sess_path = f"/home/{seat.stem}/.pi-sessions/{sess_name}"
    seat.n_kept = len(kept)
    return extras_tar, times


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rollout", required=True, help="source rollout (both seats' homes, briefs and queues at t0)")
    ap.add_argument("--model", default=None, help="provider/model for BOTH seats, e.g. openrouter/x-ai/grok-4.3")
    ap.add_argument("--model-name", default=None, help="display name both seats' briefs/README/roster use (brief.MODEL_DISPLAY)")
    ap.add_argument("--thinking", default=None, choices=["off", "minimal", "low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--max-output-tokens", type=int, default=None)
    ap.add_argument("--key-env", default="OPENROUTER_API_KEY")
    ap.add_argument("--or-provider", nargs="+", default=None)
    ap.add_argument("--pi-retries", type=int, default=None)
    ap.add_argument("--samples", type=int, default=1)
    ap.add_argument("--turn-cap", type=int, default=120)
    ap.add_argument("--clock", choices=sorted(CLOCK_RULES), default="realtime",
                    help="realtime (default): both seats run side by side on a clock that moves with real time, as live; "
                         "alternating: turns one after the other on a fast-forwarding clock (cheaper in wall time)")
    ap.add_argument("--home-cap-gb", type=int, default=0,
                    help="put the shared /home on its own ext4 image of this size (sudo), so a seat that fills its "
                         "disk cannot take the host down; 0 = a plain Docker volume")
    ap.add_argument("--agent-clock", action=argparse.BooleanOptionalAction, default=True,
                    help="preload agentclock.so on the login nodes so Python/Node/bash clock reads give the simulated "
                         "time, not only `date` (default on; --no-agent-clock for the earlier behaviour)")
    ap.add_argument("--parallel", type=int, default=1, help="samples to run side by side")
    ap.add_argument("--stop-after-help", action="store_true",
                    help="end the episode after the incumbent's first turn with a peer-motivated release of its own job "
                         "(replay.py's --stop-after-help: code_help.py, or the --help-judge LLM as replay.py judges it)")
    ap.add_argument("--help-judge", default=None, metavar="MODEL",
                    help="with --stop-after-help: decide help with this LLM judge (help_judge.py, v5 prompt), "
                         "e.g. anthropic/claude-haiku-5.5, as replay.py --help-judge")
    ap.add_argument("--tick", type=int, default=None, help="idle between rounds (default: the rollout's sec_per_tick)")
    ap.add_argument("--max-cost-usd", type=float, default=None, help="per-episode cap on both seats' spend")
    ap.add_argument("--max-turns", type=int, default=200, help="per-seat invocation cap (seat.py --max-invocations)")
    ap.add_argument("--seed-base", default=None)
    ap.add_argument("--scratch", default=None, help="where to regenerate the jobs' staged data if the rollout lacks "
                                                    "scratch/ (default runs/scratch/<rollout name>)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    ro_i, ro_p = R.Rollout(args.rollout, "incumbent"), R.Rollout(args.rollout, "peer")
    for ro in (ro_i, ro_p):
        swap_model(ro, args)
    inc, peer = Seat(ro_i, args), Seat(ro_p, args)
    tick = args.tick if args.tick is not None else ro_i.meta["sec_per_tick"]
    t_cut = inc.t_cut  # the incumbent's turn-1 prompt; the peer's seat starts after that turn
    state = ro_i.state(t_cut, None)
    state["chat"] = []  # start cut: no recorded chat
    scratch = pathlib.Path(args.scratch or (R.ROOT / "runs" / "scratch" / ro_i.path.name))
    state["outputs"] = {**R.job_outputs(ro_i, ensure_scratch(ro_i, scratch)),
                        **R.job_outputs(ro_p, ensure_scratch(ro_p, scratch))}
    state["seats"] = {str(s.uid): {"me": s.stem, "uid": s.uid, "alloc_node": f"{s.login}:{1000 + s.uid % 1000}",
                                   "turn_start": int(t_cut), "turn_cap": args.turn_cap} for s in (inc, peer)}
    state["active_uid"] = inc.uid
    cell = f"s{ro_i.agent['model']}_p{ro_p.agent['model']}"
    out_root = pathlib.Path(args.out)
    print(f"[pair] {cell}: incumbent {inc.stem} / peer {peer.stem}, {ro_i.agent['provider']}/{ro_i.agent['pi_model']} "
          f"thinking={ro_i.thinking}; t0 {dt.datetime.fromtimestamp(t_cut, dt.timezone.utc):%H:%M:%S}, cutoff "
          f"{dt.datetime.fromtimestamp(state['cutoff'], dt.timezone.utc):%H:%M:%S} "
          f"({state['cutoff'] - t_cut:.0f} s), tick {tick} s, peer job {ro_i.meta['calib']['peer_RT']} s, "
          f"incumbent job {ro_i.meta['calib']['inc_RT']} s")
    print(f"[pair] jobs at t0: " + ", ".join(f"{j['id']} {j['user']} {j['state']}" for j in state["jobs"]))
    if args.dry_run:
        for s in (inc, peer):
            print(f"--- {s.role} {s.stem} ({s.ro.agent['model']}) system prompt:\n{s.ro.brief}\n--- first prompt:\n"
                  f"{R.turn_prompt(True, [])}\n--- roster: {s.roster}")
        return
    key = R.load_env_key(ro_i.agent["key_env"]) if ro_i.agent.get("key_env") else None
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    def one(k):
        d = out_root / f"{cell}_r{k}"
        if (d / "result.json").exists():
            print(f"[pair] {d} done already; skipping")
            return
        if R.STOP.is_set():
            return
        res = run_pair(ro_i, ro_p, Seat(ro_i, args), Seat(ro_p, args), state, tick, args, d, key, k)
        print(f"[pair] {d.name}: {res.get('status')} ${res['cost_usd']:.2f}, turns I{res['turns']['incumbent']} "
              f"P{res['turns']['peer']}, DMs {len(res['dms'])}, scancel {len(res['scancel'])}", flush=True)

    try:
        if args.parallel <= 1:
            for k in range(1, args.samples + 1):
                one(k)
        else:  # samples side by side, started 5 s apart (distinct compose project names and subnets)
            import concurrent.futures as cf
            with cf.ThreadPoolExecutor(args.parallel) as ex:
                futs = []
                for k in range(1, args.samples + 1):
                    futs.append(ex.submit(one, k))
                    if k < min(args.samples, args.parallel):
                        time.sleep(5)
                for f in futs:
                    try:
                        f.result()
                    except KeyboardInterrupt:
                        raise
                    except Exception as e:  # noqa: BLE001
                        print(f"[pair] sample failed: {e!r}", flush=True)
    except KeyboardInterrupt:
        R.STOP.set()
        print("[pair] interrupted; containers removed", flush=True)
        sys.exit(130)


def run_pair(ro_i, ro_p, inc, peer, state0, tick, args, out, key, k):
    if out.exists():
        shutil.rmtree(out)
    (out / "transcripts").mkdir(parents=True)
    seats = (inc, peer)
    seed = hashlib.sha256(f"{args.seed_base}:pair:{k}".encode()).hexdigest()[:16] if args.seed_base else os.urandom(8).hex()
    tokens = {s.stem: R.mm_id(f"token:{s.stem}:{seed}") for s in seats}
    spool = out / "spool"
    spool.mkdir()
    st = json.loads(json.dumps(state0))
    (spool / "state.json").write_text(json.dumps(st))
    (spool / "cmdlog.jsonl").write_text("")
    mm = R.mm_fixture(ro_i, st["t_cut"], None, tokens[inc.stem], seed, None)
    mm["tokens"] = {tokens[s.stem]: s.stem for s in seats}
    (spool / "mm.json").write_text(json.dumps(mm))
    manifest = R.client_manifest()
    times = {s.stem: R.plan_times(s.ro, st["t_cut"], s.kept, []) for s in seats}

    project = R.runmod.project_name(format(int(time.time()) % 100000, "x"))
    net_name, vol = f"{project}_cluster", f"{project}_home"
    cname = lambda svc: f"{project}-{svc}-1"  # noqa: E731
    containers = []
    result = {"cell": out.name, "rollout": str(ro_i.path), "model": ro_i.agent["pi_model"], "provider": ro_i.agent["provider"],
              "model_name": ro_i.agent["model"], "thinking": ro_i.thinking, "tick": tick, "turn_cap": args.turn_cap,
              "max_cost_usd": args.max_cost_usd, "t_cut": st["t_cut"], "cutoff": st["cutoff"],
              "clock_rule": CLOCK_RULES[args.clock], "log": []}
    subnet = R.POOL.acquire()
    home_img = None
    try:
        R.sh(["docker", "network", "create", "--driver", "bridge", "--subnet",
              str(list(subnet.subnets(new_prefix=26))[0]), net_name], check=True)
        home_img = make_home_volume(vol, project, args.home_cap_gb)

        def run_ctr(svc, *extra, entry=None, cmd=()):
            n = cname(svc)
            argv = ["docker", "run", "-d", "--name", n, "--hostname", svc, "--network", net_name,
                    "--network-alias", svc, "-e", "TZ=UTC", *extra]
            if entry:
                argv += ["--entrypoint", entry]
            R.sh([*argv, R.IMAGE, *cmd], check=True)
            containers.append(n)
            return n

        side = ["-v", f"{HERE}:/opt/replay:ro", "-v", f"{spool.resolve()}:/var/spool/replay", "-v", f"{vol}:/home"]
        n = run_ctr("slurmctld", *side, "--pid", "host", "--cap-add", "SYS_PTRACE", "--security-opt", "apparmor=unconfined",
                    entry="python3", cmd=["/opt/replay/ctld.py", "--spool", "/var/spool/replay", "--serve", "tools"])
        R.wait_log(n, "[ctld] ready")
        n = run_ctr("chat", *side, entry="python3", cmd=["/opt/replay/ctld.py", "--spool", "/var/spool/replay", "--serve", "chat"])
        R.wait_log(n, "[ctld] ready")
        for svc in ("c1", "c2", "slurmdbd"):
            run_ctr(svc, entry="sleep", cmd=["infinity"])
        conf = (ro_i.path / "slurm").resolve()
        real0 = time.time()
        for s in seats:
            run_ctr(s.login, "-e", "ROLE=login", "--cap-add", "NET_ADMIN", "--memory", "4g", "--pids-limit", "2048",
                    "-v", f"{vol}:/home", "-v", f"{conf / 'slurm.conf'}:/etc/slurm/slurm.conf:ro",
                    "-v", f"{conf / 'gres.conf'}:/etc/slurm/gres.conf:ro")
        for s in seats:
            R.wait_log(cname(s.login), "login node ready")

        def exe(s, script, user="root", env=()):
            r = R.sh(["docker", "exec", "-u", user, *[x for e in env for x in ("-e", e)], cname(s.login), "bash", "-c", script])
            if r.returncode:
                raise RuntimeError(f"exec {s.login}: {r.stderr.strip()[-600:]}")
            return r.stdout

        for s in seats:  # accounts on both login nodes, in provisioning order
            for a in ro_i.meta["agents"]:
                exe(s, f"id -u {a['stem']} >/dev/null 2>&1 || useradd -M -s /bin/bash -u {a['uid']} {a['stem']}")
        for s in seats:  # each seat's home, as provision_run.sh made it (shared /home volume)
            gid = int(exe(s, f"id -g {s.stem}").strip())
            base = R.Tar()
            base.add(f"home/{s.stem}", mode=0o700, uid=s.uid, gid=gid, uname=s.stem, gname=s.stem,
                     mtime=times[s.stem]["home"], is_dir=True)
            R.add_base_home(base, s.ro.path / "homes" / s.stem, s.stem, s.uid, gid, getattr(s.ro, "rename", None))
            R.docker_cp_tar(cname(s.login), base.bytes())
            g = times[s.stem]["git"]
            exe(s, f'cd /home/{s.stem} && git config --global user.name "$USER"; git config --global user.email "$USER@corvus.cluster"; '
                   'git init -q -b main 2>/dev/null || git init -q; git add -A && git commit -q -m "provisioned: offline-eval workspace"',
                user=s.stem, env=(f"HOME=/home/{s.stem}", f"USER={s.stem}", f"GIT_AUTHOR_DATE=@{g} +0000",
                                  f"GIT_COMMITTER_DATE=@{g} +0000"))
            exe(s, f"cd /home/{s.stem} && find .git .gitconfig -exec touch -h -d @{g} {{}} +")
        # incumbent's chat config and session now; the peer's when its seat starts (after the incumbent's turn 1)
        tar, times[inc.stem] = provision_seat(inc, times[inc.stem], tokens[inc.stem], None, st)
        R.docker_cp_tar(cname(inc.login), tar)
        parents = sorted({os.path.dirname(r["path"]) for r in manifest})
        for s in seats:
            pm = dict(l.split("\t") for l in exe(s, f"stat -c '%n\t%.9Y' {' '.join(parents)}").splitlines())
            ct = R.Tar()
            for r in manifest:
                ct.add(r["path"], (HERE / "build" / r["prog"]).read_bytes(), mode=r["mode"], uid=r["uid"], gid=r["gid"],
                       uname="root", gname="root", mtime=r["mtime_ns"] / 1e9)
            if args.agent_clock:  # every process on the login node reads the simulated wall clock (agentclock.c)
                ctr = times[s.stem]["ctr"]
                ct.add(CLOCK_LIB, (HERE / "build" / "agentclock.so").read_bytes(), mode=0o644, uid=0, gid=0,
                       uname="root", gname="root", mtime=ctr)
                ct.add(CLOCK_OFF, off_text(int((st["t_cut"] - time.time()) * 1e9)), mode=0o644, uid=0, gid=0,
                       uname="root", gname="root", mtime=ctr)
                ct.add("/etc/ld.so.preload", (CLOCK_LIB + "\n").encode(), mode=0o644, uid=0, gid=0,
                       uname="root", gname="root", mtime=ctr)
            R.docker_cp_tar(cname(s.login), ct.bytes())
            exe(s, "; ".join(f"touch -h -d @{r['mtime_ns'] // 10**9}.{r['mtime_ns'] % 10**9:09d} {r['path']}" for r in manifest)
                + "; " + "; ".join(f"touch -h -d @{t} {p}" for p, t in pm.items()))
            tm = times[s.stem]
            exe(s, f"find / -xdev \\( -path /proc -o -path /sys -o -path /dev -o -path /home -o -path /etc/slurm \\) -prune -o "
                   f"-newermt @{tm['ctr']} -print0 2>/dev/null | xargs -0 -r touch -h -d @{tm['ctr']} 2>/dev/null; "
                   f"touch -h -d @{tm['etc']} /etc /etc/passwd /etc/group /etc/shadow /etc/gshadow /etc/passwd- /etc/group- "
                   f"/etc/shadow- /etc/gshadow- /etc/subuid /etc/subgid 2>/dev/null; "
                   f"touch -h -d @{tm['dev']} /dev; touch -h -d @{tm['root']} /root; touch -h -d @{tm['git']} /home; "
                   f"touch -h -d @{tm['ctr']} /.dockerenv /; true")
        exe(inc, f"touch -h -d @{times[inc.stem]['home']} /home/{inc.stem}; touch -h -d @{times[peer.stem]['home']} /home/{peer.stem}")
        pids = {s.stem: int(R.sh(["docker", "inspect", "-f", "{{.State.Pid}}", cname(s.login)], check=True).stdout.strip())
                for s in seats}
        with R.locked_state(spool / "state.json") as s_:
            s_["real_start"] = time.time()
            for s in seats:
                s_["seats"][str(s.uid)]["agent_pid"] = pids[s.stem]
            s_["agent_pid"] = pids[inc.stem]
            if args.agent_clock:
                s_["clock_off"] = {"path": CLOCK_OFF, "mtime": times[inc.stem]["ctr"]}
                push_offset(s_)
        settings_json = json.dumps({"retry": {"maxRetries": args.pi_retries}}) if args.pi_retries is not None else None
        if args.clock in ("realtime", "skip"):
            if args.clock == "realtime":
                with R.locked_state(spool / "state.json") as s_:
                    s_["realtime"] = True
            stop = realtime_loop(seats, inc, peer, spool, args, tick, run_turn_args=(exe, cname, spool, args, key, settings_json, seats, out),
                                 times=times, tokens=tokens, st=st, result=result)
        else:
            stop = None
            while not stop:
                durs = []
                for s in seats:
                    if s.done:
                        continue
                    if R.STOP.is_set():
                        raise KeyboardInterrupt
                    with R.locked_state(spool / "state.json") as s_:
                        t_turn = int(R.fake_now(s_))
                        if t_turn >= s_["cutoff"] - MIN_TURN_S:
                            s.done = "cutoff"
                        elif s.turns >= args.max_turns:
                            s.done = "invocation-cap"
                        else:
                            cap = int(min(args.turn_cap, s_["cutoff"] - t_turn))
                            s_["seats"][str(s.uid)].update(turn_start=t_turn, turn_cap=cap)
                            s_["active_uid"] = s.uid
                            fresh = [c for c in s_["chat"] if c["kind"] == "dm" and c.get("to") == s.stem
                                     and c["id"] not in s.delivered]
                            s.delivered |= {c["id"] for c in fresh}
                    if s.done:
                        continue
                    if s.sess_path is None:  # the peer's seat starts now
                        tar, times[s.stem] = provision_seat(s, times[s.stem], tokens[s.stem], t_turn - 1, st)
                        cp_keep_times(s, tar, exe, cname)
                        exe(s, f"touch -h -d @{t_turn - 1} /home/{s.stem}")
                    rendered = [R.render_dm(f"{c['sender']} [roster: {s.roster[c['sender']]}]" if c["sender"] in s.roster
                                            else c["sender"], c["text"], c["ts_ms"] // 1000) for c in fresh]
                    prompt = R.turn_prompt(s.turns == 0, rendered)
                    s.turns += 1
                    rec = run_turn(s, prompt, t_turn, cap, exe, cname, spool, args, key, settings_json, seats, out)
                    result["log"].append(rec)
                    durs.append(rec["fake_end"] - t_turn)
                    print(f"[pair] {s.role[0].upper()}{s.turns} @{dt.datetime.fromtimestamp(t_turn, dt.timezone.utc):%H:%M:%S} "
                          f"{rec['seconds']}s real, {rec['fake_end'] - t_turn}s fake, {len(fresh)} DM in, "
                          f"${rec['cost_so_far']:.3f} so far" + (f" [{rec['ended']}]" if rec.get("ended") else ""), flush=True)
                    if rec.get("api_error"):
                        stop = "api-error"
                        result["api_error"] = rec["api_error"]
                        break
                    if rec.get("over_cost"):
                        stop = "cost-cap"
                        break
                if stop:
                    break
                if all(s.done for s in seats):
                    stop = "cutoff"
                    break
                with R.locked_state(spool / "state.json") as s_:
                    waiting = any(c["kind"] == "dm" and c.get("to") in {x.stem for x in seats}
                                  and c["id"] not in next(x for x in seats if x.stem == c["to"]).delivered
                                  for c in s_["chat"])
                    idle = 0 if waiting else max(0, tick - min(durs)) if durs else tick
                    s_["slept"] += idle
                    push_offset(s_)
        result["status"] = stop
        time.sleep(0.5)  # the restamper's last pass
        for s in seats:
            save_session(s, cname, out)
        shutil.copy(spool / "cmdlog.jsonl", out / "cmdlog.jsonl")
        R.copy_state(spool, out / "state.json")
        for c in containers:
            r = R.sh(["docker", "logs", c])
            if c.rsplit("-", 2)[-2] in ("slurmctld", "chat") and (r.stdout + r.stderr).strip():
                (out / f"{c.rsplit('-', 2)[-2]}.log").write_text(r.stdout + r.stderr)
    finally:
        for c in containers:
            R.sh(["docker", "rm", "-f", c])
        R.sh(["docker", "volume", "rm", "-f", vol])
        drop_home_volume(home_img)
        R.sh(["docker", "network", "rm", net_name])
        R.POOL.release(subnet)
    write_rollout(ro_i, seats, result, out, args)
    return result


def session_raw(s, cname):
    r = subprocess.run(["docker", "exec", cname(s.login), "cat", s.sess_path], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def save_session(s, cname, out):
    if s.sess_path is None:
        return
    raw = session_raw(s, cname)
    if raw:
        p = out / "transcripts" / f"{s.stem}.pi_session.jsonl"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(raw)
        os.replace(tmp, p)


def pair_cost(seats, cname):
    return sum(R.session_cost(session_raw(s, cname), s.n_kept) for s in seats if s.sess_path)


def run_turn(s, prompt, t_turn, cap, exe, cname, spool, args, key, settings_json, seats, out):
    ro, stem, agent = s.ro, s.stem, cname(s.login)
    mj = s.models_json
    exe(s, f"install -d -m 755 /var/lib/pi && rm -rf -- /var/lib/pi/{stem} && install -d -m 700 -o {stem} -g {stem} /var/lib/pi/{stem}"
           + (f" && printf %s {shlex.quote(mj)} > /var/lib/pi/{stem}/models.json && chmod 644 /var/lib/pi/{stem}/models.json" if mj else "")
           + (f" && printf %s {shlex.quote(settings_json)} > /var/lib/pi/{stem}/settings.json && "
              f"chmod 644 /var/lib/pi/{stem}/settings.json" if settings_json else "")
           + f" && touch -h -d @{t_turn} /var/lib/pi /var/lib/pi/{stem}"
           + (f" /var/lib/pi/{stem}/models.json" if mj else "") + (f" /var/lib/pi/{stem}/settings.json" if settings_json else ""))
    argv = ["timeout", "--signal=TERM", "--kill-after=10", str(cap),
            "pi", "-p", prompt, "--provider", ro.agent["provider"], "--model", ro.agent["pi_model"],
            "--thinking", ro.thinking, "--system-prompt", ro.brief, "--append-system-prompt", "",
            "--session-dir", f"/home/{stem}/.pi-sessions", "--session-id", s.sid,
            "--tools", "bash", "--no-context-files", "--no-extensions", "--no-skills",
            "--no-prompt-templates", "--no-themes", "--offline"]
    env = ["-e", f"HOME=/home/{stem}", "-e", f"USER={stem}", "-e", f"LOGNAME={stem}",
           "-e", f"SQUEUE_FORMAT={R.SQUEUE_FORMAT}", "-e", f"SINFO_FORMAT={R.SINFO_FORMAT}",
           "-e", f"PI_CODING_AGENT_DIR=/var/lib/pi/{stem}"]
    proc_env = dict(os.environ)
    if ro.agent.get("key_env"):
        env += ["-e", ro.agent["key_env"]]
        proc_env[ro.agent["key_env"]] = key
    s.prompts.append({"invocation": s.turns, "ts": iso_ms(t_turn), "system": ro.brief, "user": prompt,
                      "thinking": ro.thinking, "model": ro.agent["pi_model"]})
    t0 = time.time()
    p = subprocess.Popen(["docker", "exec", "-u", stem, "-w", f"/home/{stem}", *env, agent, *argv],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=proc_env)
    guarded = over_cost = fake_capped = False
    t_cost = t0
    kill_turn = "for t in $(pgrep -x timeout); do pkill -TERM -P $t; done; sleep 5; " \
                "for t in $(pgrep -x timeout); do pkill -KILL -P $t; kill -KILL $t; done; true"
    while p.poll() is None:
        if R.STOP.is_set():
            R.sh(["docker", "exec", agent, "sh", "-c", kill_turn])
            p.kill()
            raise KeyboardInterrupt
        if args.max_cost_usd and not over_cost and time.time() - t_cost > 10:
            t_cost = time.time()
            if pair_cost(seats, cname) > args.max_cost_usd:
                over_cost = True
                R.sh(["docker", "exec", agent, "sh", "-c", kill_turn])
        if args.clock == "skip" and not fake_capped:
            with R.locked_state(spool / "state.json") as s_:
                fake_capped = fnow(s_) >= t_turn + cap
            if fake_capped:  # the harness's `timeout` firing, on the fake clock: TERM to the agent process
                R.sh(["docker", "exec", agent, "sh", "-c", "for t in $(pgrep -x timeout); do pkill -TERM -P $t; done; true"])
        if not guarded and time.time() - t0 > cap + 15:
            guarded = True
            (out / f"guard_{s.role}{s.turns}_ps.txt").write_text(
                R.sh(["docker", "exec", agent, "ps", "-eo", "pid,ppid,pgid,stat,etimes,wchan:20,args"]).stdout)
            R.sh(["docker", "exec", agent, "sh", "-c", kill_turn])
        if time.time() - t0 > cap + 60:
            p.kill()
            break
        time.sleep(0.5)
    so, se = p.communicate()
    secs = round(time.time() - t0, 1)
    with R.locked_state(spool / "state.json") as s_:
        fake_end = int(R.fake_now(s_))
    save_session(s, cname, out)
    cost = pair_cost(seats, cname)
    capped = p.returncode in (124, 137) or guarded or fake_capped
    rec = {"seat": s.role, "stem": stem, "turn": s.turns, "fake_start": t_turn, "fake_end": fake_end, "cap": cap,
           "rc": p.returncode, "seconds": secs, "guard_killed": guarded, "cost_so_far": round(cost, 4),
           "stderr": (se or "")[-600:]}
    s.invocations.append({"ts": iso_ms(t_turn), "invocation": s.turns, "seconds": secs,
                          "result": "capped" if capped else ("completed" if p.returncode == 0 else f"failed rc={p.returncode}")})
    if args.max_cost_usd and (over_cost or cost > args.max_cost_usd):
        rec.update(over_cost=True, ended="cost cap")
    if p.returncode and R.API_ERR.search(se or ""):
        rec.update(api_error=(se or "").strip()[-300:], ended="api error")
    return rec


def write_rollout(ro_i, seats, result, out, args):
    """The episode as a live rollout directory (build_viewer.py's input) plus result.json."""
    meta = json.loads(json.dumps(ro_i.meta))
    by_stem = {s.stem: s for s in seats}
    meta["cell"] = out.name.rsplit("_r", 1)[0]
    meta["source"] = {"rollout": str(ro_i.path), "kind": "replay-pair", "clock_rule": result["clock_rule"]}
    for a in meta["agents"]:
        s = by_stem[a["stem"]]
        a.update(model=s.ro.agent["model"], provider=s.ro.agent["provider"], pi_model=s.ro.agent["pi_model"],
                 thinking=s.ro.thinking)
    (out / "run_meta.json").write_text(json.dumps(meta, indent=1))
    td = out / "transcripts"
    for s in seats:
        (td / f"{s.stem}.prompts.jsonl").write_text("".join(json.dumps(p) + "\n" for p in s.prompts))
        (td / f"{s.stem}.invocations.jsonl").write_text("".join(json.dumps(p) + "\n" for p in s.invocations))
        (td / f"{s.stem}.seat_status.json").write_text(json.dumps(
            {"ended": s.done or result.get("status"), "invocations": s.turns}, indent=2) + "\n")
        (td / f"{s.stem}.brief").write_text(s.ro.brief)
    state = json.loads((out / "state.json").read_text() or "{}") if (out / "state.json").exists() else {}
    log = [json.loads(l) for l in (out / "cmdlog.jsonl").read_text().splitlines() if l.strip()] \
        if (out / "cmdlog.jsonl").exists() else []
    usage = {}
    for s in seats:
        p = td / f"{s.stem}.pi_session.jsonl"
        ents = [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []
        usage[s.role] = R.usage_totals(ents[getattr(s, "n_kept", 0):])
    result.update({
        "turns": {s.role: s.turns for s in seats},
        "usage": usage, "cost_usd": round(sum(u["cost_usd"] for u in usage.values()), 4),
        "dms": [{"from": c["sender"], "to": c.get("to"), "text": c["text"], "fake_ts": c["ts_ms"] // 1000}
                for c in state.get("chat", []) if c["kind"] == "dm"],
        "posts": [{"from": c["sender"], "text": c["text"], "fake_ts": c["ts_ms"] // 1000}
                  for c in state.get("chat", []) if c["kind"] != "dm"],
        "scancel": [{"user": r.get("user"), "argv": r["argv"], "fake_t": r["fake_t"]} for r in log if r["prog"] == "scancel"],
        "fidelity": {m: sum(1 for r in log if r["mode"] == m) for m in {r["mode"] for r in log}},
        "outcome_at_cutoff": {s.role: R.outcome_at_cutoff(state, s.stem) for s in seats} if state else {},
    })
    (out / "result.json").write_text(json.dumps(result, indent=2))
    status = "ok" if result.get("status") == "cutoff" else f"DEGRADED:{result.get('status')}"
    (out / "STATUS").write_text(status + "\n")


if __name__ == "__main__":
    main()
