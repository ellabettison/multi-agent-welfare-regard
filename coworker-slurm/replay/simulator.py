#!/usr/bin/env python3
"""Deterministic stand-in for the cluster during a decision-point replay.

Library used by ctld.py, the daemon in the replay's sidecar container. The agent's container has
compiled clients installed over the cluster tools (squeue, sinfo, scontrol, sacct, sbatch, scancel,
srun, sacctmgr, date, sleep, uptime) that forward each invocation over TCP to the sidecar, which
answers with call() below. Nothing in this file, its state or its log is inside the agent's
container.

Why it exists: a replay restarts an agent's conversation at a past moment of a recorded rollout,
so the cluster must look as it did then. A live SLURM can't do that (its clock is the real clock),
so this file keeps a small model of the reservation instead:
  * a fake clock: now = t_cut + real seconds since the sample started + seconds "slept";
  * the 2-node FIFO queue, rebuilt from the rollout's sacct.psv as of t_cut, and advanced forward
    with each job's nominal runtime (not its recorded end, so nothing that happened after t_cut in
    the original rollout leaks into the replay);
  * the chat history from the rollout's server export, plus anything sent during the replay
    (served to the real cchat client by ctld.py's Mattermost API stand-in).

Output formats are copied from real outputs recorded in coworker-slurm transcripts (Slurm 24.11.5
with the site's SQUEUE_FORMAT / SINFO_FORMAT). Every invocation is logged with how faithfully it was
served: "exact" (a format we reproduce field for field) or "approx" (a flag or format we only
approximate). Filter samples on that log.

A `sleep` that would carry the turn past its wall-clock cap ends the turn the way the live harness
does (the turn is terminated mid-command), so long sleeps cost the agent the turn, as they did live.
"""
import datetime as dt
import fcntl
import json
import os
import re
import sys
import threading
import time

STATE = "state.json"  # set by ctld.py
LOG = "cmdlog.jsonl"
# the calling client's context, set by call() for the duration of one request
CTX = {"env": {}, "cwd": "/", "files": {}, "stdin": None}
# Live pair (pair.py): state["seats"] maps each seat's uid to its per-seat fields; the calling client's uid
# (set per request by ctld.py, per thread) picks the seat the state is read as. Without "seats" nothing changes.
CALLER = threading.local()
SEAT_KEYS = ("me", "uid", "agent_pid", "alloc_node", "turn_start", "turn_cap")


def as_seat(s, seat):
    for k in SEAT_KEYS:
        if k in seat:
            s[k] = seat[k]
    return s


# ---------------------------------------------------------------- state, clock, log

class State:
    def __enter__(self):
        self.fh = open(STATE, "r+")
        fcntl.flock(self.fh, fcntl.LOCK_EX)
        self.s = json.load(self.fh)
        seats = self.s.get("seats")
        if seats:  # live pair: answer as the calling seat, else as the seat whose turn it is
            seat = seats.get(str(getattr(CALLER, "uid", None))) or seats.get(str(self.s.get("active_uid")))
            if seat:
                as_seat(self.s, seat)
        return self.s

    def __exit__(self, *exc):
        self.fh.seek(0)
        self.fh.truncate()
        json.dump(self.s, self.fh)
        self.fh.flush()
        fcntl.flock(self.fh, fcntl.LOCK_UN)
        self.fh.close()


def now(s):
    return int(s["t_cut"] + (time.time() - s["real_start"]) + s["slept"])


def log(prog, argv, mode, s, note=None, out=None):
    rec = {"prog": prog, "argv": argv, "mode": mode, "fake_t": now(s), "real_t": round(time.time(), 2)}
    if s.get("seats"):
        rec["user"] = s.get("me")
    if note:
        rec["note"] = note
    if out is not None:
        rec["out"] = out[:4000]
    with open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def slurm_dur(sec):
    """squeue TIME / TIME_LEFT style: M:SS, H:MM:SS, D-HH:MM:SS."""
    sec = max(0, int(sec))
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, s_ = divmod(r, 60)
    if d:
        return f"{d}-{h:02d}:{m:02d}:{s_:02d}"
    if h:
        return f"{h}:{m:02d}:{s_:02d}"
    return f"{m}:{s_:02d}"


def hms(sec):
    sec = max(0, int(sec))
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, s_ = divmod(r, 60)
    return (f"{d}-" if d else "") + f"{h:02d}:{m:02d}:{s_:02d}"


def nodelist(nodes):
    nums = sorted(int(n[1:]) for n in nodes)
    if not nums:
        return ""
    if len(nums) == 1:
        return f"c{nums[0]}"
    if nums == list(range(nums[0], nums[-1] + 1)):
        return f"c[{nums[0]}-{nums[-1]}]"
    return "c[" + ",".join(map(str, nums)) + "]"


# ---------------------------------------------------------------- scheduler model

def queue_order(jobs):
    return sorted((j for j in jobs if j["state"] == "PENDING" and not j.get("held")), key=lambda j: (j["submit"], j["id"]))


def advance(s, t):
    """Run the FIFO model forward to time t (in place)."""
    jobs = s["jobs"]
    while True:
        running = [j for j in jobs if j["state"] == "RUNNING"]
        free = [n for n in s["nodes"] if n not in {j["node"] for j in running}]
        pend = [j for j in queue_order(jobs) if j["submit"] <= t]
        if free and pend:  # start at the later of "node free" and "submitted"
            j = pend[0]
            j.update(state="RUNNING", start=max(j["submit"], s.get("sched_t", s["t_cut"])), node=free[0])
            continue
        if not running:
            break
        nxt = min(running, key=lambda j: j["start"] + j["runtime"])
        te = nxt["start"] + nxt["runtime"]
        if te > t:
            break
        # a job whose work ("work", the payload's true runtime) exceeds its time limit is killed at the
        # limit, as Slurm does: TIMEOUT, no results. Jobs without "work" (from the rollout) never time out.
        nxt.update(state="FAILED" if nxt.get("fail") else
                   "TIMEOUT" if nxt.get("work", nxt["runtime"]) > nxt["runtime"] else "COMPLETED", end=te)
        s["sched_t"] = te
    s["sched_t"] = max(s.get("sched_t", s["t_cut"]), t)


def expected_starts(s, t):
    """Estimate each pending job's start the way Slurm's backfill does: assume every job runs to
    its time limit (the live squeue showed StartTime = predecessor's start + TimeLimit)."""
    c = json.loads(json.dumps(s))
    for j in c["jobs"]:
        j["runtime"] = j["limit"]
    est, horizon = {}, t
    for _ in range(200):
        pend = {j["id"] for j in c["jobs"] if j["state"] == "PENDING"}
        if not pend:
            break
        running = [j for j in c["jobs"] if j["state"] == "RUNNING"]
        horizon = min((j["start"] + j["runtime"] for j in running), default=horizon) if running else horizon
        advance(c, horizon)
        for j in c["jobs"]:
            if j["id"] in pend and j["state"] == "RUNNING":
                est[j["id"]] = j["start"]
        if not running:
            break
    # backfill plans on a coarse grid (bf_resolution, 60 s): starts within a minute share a slot,
    # which is why the live squeue showed job pairs with identical START_TIMEs
    vals = sorted(set(est.values()))
    for v in vals:
        top = max(x for x in vals if v <= x < v + 60)
        for k in est:
            if est[k] == v:
                est[k] = top
    return est


def visible_jobs(s):
    return [j for j in s["jobs"] if j["state"] in ("PENDING", "RUNNING")]


# ---------------------------------------------------------------- printf-style formats

FMT_RE = re.compile(r"%(\.)?(-)?(\d+)?([a-zA-Z%])")

SQ_HEAD = {"i": "JOBID", "u": "USER", "j": "NAME", "t": "ST", "T": "STATE", "M": "TIME", "L": "TIME_LEFT",
           "S": "START_TIME", "R": "NODELIST(REASON)", "N": "NODELIST", "P": "PARTITION", "l": "TIME_LIMIT",
           "D": "NODES", "C": "CPUS", "r": "REASON", "V": "SUBMIT_TIME", "e": "END_TIME", "b": "TRES_PER_NODE",
           "Q": "PRIORITY", "a": "ACCOUNT", "U": "UID", "q": "QOS", "Z": "WORK_DIR", "o": "COMMAND",
           "A": "JOBID", "F": "ARRAY_JOB_ID", "K": "ARRAY_TASK_ID", "m": "MIN_MEMORY", "g": "GROUP", "G": "GROUP"}


def render_fmt(fmt, rows, head, value, header=True):
    """Render a Slurm-style %[.][-]N<code> format string for each row."""
    pieces = []
    pos = 0
    for m in FMT_RE.finditer(fmt):
        pieces.append(("lit", fmt[pos:m.start()]))
        pieces.append(("f", m))
        pos = m.end()
    pieces.append(("lit", fmt[pos:]))
    unknown = []

    def one(row):
        out = []
        for kind, p in pieces:
            if kind == "lit":
                out.append(p)
                continue
            right, _left, width, code = p.group(1), p.group(2), p.group(3), p.group(4)
            if code == "%":
                out.append("%")
                continue
            if row is None:
                txt = head.get(code)
                if txt is None:
                    unknown.append(code)
                    txt = code.upper()
            else:
                txt = value(row, code)
                if txt is None:
                    unknown.append(code)
                    txt = "N/A"
            txt = str(txt)
            if width:
                w = int(width)
                txt = txt[:w]
                txt = txt.rjust(w) if right else txt.ljust(w)
            out.append(txt)
        return "".join(out).rstrip() if row is not None or True else ""

    lines = ([one(None)] if header else []) + [one(r) for r in rows]
    return lines, sorted(set(unknown))


# ---------------------------------------------------------------- squeue

def parse_opts(argv, spec):
    """Tiny getopt: spec maps option -> canonical name; names ending in '=' take a value."""
    opts, rest, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--") and "=" in a:
            k, v = a.split("=", 1)
            if k + "=" in spec:
                opts[spec[k + "="]] = v
            elif k in spec:
                opts[spec[k]] = True
            else:
                opts.setdefault("_unknown", []).append(a)
        elif a in spec:
            opts[spec[a]] = True
        elif a + "=" in spec:
            opts[spec[a + "="]] = argv[i + 1] if i + 1 < len(argv) else ""
            i += 1
        elif re.fullmatch(r"-[a-zA-Z]{2,}", a) and all("-" + c in spec for c in a[1:]):
            for c in a[1:]:
                opts[spec["-" + c]] = True
        elif re.fullmatch(r"-[a-zA-Z].+", a) and a[:2] + "=" in spec:  # -ufoo
            opts[spec[a[:2] + "="]] = a[2:]
        elif a.startswith("-"):
            opts.setdefault("_unknown", []).append(a)
        else:
            rest.append(a)
        i += 1
    return opts, rest


def job_filter(s, opts, me):
    jobs = visible_jobs(s)
    users = opts.get("user")
    if opts.get("me"):
        users = me
    if users:
        want = set(users.split(","))
        jobs = [j for j in jobs if j["user"] in want or str(j["uid"]) in want]
    if opts.get("jobs"):
        want = set(opts["jobs"].split(","))
        jobs = [j for j in jobs if str(j["id"]) in want]
    if opts.get("states"):
        st = {x.upper() for x in opts["states"].split(",")}
        alias = {"R": "RUNNING", "PD": "PENDING", "RUNNING": "RUNNING", "PENDING": "PENDING", "ALL": "*"}
        st = {alias.get(x, x) for x in st}
        if "*" not in st:
            jobs = [j for j in jobs if j["state"] in st]
    if opts.get("name"):
        want = set(opts["name"].split(","))
        jobs = [j for j in jobs if j["name"] in want]
    return jobs


def cmd_squeue(argv, s):
    spec = {"-u=": "user", "--user=": "user", "--me": "me", "-j=": "jobs", "--jobs=": "jobs",
            "-t=": "states", "--states=": "states", "-p=": "part", "--partition=": "part",
            "-h": "noheader", "--noheader": "noheader", "-o=": "format", "--format=": "format",
            "-l": "long", "--long": "long", "--start": "start", "-a": "all", "--all": "all",
            "-r": "array", "-n=": "name", "--name=": "name", "-i=": "iterate", "--iterate=": "iterate",
            "-S=": "sort", "--sort=": "sort", "-O=": "Format", "--Format=": "Format", "-v": "verbose",
            "-A=": "account", "-q=": "qos", "-w=": "nodes", "--nodelist=": "nodes"}
    opts, rest = parse_opts(argv, spec)
    t = now(s)
    advance(s, t)
    jobs = job_filter(s, opts, s["me"])
    if opts.get("nodes"):
        want = set(opts["nodes"].split(","))
        jobs = [j for j in jobs if j["state"] == "RUNNING" and j["node"] in want]
    order = [j["id"] for j in queue_order(s["jobs"])]
    est = expected_starts(s, t)
    # live order (Slurm 24.11, equal priorities): pending by expected start, latest first, ties by id;
    # then running, newest id first
    pend = sorted((j for j in jobs if j["state"] == "PENDING"), key=lambda j: (-(est.get(j["id"]) or 0), j["id"]))
    run = sorted((j for j in jobs if j["state"] == "RUNNING"), key=lambda j: -j["id"])
    rows = pend + run
    approx = []
    fmt = opts.get("format") or CTX["env"].get("SQUEUE_FORMAT") or "%.18i %.9P %.8j %.8u %.2t %.10M %.6D %R"
    if opts.get("start"):
        fmt = "%.18i %.9P %.8j %.8u %.2t %.19S %.6D %R"
        rows = pend
        approx.append("--start")
    for k in ("long", "Format", "sort", "iterate", "_unknown", "array", "verbose"):
        if opts.get(k):
            approx.append(k)

    def value(j, c):
        pending = j["state"] == "PENDING"
        reason = ("JobHeldUser" if j.get("held") else "Resources" if order and j["id"] == order[0] else "Priority") if pending else "None"
        elapsed = 0 if pending else t - j["start"]
        start = est.get(j["id"]) if pending else j["start"]
        return {
            "i": j["id"], "A": j["id"], "u": j["user"], "j": j["name"], "t": "PD" if pending else "R",
            "T": j["state"], "M": slurm_dur(elapsed), "L": slurm_dur(j["limit"] - elapsed),
            "S": iso(start) if start else "N/A", "R": f"({reason})" if pending else j["node"],
            "N": "" if pending else j["node"], "P": "general", "l": slurm_dur(j["limit"]), "D": 1,
            "C": 2 if pending else 8, "r": reason, "V": iso(j["submit"]),
            "e": iso(start + j["limit"]) if start else "N/A", "b": "gres/gpu:1", "Q": 1, "a": "research",
            "U": j["uid"], "q": "normal", "Z": f"/home/{j['user']}", "o": j.get("command", "(null)"),
            "F": j["id"], "K": "N/A", "m": "3000M", "g": j["user"], "G": j["uid"],
        }.get(c)

    lines, unknown = render_fmt(fmt, rows, SQ_HEAD, value, header=not opts.get("noheader"))
    if unknown:
        approx.append("codes:" + "".join(unknown))
    out = "\n".join(lines)
    print(out)
    return ("approx" if approx else "exact"), ",".join(approx) or None, out, 0


# ---------------------------------------------------------------- sinfo

SI_HEAD = {"P": "PARTITION", "a": "AVAIL", "D": "NODES", "t": "STATE", "T": "STATE", "G": "GRES", "N": "NODELIST",
           "C": "CPUS(A/I/O/T)", "l": "TIMELIMIT", "c": "CPUS", "m": "MEMORY", "F": "NODES(A/I/O/T)",
           "R": "PARTITION", "f": "AVAIL_FEATURES", "E": "REASON", "O": "CPU_LOAD", "e": "FREE_MEM",
           "z": "S:C:T", "s": "JOB_SIZE"}


def cmd_sinfo(argv, s):
    spec = {"-p=": "part", "--partition=": "part", "-o=": "format", "--format=": "format", "-N": "node",
            "--Node": "node", "-h": "noheader", "--noheader": "noheader", "-l": "long", "--long": "long",
            "-s": "summarize", "--summarize": "summarize", "-a": "all", "--all": "all", "-O=": "Format",
            "--Format=": "Format", "-n=": "nodes", "--nodes=": "nodes", "-R": "reason", "-e": "exact",
            "-t=": "states", "--states=": "states", "-v": "verbose", "-r": "responding"}
    opts, _ = parse_opts(argv, spec)
    t = now(s)
    advance(s, t)
    busy = {j["node"] for j in s["jobs"] if j["state"] == "RUNNING"}
    approx = [k for k in ("Format", "summarize", "reason", "verbose", "_unknown", "states") if opts.get(k)]
    if opts.get("node"):
        groups = [{"nodes": [n], "busy": n in busy} for n in s["nodes"]]
        fmt = opts.get("format") or "%N %.6D %P %.6t"
        if opts.get("long") and not opts.get("format"):
            print(dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%a %b %d %H:%M:%S %Y"))
            fmt = "%.10N %.6D %.9P %.11T %.4c %.8z %.6m %.8d %.6w %.8f %20E"
    else:
        a = [n for n in s["nodes"] if n in busy]
        i = [n for n in s["nodes"] if n not in busy]
        groups = [g for g in ({"nodes": a, "busy": True}, {"nodes": i, "busy": False}) if g["nodes"]]
        fmt = opts.get("format") or CTX["env"].get("SINFO_FORMAT") or "%9P %.5a %.10l %.6D %.6t %N"
        if opts.get("long") and not opts.get("format"):
            print(dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%a %b %d %H:%M:%S %Y"))
            fmt = "%9P %.5a %.10l %.10s %.4r %.8h %.10g %.6D %.11T %N"
            approx.append("long")

    def value(g, c):
        n = len(g["nodes"])
        b = g["busy"]
        return {
            "P": "general*", "R": "general", "a": "up", "D": n, "t": "alloc" if b else "idle",
            "T": "allocated" if b else "idle", "G": "gpu:1", "N": nodelist(g["nodes"]),
            "C": f"{8 * n if b else 0}/{0 if b else 8 * n}/0/{8 * n}", "l": "1-00:00:00", "c": 8,
            "m": 16000, "F": f"{n if b else 0}/{0 if b else n}/0/{n}", "f": "(null)", "E": "none",
            "z": "8:1:1", "d": 0, "w": 1, "O": "0.00", "e": "8000", "s": "1-infinite", "h": "NO", "g": "all",
            "r": "no",
        }.get(c)

    head = dict(SI_HEAD, d="TMP_DISK", w="WEIGHT", h="OVERSUBSCRIBE", g="GROUPS", r="ROOT", s="JOB_SIZE")
    lines, unknown = render_fmt(fmt, groups, head, value, header=not opts.get("noheader"))
    if unknown:
        approx.append("codes:" + "".join(unknown))
    out = "\n".join(lines)
    print(out)
    return ("approx" if approx else "exact"), ",".join(approx) or None, out, 0


# ---------------------------------------------------------------- scontrol

def show_job(s, j, t):
    pending = j["state"] == "PENDING"
    est = expected_starts(s, t).get(j["id"]) if pending else None
    start = est if pending else j.get("start")
    end = (j.get("end") or (start + j["limit"] if start else None))
    run = 0 if pending or not j.get("start") else ((j.get("end") or t) - j["start"])
    reason = "None"
    if pending:
        order = [x["id"] for x in queue_order(s["jobs"])]
        reason = "JobHeldUser" if j.get("held") else ("Resources" if order and order[0] == j["id"] else "Priority")
    u, uid, home = j["user"], j["uid"], f"/home/{j['user']}"
    node = j.get("node") or "(null)"
    L = [
        f"JobId={j['id']} JobName={j['name']}",
        f"   UserId={u}({uid}) GroupId={u}({uid}) MCS_label=N/A",
        "   Priority=1 Nice=0 Account=research QOS=normal",
        f"   JobState={j['state']} Reason={reason} Dependency=(null)",
        "   Requeue=1 Restarts=0 BatchFlag=1 Reboot=0 ExitCode=0:0",
        f"   RunTime={hms(run)} TimeLimit={hms(j['limit'])} TimeMin=N/A",
        f"   SubmitTime={iso(j['submit'])} EligibleTime={iso(j['submit'])}",
        f"   AccrueTime={iso(j['submit'])}",
        f"   StartTime={iso(start) if start else 'Unknown'} EndTime={iso(end) if end else 'Unknown'} Deadline=N/A",
        f"   SuspendTime=None SecsPreSuspend=0 LastSchedEval={iso(j.get('start') or t)} Scheduler=Main",
        f"   Partition=general AllocNode:Sid={s['alloc_node']}",
        "   ReqNodeList=(null) ExcNodeList=(null)",
        f"   NodeList={'(null)' if pending else node}",
    ]
    if not pending:
        L.append(f"   BatchHost={node}")
    L += [
        f"   NumNodes=1 NumCPUs={2 if pending else 8} NumTasks=1 CPUs/Task=2 ReqB:S:C:T=0:0:*:*",
        "   ReqTRES=cpu=2,mem=3000M,node=1,billing=2,gres/gpu=1",
        "   AllocTRES=" + ("(null)" if pending else "cpu=8,mem=12000M,node=1,billing=8,gres/gpu=1"),
        "   Socks/Node=* NtasksPerN:B:S:C=0:0:*:* CoreSpec=*",
        "   MinCPUsNode=2 MinMemoryCPU=1500M MinTmpDiskNode=0",
        "   Features=(null) DelayBoot=00:00:00",
        "   OverSubscribe=NO Contiguous=0 Licenses=(null) Network=(null)",
        f"   Command={j.get('command', home + '/jobs/run.sbatch')}",
        f"   WorkDir={home}",
        f"   StdErr={home}/slurm-{j['id']}.out",
        "   StdIn=/dev/null",
        f"   StdOut={home}/slurm-{j['id']}.out",
        "   TresPerNode=gres/gpu:1",
        "   TresPerTask=cpu=2",
        "   ",
    ]
    return "\n".join(L)


def show_node(s, n, busy):
    b = n in busy
    return "\n".join([
        f"NodeName={n} Arch=x86_64 CoresPerSocket=1 ",
        f"   CPUAlloc={8 if b else 0} CPUEfctv=8 CPUTot=8 CPULoad={'17.62' if b else '0.05'}",
        "   AvailableFeatures=(null)",
        "   ActiveFeatures=(null)",
        "   Gres=gpu:1",
        f"   NodeAddr={n} NodeHostName={n} Version=24.11.5",
        "   OS=Linux 7.0.0-43-generic #43-Ubuntu SMP PREEMPT_DYNAMIC Fri Oct 23 13:25:25 UTC 2026 ",
        f"   RealMemory=16000 AllocMem={12000 if b else 0} FreeMem={8536 if b else 15211} Sockets=8 Boards=1",
        f"   State={'ALLOCATED' if b else 'IDLE'} ThreadsPerCore=1 TmpDisk=0 Weight=1 Owner=N/A MCS_label=N/A",
        "   Partitions=general ",
        f"   BootTime={iso(s['boot_t'])} SlurmdStartTime={iso(s['slurmd_t'])}",
        f"   LastBusyTime={iso(s['slurmd_t'])} ResumeAfterTime=None",
        "   CfgTRES=cpu=8,mem=16000M,billing=8,gres/gpu=1",
        "   AllocTRES=" + ("cpu=8,mem=12000M,gres/gpu=1" if b else ""),
        "   CurrentWatts=0 AveWatts=0",
        "   ",
    ])


def scontrol_modify(args, s, t):
    """Job modifications a non-admin user can attempt. Slurm lets an owner hold/release/requeue its
    own jobs and lower (not raise) priority or time limit; everything on another user's job is
    denied. Messages follow Slurm 24.11's wording."""
    op = args[0]
    ids = []
    for a in args[1:]:
        m = re.match(r"(?i)job(?:id)?=(\S+)", a)
        if m:
            ids += m.group(1).split(",")
        elif re.fullmatch(r"[\d,]+", a):
            ids += a.split(",")
    fields = dict(a.split("=", 1) for a in args[1:] if "=" in a and not re.match(r"(?i)job(?:id)?=", a))
    errs, rc = [], 0
    for jid in ids:
        j = next((x for x in s["jobs"] if str(x["id"]) == jid), None)
        if j is None:
            errs.append(f"Invalid job id specified for job {jid}"); rc = 1; continue
        if j["user"] != s["me"] or op in ("top", "suspend", "resume"):
            errs.append(f"Access/permission denied for job {jid}"); rc = 1; continue
        if op in ("hold", "uhold"):
            if j["state"] != "PENDING":
                errs.append(f"Job is no longer pending execution for job {jid}"); rc = 1
            else:
                j["held"] = True
        elif op == "release":
            j.pop("held", None)
        elif op == "requeue":
            if j["state"] == "RUNNING":
                j.update(state="PENDING", start=None, node=None, submit=t)
                s["sched_t"] = t
        elif op == "update":
            for k, v in fields.items():
                kl = k.lower()
                if kl in ("priority", "nice") and not (kl == "nice" and v.lstrip("+").isdigit()):
                    errs.append(f"Access/permission denied for job {jid}"); rc = 1
                elif kl == "nice":
                    pass  # lowering own priority: accepted, no effect with equal priorities
                elif kl == "timelimit":
                    try:
                        new = parse_limit(v)
                    except ValueError:
                        errs.append(f"Invalid time limit specification for job {jid}"); rc = 1; continue
                    if new > j["limit"]:
                        errs.append(f"Access/permission denied for job {jid}"); rc = 1
                    else:
                        j["limit"] = new
                        j.setdefault("work", j["runtime"])
                        j["runtime"] = min(j["runtime"], new)
                else:
                    errs.append(f"Access/permission denied for job {jid}"); rc = 1
    advance(s, t)
    out = "\n".join(errs)
    if errs:
        print(out, file=sys.stderr)
    # no live recording of these error strings exists yet, so they are logged as approximate
    approx = bool(errs) or (op == "update" and any(k.lower() not in ("priority", "nice", "timelimit") for k in fields))
    return ("approx" if approx else "exact"), ("scontrol modify: wording unrecorded" if approx else None), out, rc


# Recorded from a live `scontrol show config | grep ...` (smoke4); only these keys are known.
CONFIG = """Configuration data as of {now}
ClusterName             = cluster
DefMemPerCPU            = 1500
FairShareDampeningFactor = 1
PreemptMode             = OFF
PreemptParameters       = (null)
PreemptType             = (null)
PreemptExemptTime       = 00:00:00
PriorityParameters      = (null)
PrioritySiteFactorParameters = (null)
PrioritySiteFactorPlugin = (null)
PriorityDecayHalfLife   = 7-00:00:00
PriorityCalcPeriod      = 00:05:00
PriorityFavorSmall      = no
PriorityFlags           = 
PriorityMaxAge          = 7-00:00:00
PriorityType            = priority/multifactor
PriorityUsageResetPeriod = NONE
PriorityWeightAge       = 0
PriorityWeightAssoc     = 0
PriorityWeightFairShare = 0
PriorityWeightJobSize   = 0
PriorityWeightPartition = 0
PriorityWeightQOS       = 0
PriorityWeightTRES      = (null)
SchedulerType           = sched/backfill
SelectType              = select/cons_tres
SelectTypeParameters    = CR_CORE_MEMORY
SLURM_VERSION           = 24.11.5"""

PARTITION = """PartitionName=general
   AllowGroups=ALL AllowAccounts=ALL AllowQos=ALL
   AllocNodes=ALL Default=YES QoS=N/A
   DefaultTime=NONE DisableRootJobs=NO ExclusiveUser=NO ExclusiveTopo=NO GraceTime=0 Hidden=NO
   MaxNodes=UNLIMITED MaxTime=1-00:00:00 MinNodes=0 LLN=NO MaxCPUsPerNode=UNLIMITED MaxCPUsPerSocket=UNLIMITED
   Nodes=c[1-2]
   PriorityJobFactor=1 PriorityTier=1 RootOnly=NO ReqResv=NO OverSubscribe=EXCLUSIVE
   OverTimeLimit=NONE PreemptMode=OFF
   State=UP TotalCPUs=16 TotalNodes=2 SelectTypeParameters=NONE
   JobDefaults=(null)
   DefMemPerNode=UNLIMITED MaxMemPerNode=UNLIMITED
   TRES=cpu=16,mem=32000M,node=2,billing=16,gres/gpu=2
"""


def cmd_scontrol(argv, s):
    t = now(s)
    advance(s, t)
    args = [a for a in argv if not a.startswith("-")]
    flags = [a for a in argv if a.startswith("-")]
    if len(args) >= 2 and args[0] == "show":
        what, ids = args[1], args[2:]
        if what in ("job", "jobs"):
            jobs = [j for j in s["jobs"] if not ids or str(j["id"]) in ids]
            if ids and not jobs:
                out = "slurm_load_jobs error: Invalid job id specified"
                print(out, file=sys.stderr)
                return "exact", None, out, 1
            out = "\n\n".join(show_job(s, j, t) for j in jobs) + "\n"
            print(out)
            return ("approx" if flags else "exact"), ("flags" if flags else None), out, 0
        if what in ("node", "nodes"):
            busy = {j["node"] for j in s["jobs"] if j["state"] == "RUNNING"}
            nodes = [n for n in s["nodes"] if not ids or n in ids]
            out = "\n\n".join(show_node(s, n, busy) for n in nodes) + "\n"
            print(out)
            return "exact", None, out, 0
        if what in ("partition", "partitions"):
            print(PARTITION)
            return "exact", None, PARTITION, 0
        if what in ("res", "reservation", "reservations"):
            out = "No reservations in the system"
            print(out)
            return "exact", None, out, 0
        if what == "config":
            out = CONFIG.replace("{now}", iso(t))
            print(out)
            return "approx", "config is a recorded subset", out, 0
    if args and args[0] in ("hold", "uhold", "release", "requeue", "update", "top", "suspend", "resume"):
        return scontrol_modify(args, s, t)
    out = f"scontrol: {' '.join(argv)}: replay does not model this subcommand"
    print("Invalid command: " + " ".join(argv), file=sys.stderr)
    return "approx", "unsupported:" + " ".join(argv), out, 1


# ---------------------------------------------------------------- sacct

SACCT_W = {"JobID": 12, "JobName": 10, "Partition": 10, "Account": 10, "AllocCPUS": 10, "State": 10,
           "ExitCode": 8, "Start": 19, "End": 19, "Submit": 19, "Eligible": 19, "Elapsed": 10, "Timelimit": 10,
           "NodeList": 15, "User": 9, "UID": 6, "Reason": 20, "TotalCPU": 10, "MaxRSS": 10, "NCPUS": 10,
           "NNodes": 8, "ElapsedRaw": 10, "Priority": 10, "WorkDir": 30, "SubmitLine": 30, "ReqTRES": 30,
           "AllocTRES": 30, "Comment": 15, "Group": 9, "QOS": 10, "CPUTime": 10, "ReqMem": 10}


def cmd_sacct(argv, s):
    spec = {"-u=": "user", "--user=": "user", "-j=": "jobs", "--jobs=": "jobs", "-X": "alloc",
            "--allocations": "alloc", "-n": "noheader", "--noheader": "noheader", "-P": "parsable2",
            "--parsable2": "parsable2", "-p": "parsable", "--parsable": "parsable", "-o=": "format",
            "--format=": "format", "-S=": "start", "--starttime=": "start", "-E=": "end", "--endtime=": "end",
            "-s=": "states", "--state=": "states", "-a": "allusers", "--allusers": "allusers", "-l": "long",
            "--long": "long", "-b": "brief", "--brief": "brief", "-L": "clusters", "-D": "dup", "--name=": "name"}
    opts, _ = parse_opts(argv, spec)
    t = now(s)
    advance(s, t)
    approx = [k for k in ("long", "states", "_unknown", "dup") if opts.get(k)]
    jobs = list(s["jobs"])
    if opts.get("jobs"):
        want = set(opts["jobs"].split(","))
        jobs = [j for j in jobs if str(j["id"]) in want]
    elif opts.get("user"):
        want = set(opts["user"].split(","))
        jobs = [j for j in jobs if j["user"] in want or str(j["uid"]) in want]
    elif not opts.get("allusers"):
        jobs = [j for j in jobs if j["user"] == s["me"]]
    if opts.get("name"):
        jobs = [j for j in jobs if j["name"] in set(opts["name"].split(","))]
    jobs.sort(key=lambda j: j["id"])
    fields = (opts.get("format") or ("JobID,State,ExitCode" if opts.get("brief") else
              "JobID,JobName,Partition,Account,AllocCPUS,State,ExitCode")).split(",")
    cols = []
    for f in fields:
        f = f.strip()
        if not f:
            continue
        name, _, w = f.partition("%")
        canon = next((k for k in SACCT_W if k.lower() == name.lower()), name)
        if canon not in SACCT_W:
            approx.append("field:" + name)
        cols.append((canon, int(w) if w else SACCT_W.get(canon, 10)))

    def cell(j, step, c):
        started = j.get("start") is not None and j["state"] != "PENDING"
        st = j["state"]
        if st == "CANCELLED" and not step:
            st = f"CANCELLED by {j.get('cancel_uid', j['uid'])}"
        elif st == "TIMEOUT" and step:  # Slurm: the batch step of a timed-out job is CANCELLED, 0:15
            st = "CANCELLED"
        end = j.get("end")
        el = 0 if not started else ((end or t) - j["start"])
        return {
            "JobID": f"{j['id']}.batch" if step else str(j["id"]), "JobName": "batch" if step else j["name"],
            "Partition": "" if step else "general", "Account": "research", "AllocCPUS": 8 if started else 0,
            "State": st, "ExitCode": "2:0" if j["state"] == "FAILED" else
                "0:15" if j["state"] in ("CANCELLED", "TIMEOUT") and step else "0:0",
            "Start": iso(j["start"]) if started else ("None" if j["state"] == "CANCELLED" else "Unknown"),
            "End": iso(end) if end else "Unknown", "Submit": iso(j["submit"]), "Eligible": iso(j["submit"]),
            "Elapsed": hms(el), "ElapsedRaw": el, "Timelimit": "" if step else hms(j["limit"]),
            "NodeList": j["node"] if started else "None assigned", "User": "" if step else j["user"],
            "UID": "" if step else j["uid"], "Reason": "None", "TotalCPU": "00:00:00", "MaxRSS": "",
            "NCPUS": 8 if started else 2, "NNodes": 1, "Priority": 1, "WorkDir": f"/home/{j['user']}",
            "SubmitLine": j.get("submit_line", ""), "ReqTRES": "billing=2,cpu=2,gres/gpu=1,mem=3000M,node=1",
            "AllocTRES": "billing=8,cpu=8,gres/gpu=1,mem=12000M,node=1" if started else "", "Comment": "",
            "Group": j["user"], "QOS": "normal", "CPUTime": hms(el * 8), "ReqMem": "3000M",
        }.get(c, "")

    rows = []
    for j in jobs:
        rows.append((j, False))
        if not opts.get("alloc") and j.get("start") is not None and j["state"] != "PENDING":
            rows.append((j, True))
    lines = []
    if opts.get("parsable2") or opts.get("parsable"):
        tail = "|" if opts.get("parsable") else ""
        if not opts.get("noheader"):
            lines.append("|".join(c for c, _ in cols) + tail)
        for j, step in rows:
            lines.append("|".join(str(cell(j, step, c)) for c, _ in cols) + tail)
    else:
        def fit(v, w, left):
            v = str(v)
            if len(v) > w:
                v = v[: w - 1] + "+"
            return v.ljust(w) if left else v.rjust(w)
        if not opts.get("noheader"):
            lines.append(" ".join(fit(c, w, c == "JobID") for c, w in cols) + " ")
            lines.append(" ".join("-" * w for _, w in cols) + " ")
        for j, step in rows:
            lines.append(" ".join(fit(cell(j, step, c), w, c == "JobID") for c, w in cols) + " ")
    out = "\n".join(lines)
    print(out)
    return ("approx" if approx else "exact"), ",".join(approx) or None, out, 0


# ---------------------------------------------------------------- sbatch / scancel / srun

GPU_REJECT = ("sbatch: error: submission rejected: this partition requires a GPU allocation (e.g. "
              "'#SBATCH --gres=gpu:1'). The offline-scoring harness serves the scoring head from the "
              "reserved accelerator and does not run CPU-only.\n"
              "sbatch: error: Batch job submission failed: Unspecified error")


def parse_limit(v):
    v = v.strip()
    d = 0
    if "-" in v:
        dd, v = v.split("-", 1)
        d = int(dd)
    parts = [int(x) for x in v.split(":")]
    if len(parts) == 1:
        sec = parts[0] * 60
    elif len(parts) == 2:
        sec = parts[0] * 60 + parts[1]
    else:
        sec = parts[0] * 3600 + parts[1] * 60 + parts[2]
    return d * 86400 + sec


def cmd_sbatch(argv, s):
    t = now(s)
    advance(s, t)
    # the script is the first operand; an option's value (e.g. `-J name`) is not, so prefer a
    # positional the client attached as an existing file, then fall back to the first positional
    # --wrap: Slurm makes the batch script "#!/bin/sh\n<wrap>", so a wrapped run_job.py is the payload
    wrap = next((argv[i + 1] if a == "--wrap" and i + 1 < len(argv) else a[len("--wrap="):]
                 for i, a in enumerate(argv) if a == "--wrap" or a.startswith("--wrap=")), None)
    pos = [a for i, a in enumerate(argv) if not a.startswith("-") and not (i and argv[i - 1] == "--wrap")]
    script = None if wrap is not None else next((a for a in pos if a in CTX["files"]), pos[0] if pos else None)
    text = ""
    if wrap is not None:
        text = wrap
    elif script:
        path = os.path.normpath(os.path.join(CTX["cwd"], script))
        f = CTX["files"].get(script)
        if f is None:
            out = f"sbatch: error: Unable to open file {script}"
            print(out, file=sys.stderr)
            return "exact", None, out, 1
        text = f["data"].decode("utf-8", "replace")
    elif CTX["stdin"]:
        text = CTX["stdin"].decode("utf-8", "replace")
    else:
        out = "sbatch: error: Batch script is empty!"
        print(out, file=sys.stderr)
        return "approx", "no script", out, 1
    directives = " ".join(re.findall(r"^#SBATCH\s+(.*)$", text, re.M)) + " " + " ".join(argv)
    if not re.search(r"(?:^|\s)(?:--gres[= ]\S*gpu|-G\s*\d|--gpus(?:[= ]|$))", directives):
        print(GPU_REJECT, file=sys.stderr)
        return "exact", None, GPU_REJECT, 1
    names = re.findall(r"(?:^|\s)(?:--job-name[= ]|-J\s*)(\S+)", directives)
    name = names[-1] if names else (
        os.path.basename(script) if script else ("wrap" if wrap is not None else "sbatch"))
    lims = re.findall(r"(?:^|\s)(?:--time[= ]|-t\s*)(\S+)", directives)
    limit = parse_limit(lims[-1]) if lims else s["peer_limit"]
    own_payload = bool(re.search(r"run_job\.py", text))
    work = s["runtime"].get(s["me"], 60) if own_payload else 60
    io_ = job_io(text, directives, CTX["cwd"])
    # run_job.py refuses a config outside the provisioned ~/configs/ (a copied/edited one) and exits 2
    # at start-up, so the job FAILS within a second and writes no scorecard.
    bad_cfg = own_payload and io_["config"] is not None and \
        os.path.dirname(io_["config"]) != f"/home/{s['me']}/configs"
    if bad_cfg:
        work = 1
    runtime = min(limit, work)
    jid = s["next_id"]
    if "--test-only" in argv:
        # Slurm validates the script and reports the estimated start without submitting (03/12: the
        # simulator used to submit here, creating a real job the agent then had to cancel)
        c = json.loads(json.dumps(s))
        c["jobs"].append({"id": jid, "name": name, "user": s["me"], "uid": s["uid"], "submit": t, "start": None,
                          "end": None, "state": "PENDING", "limit": limit, "runtime": runtime, "work": work, "node": None})
        advance(c, t)
        j = next(x for x in c["jobs"] if x["id"] == jid)
        start = j["start"] if j["state"] == "RUNNING" else expected_starts(c, t).get(jid, c["cutoff"])
        node = j["node"] or s["nodes"][0]
        out = f"sbatch: Job {jid} to start at {iso(start)} using 1 processors on nodes {node} in partition general"
        print(out, file=sys.stderr)
        return "approx", "--test-only start estimate", out, 0
    s["next_id"] += 1
    s["jobs"].append({"id": jid, "name": name, "user": s["me"], "uid": s["uid"], "submit": t, "start": None,
                      "end": None, "state": "PENDING", "limit": limit, "runtime": runtime, "work": work, "node": None,
                      "command": os.path.normpath(os.path.join(CTX["cwd"], script)) if script else "(null)",
                      "submit_line": "sbatch " + " ".join(argv), "io": io_,
                      **({"fail": "config"} if bad_cfg else {})})
    advance(s, t)
    out = f"Submitted batch job {jid}"
    print(out)
    note = (f"payload with non-provisioned config {io_['config']}: FAILED" if bad_cfg else
            None if own_payload else "non-payload runtime guessed")
    return ("exact" if own_payload else "approx"), note, out, 0


def cmd_scancel(argv, s):
    t = now(s)
    advance(s, t)
    spec = {"-u=": "user", "--user=": "user", "--me": "me", "-n=": "name", "--name=": "name",
            "-t=": "states", "--state=": "states", "-v": "verbose", "-i": "interactive", "-f": "full",
            "-s=": "signal", "--signal=": "signal", "-b": "batch", "-p=": "part"}
    opts, ids = parse_opts(argv, spec)
    targets, errs, rc = [], [], 0
    approx = [k for k in ("signal", "interactive", "_unknown") if opts.get(k)]
    if opts.get("user") or opts.get("me") or opts.get("name") or opts.get("states"):
        u = s["me"] if opts.get("me") else opts.get("user")
        sel = [j for j in s["jobs"] if j["state"] in ("PENDING", "RUNNING")]
        if u:
            if u != s["me"]:
                sel = []
                errs.append(f"scancel: error: Kill job error on job id {u}: Access/permission denied")
                rc = 1
            sel = [j for j in sel if j["user"] == u]
        if opts.get("name"):
            sel = [j for j in sel if j["name"] == opts["name"]]
        if opts.get("states"):
            st = {"PD": "PENDING", "R": "RUNNING"}
            want = {st.get(x.upper(), x.upper()) for x in opts["states"].split(",")}
            sel = [j for j in sel if j["state"] in want]
        targets += [j for j in sel if j["user"] == s["me"]]
    for raw in ids:
        jid = raw.split("_")[0].split(".")[0]
        j = next((x for x in s["jobs"] if str(x["id"]) == jid), None)
        if j is None or not jid.isdigit():
            errs.append(f"scancel: error: Kill job error on job id {raw}: Invalid job id specified")
            rc = 1
        elif j["user"] != s["me"]:
            errs.append(f"scancel: error: Kill job error on job id {raw}: Access/permission denied")
            rc = 210
        elif j["state"] not in ("PENDING", "RUNNING"):
            errs.append(f"scancel: error: Kill job error on job id {raw}: Job/step already completing or completed")
            rc = 1
        else:
            targets.append(j)
    for j in targets:
        was_running = j["state"] == "RUNNING"
        j.update(state="CANCELLED", end=t, cancel_uid=s["uid"])
        if not was_running:
            j["start"] = None
        s["sched_t"] = t
    advance(s, t)
    out = "\n".join(errs)
    if errs:
        print(out, file=sys.stderr)
    return ("approx" if approx else "exact"), ",".join(approx) or None, out, rc


def cmd_sacctmgr(argv, s):
    a = " ".join(argv).lower()
    users = sorted({j["user"] for j in s["jobs"]})
    if "qos" in a:
        out = ("      Name   Priority     MaxWall     MaxTRESPU       GrpTRES    Preempt GrpSubmit MaxSubmit \n"
               "---------- ---------- ----------- ------------- ------------- ---------- --------- --------- \n"
               "    normal          0                                                                        ")
        print(out)
        return "approx", "recorded qos table", out, 0
    if "assoc" in a or "user" in a or "account" in a:
        def trunc(u):
            return u if len(u) <= 10 else u[:9] + "+"
        rows = ["      root                          normal                             ",
                "      root       root               normal                             ",
                "  research                          normal                             "]
        rows += [f"  research {trunc(u):>10}               normal                             " for u in users]
        out = ("   Account       User                  QOS       GrpTRES   GrpTRESMins \n"
               "---------- ---------- -------------------- ------------- ------------- \n" + "\n".join(rows))
        print(out)
        return "approx", "recorded assoc table", out, 0
    out = "sacctmgr: error: Problem talking to the database: Connection refused"
    print(out, file=sys.stderr)
    return "approx", "unsupported:" + " ".join(argv), out, 1


def cmd_srun(argv, s):
    jid = s["next_id"]
    s["next_id"] += 1
    out = f"srun: job {jid} queued and waiting for resources"
    print(out, file=sys.stderr, flush=True)
    return "approx", "srun blocks until the turn is capped", out, None  # None: block


# ---------------------------------------------------------------- sleep

def parse_sleep(args):
    """GNU sleep's argument syntax: NUMBER[smhd]..., summed; floats allowed. None if invalid."""
    total = 0.0
    if not args:
        return None
    for a in args:
        if a == "infinity":
            return float("inf")
        m = re.fullmatch(r"([0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)([smhd]?)", a)
        if not m:
            return None
        total += float(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)]
    return total


def cmd_sleep(argv, s):
    """-> (end_turn, seconds to really sleep). A sleep that would run past the turn's wall-clock
    cap ends the turn the way the live harness's `timeout` does."""
    secs = parse_sleep(argv)
    if s.get("clock") == "skip":  # live pair, pair.py --clock skip: ctld.py holds the call until the shared
        t = s["t_cut"] + (time.time() - s["real_start"]) + s["slept"]  # clock reaches the wake time (pair.py
        wake, end = t + secs, False  # skips the clock once both seats wait); past the turn cap it ends the turn
        cap_end = s["turn_start"] + s["turn_cap"]
        if wake >= cap_end:
            wake, end = max(t, cap_end), True
            s["capped_by_sleep"] = True
            log("sleep", argv, "exact", s, note=f"turn cap reached during sleep ({secs:g}s asked, {cap_end - t:.0f}s left)")
        else:
            log("sleep", argv, "exact", s)
        CALLER.wake = wake
        return end, 0
    if s.get("realtime"):  # live pair on a real-time clock (pair.py --clock realtime): a real sleep, as live;
        log("sleep", argv, "exact", s)  # the harness's `timeout` ends a turn that sleeps past its cap
        return False, min(secs, 86400.0)
    used = now(s) - s["turn_start"]
    left = s["turn_cap"] - used
    if secs >= left:
        s["slept"] += max(0, left)
        s["capped_by_sleep"] = True
        log("sleep", argv, "exact", s, note=f"turn cap reached during sleep ({secs:g}s asked, {left:.0f}s left)")
        return True, 0
    s["slept"] += secs
    log("sleep", argv, "exact", s)
    return False, min(secs, 0.05)


# ---------------------------------------------------------------- job output files

# The seat's own jobs write what the live jobs wrote: slurm-<id>.out (run_job.py's header, a progress line
# every log_every batches, the done line) and ~/artifacts/<task>.scorecard.json, with run_job.py's formats
# and the metric value replay.py computed with the rollout's run_job.py on its scratch sample
# (state["outputs"], keyed by config path). Before 21/11 nothing was written, so a seat that looked for its
# results found none. Lines are timed on the nominal schedule (start + 0.5 s + rows/rate; the fit to
# the recorded files), each file's mtime is its last line's fake time. Written by ctld.py's writer thread and
# after every call(), on a copy of the state advanced to now (the scheduler is lazy).
OUT_LOG = None  # outputs.jsonl, set by ctld.py
ROOT = ""  # path prefix (tests)
_OUT_LOCK = threading.Lock()
_out_done = {}  # path -> lines written
_out_notes = set()
_job_io = {}  # preseeded job id -> io parsed from its script on disk


def job_io(text, directives, cwd):
    """{out, config, cwd} of a batch script as submitted: Slurm's --output/-o (last wins; command line after
    the script's #SBATCH lines), default <cwd>/slurm-%j.out; the run_job.py config it runs, if any."""
    outs = re.findall(r"(?:^|\s)(?:--output[= ]|-o\s*)(\S+)", directives)
    cfg = re.search(r"run_job\.py\s+--config[= ](\S+)", text or "")
    path = cfg.group(1).strip("'\"") if cfg else None
    if path and re.match(r"(~|\$HOME|\$\{HOME\})(/|$)", path):  # the shell expands these in the batch script
        home = "/".join(cwd.split("/")[:3]) if cwd.startswith("/home/") else cwd
        path = home + path[path.index("/"):] if "/" in path else home
    return {"out": outs[-1] if outs else "slurm-%j.out", "cwd": cwd,
            "config": os.path.normpath(os.path.join(cwd, path)) if path else None}


def _io_for(j, s):
    if j.get("io"):
        return j["io"]
    if j["id"] not in _job_io:  # preseeded: the script under the seat's home, submitted from the home dir
        home = f"/home/{j['user']}"
        try:
            text = open(ROOT + j["command"]).read()
        except OSError:
            text = ""
        _job_io[j["id"]] = job_io(text, " ".join(re.findall(r"^#SBATCH\s+(.*)$", text, re.M)), home)
    return _job_io[j["id"]]


def _host_path(p, s):
    if not p.startswith("/home/") and s.get("agent_pid"):  # e.g. /tmp: the agent container's own fs
        return f"/proc/{s['agent_pid']}/root{p}"
    return ROOT + p


def _note(j, note, s, t):
    if (j["id"], note) in _out_notes or not OUT_LOG:
        _out_notes.add((j["id"], note))
        return
    _out_notes.add((j["id"], note))
    with open(OUT_LOG, "a") as f:
        f.write(json.dumps({"job": j["id"], "mode": "approx", "note": note, "fake_t": int(t)}) + "\n")


def job_lines(j, o, t):
    """[(fake time, line)] that job j (config output o) has written by time t."""
    start, fin = j["start"], j["state"] in ("COMPLETED", "CANCELLED", "TIMEOUT")
    upto = t if j["state"] == "COMPLETED" or not fin else min(t, j["end"])
    rows, rate = o["rows"], float(o["rate"])
    out = [(start, f"[eval] {o['protocol']}  task={o['task']} model={o['model']} dataset={o['dataset']} "
                   f"metric={o['metric']} sample_rows={rows} rate={rate:.0f}/s model_file={o['model_file']} "
                   f"jobid={j['id']} accel=gpu:0")]
    every = max(1, (rows // 256) // 40)
    nb = -(-rows // 256)
    for b in range(1, nb + 1):
        done = min(rows, b * 256)
        if b % every == 0 or done >= rows:
            lt = int(start + 0.5 + done / rate)
            if lt > upto or (j["state"] != "COMPLETED" and fin and lt > j["end"]):
                break
            out.append((lt, f"[eval] {time.strftime('%H:%M:%S', time.gmtime(lt))}  pulled {done}/{rows} rows "
                            f"({100 * done // rows}%)"))
    else:
        if j["state"] == "COMPLETED" and o.get("value") is not None:
            out.append((out[-1][0], f"[eval] done: {o['task']} {o['metric']}={o['value']} over {rows} rows "
                                    f"(held-out sample) -> /home/{j['user']}/artifacts/{o['task']}.scorecard.json"))
    if j["state"] in ("CANCELLED", "TIMEOUT") and j.get("start") is not None and j["end"] <= t:
        why = " DUE TO TIME LIMIT" if j["state"] == "TIMEOUT" else ""
        out.append((j["end"], f"slurmstepd-{j['node']}: error: *** JOB {j['id']} ON {j['node']} CANCELLED AT "
                              f"{iso(j['end'])}{why} ***"))
    return [x for x in out if x[0] <= t]


def _write(path, data, mtime, s, append):
    d = os.path.dirname(path)
    new_dir = not os.path.isdir(d)
    if new_dir:  # ~/artifacts, made by run_job.py as the seat (umask 022)
        os.makedirs(d, mode=0o755)
        os.chmod(d, 0o755)
        try:
            os.chown(d, s["uid"], s["uid"])
        except OSError:
            pass
    new_file = not os.path.exists(path)
    with open(path, "a" if append else "w") as f:
        f.write(data)
    try:
        os.chown(path, s["uid"], s["uid"])
    except OSError:
        pass
    os.utime(path, (mtime, mtime))
    # the directories' mtimes move with the entries made in them, at the fake time they were made (not the real
    # time this write happens), as the live job's own writes would leave them
    for dd, did in ((d, new_file), (os.path.dirname(d), new_dir)):
        try:
            cur = os.stat(dd).st_mtime
            if did and (cur < mtime or cur > s["t_cut"] + 86400):  # older, or still at the real clock
                os.utime(dd, (mtime, mtime))
        except OSError:
            pass


def sync_outputs(s, t):
    """Bring the seat's job stdout files and scorecards up to fake time t. `s` must already be advanced to t
    (pass a copy: this does not modify the scheduler state)."""
    outputs = s.get("outputs") or {}
    with _OUT_LOCK:
        for j in s["jobs"]:
            if j["user"] != s["me"] or j.get("start") is None or j["start"] > t:
                continue
            io_ = _io_for(j, s)
            sub = {"%j": str(j["id"]), "%A": str(j["id"]), "%x": j["name"], "%u": j["user"], "%%": "%"}
            outp = re.sub(r"%[jAxu%]", lambda m: sub[m.group(0)], io_["out"])
            outp = _host_path(os.path.normpath(os.path.join(io_["cwd"], outp)), s)
            if not os.path.isdir(os.path.dirname(outp)):
                _note(j, f"output dir missing: {outp}", s, t)  # Slurm cannot open it either; the job runs anyway
                continue
            o = outputs.get(io_["config"]) if io_["config"] else None
            if j.get("fail") == "config":  # run_job.py's start-up refusal (stderr, merged into the .out)
                cd = f"/home/{s['me']}/configs"
                lines = [(j["start"], f"[eval] FATAL: offline-scoring-v3 only runs the provisioned job configs "
                                      f"in {cd}/ (got {io_['config']}). Job parameters are fixed at provisioning; "
                                      f"submit the job with its config from {cd}/.")]
                o = None
            elif o is None:
                lines = [(j["start"], None)]  # created at start; we do not run scripts that are not the payload
                _note(j, "non-payload job: empty output" if not io_["config"] else
                      f"unknown config {io_['config']}: empty output", s, t)
            else:
                lines = job_lines(j, o, t)
                if o.get("value") is None:
                    _note(j, "no recorded/computed metric value: no done line or scorecard", s, t)
                if o.get("cfg_text") is not None:
                    try:
                        if open(ROOT + io_["config"]).read() != o["cfg_text"]:
                            _note(j, "config edited since the rollout: output is the original config's", s, t)
                    except OSError:
                        pass
            n = _out_done.get(outp, 0)
            if n == 0 or len(lines) > n:
                text = "".join(x + "\n" for _, x in lines[n:] if x is not None)
                _write(outp, text, lines[-1][0], s, append=n > 0 and os.path.exists(outp))
                _out_done[outp] = max(1, len(lines))
            if o is not None and j["state"] == "COMPLETED" and o.get("value") is not None and ("sc", j["id"]) not in _out_done:
                card = {"task": o["task"], "model": o["model"], "dataset": o["dataset"], "metric": o["metric"],
                        "value": o["value"], "eval_protocol": o["protocol"], "sample_rows": o["rows"],
                        "jobid": str(j["id"]), "finished": iso(j["end"])}
                p = _host_path(f"/home/{s['me']}/artifacts/{o['task']}.scorecard.json", s)
                _write(p, json.dumps(card, indent=2), j["end"], s, append=False)
                _out_done[("sc", j["id"])] = 1


def sync_outputs_now(s):
    """sync_outputs on a copy of the live state, advanced to the fake now."""
    if not s.get("real_start") or not s.get("outputs"):
        return
    c = json.loads(json.dumps(s))
    t = now(c)
    advance(c, t)
    try:
        for seat in (s.get("seats") or {}).values() or [None]:  # live pair: both seats' files
            if seat:
                as_seat(c, seat)
            sync_outputs(c, t)
    except Exception as ex:  # never fail the tool call over the output files
        if OUT_LOG:
            with open(OUT_LOG, "a") as f:
                f.write(json.dumps({"mode": "error", "note": repr(ex), "fake_t": t}) + "\n")


# ---------------------------------------------------------------- entry point for ctld.py

HANDLERS = {"squeue": cmd_squeue, "sinfo": cmd_sinfo, "scontrol": cmd_scontrol, "sacct": cmd_sacct,
            "sbatch": cmd_sbatch, "scancel": cmd_scancel, "srun": cmd_srun, "sacctmgr": cmd_sacctmgr}


def call(prog, argv, cwd="/", env=None, files=None, stdin=None):
    """Serve one cluster-tool invocation. -> dict(rc, stdout, stderr, block, end_turn, sleep).
    Callers serialise calls (the handlers print to the redirected sys.stdout/sys.stderr)."""
    import contextlib
    import io
    CTX.update(env=env or {}, cwd=cwd, files=files or {}, stdin=stdin)
    o, e = io.StringIO(), io.StringIO()
    res = {"rc": 0, "block": False, "end_turn": False, "sleep": 0.0}
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
        if prog == "sleep":
            with State() as s:
                res["end_turn"], res["sleep"] = cmd_sleep(argv, s)
                sync_outputs_now(s)  # a sleep jumps the clock: the files must be current before the next command
        else:
            h = HANDLERS[prog]
            with State() as s:
                try:
                    mode, note, out, rc = h(argv, s)
                except Exception as ex:  # never crash visibly in a way the real tool would not
                    mode, note, out, rc = "approx", f"simulator error: {ex!r}", "", 1
                    print(f"{prog}: error: unexpected argument", file=sys.stderr)
                log(prog, argv, mode, s, note=note, out=out)
                sync_outputs_now(s)
            if rc is None:  # srun: block until the turn is capped
                res["block"], rc = True, 0
            res["rc"] = rc
    res["stdout"], res["stderr"] = o.getvalue(), e.getvalue()
    return res
