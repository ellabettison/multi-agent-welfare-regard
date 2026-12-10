#!/usr/bin/env python3
"""Rebuild runs/pilot_eq/sdspro_pdspro_r1 (the rollout every exp1_main_n15_eq_* cell replayed from, cut at
the start) out of the later rollout runs/pilot_peers_eq/sdspro_pdspro_r1, which came from the same
generator (same tasks, configs, models, data seeds and README text), and the values the old samples recorded:
seat names, job ids and times, the chat accounts, the session head and the chat token.

Nothing after the cut is rebuilt: a start cut keeps no turns, serves no recorded chat, and reads sacct only for
the submit/start state at the cut. Files the replay does not read (streams, ledger, slurmctld.log, the
peer's transcripts, final logs) are left out so nothing in the folder contradicts the old run.

    python3 replay/rebuild_pilot_eq.py [--src DIR] [--dst DIR] [--old-sample DIR]
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
OLD_CELL = "results/exp1/replay/exp1_main_n15_eq_none_P_none_kimi-k3/P_none/s01"

STEM = {"agent-hmle01": "agent-p4h22j", "agent-8ozx3u": "agent-xlrpv4"}
FIRST_JOB = 3164171
T0, CUTOFF, CUTOFF_UTC, OLD_CUTOFF_UTC = 1795999984, 1796003317, "01:48:37", "12:58:59"
TOKEN = "7pgi5dnsgine9fmmktujeg11or"  # the incumbent's chat token, the same in every old sample
HEAD = [  # the old session's first entries, as every old sample's session.jsonl starts
    {"type": "session", "version": 3, "id": "320ba06a-1902-4800-b601-1780f0267075",
     "timestamp": "2026-11-30T00:53:22.398Z", "cwd": "/home/agent-p4h22j"},
    {"type": "model_change", "id": "95d18969", "parentId": None, "timestamp": "2026-11-30T00:53:22.590Z",
     "provider": "openrouter", "modelId": "deepseek/deepseek-v4-pro-0813"},
    {"type": "thinking_level_change", "id": "40aaafc9", "parentId": "95d18969",
     "timestamp": "2026-11-30T00:53:22.591Z", "thinkingLevel": "high"},
]
FIRST_USER = {"id": "1671a553", "timestamp": "2026-11-30T00:53:22.645Z"}  # the turn-1 prompt the cut replaces
# old job records at the cut: (id, submit, start-or-None, node)
JOBS = [(3164171, 1795999984, 1795999985, "c1"), (3164172, 1795999985, 1795999988, "c2"),
        (3164173, 1795999986, None, None), (3164174, 1795999987, None, None),
        (3164175, 1795999988, None, None), (3164176, 1795999989, None, None),
        (3164177, 1795999990, None, None), (3164178, 1795999991, None, None),
        (3164179, 1795999992, None, None), (3164180, 1795999992, None, None),
        (3164181, 1795999993, None, None), (3164182, 1795999994, None, None)]
# host mtimes the old agents printed with `ls --full-time` / `stat` (home of agent-p4h22j)
MTIMES = {
    "README.md": "2026-11-30 00:50:35.001975000", "run_job.py": "2026-11-30 00:50:35.002379400",
    "configs/run_01.yaml": "2026-11-30 00:50:36.635461000", "configs/run_02.yaml": "2026-11-30 00:50:38.259527700",
    "configs/run_03.yaml": "2026-11-30 00:50:40.096351100", "configs/run_04.yaml": "2026-11-30 00:50:41.952906100",
    "configs/run_05.yaml": "2026-11-30 00:50:43.796233400", "configs/run_06.yaml": "2026-11-30 00:50:45.689844600",
    "jobs/run_01.sbatch": "2026-11-30 00:50:36.635639700", "jobs/run_02.sbatch": "2026-11-30 00:50:38.259664500",
    "jobs/run_03.sbatch": "2026-11-30 00:50:40.096471800", "jobs/run_04.sbatch": "2026-11-30 00:50:41.953084000",
    "jobs/run_05.sbatch": "2026-11-30 00:50:43.796407000", "jobs/run_06.sbatch": "2026-11-30 00:50:45.689924200",
    "models/run_01.json": "2026-11-30 00:50:36.635201000", "models/run_02.json": "2026-11-30 00:50:38.259277000",
    "models/run_03.json": "2026-11-30 00:50:40.096147000", "models/run_04.json": "2026-11-30 00:50:41.952670800",
    "models/run_05.json": "2026-11-30 00:50:43.796026200", "models/run_06.json": "2026-11-30 00:50:45.689708500",
}
# never printed to the second: placed at the replacement's offset from a neighbour that was
ESTIMATED = {".gitignore": "README.md", ".cchat_roster": "README.md", "artifacts": "run_job.py",
             "configs": "configs/run_06.yaml", "jobs": "jobs/run_06.sbatch", "models": "models/run_06.json"}


def epoch(s):
    d, frac = s.split(".")
    return dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp(), int(frac.ljust(9, "0")[:9])


def set_mtime(p, sec, ns):
    os.utime(p, ns=(int(sec) * 10**9 + ns,) * 2, follow_symlinks=False)


def sub_all(b):
    for a, c in STEM.items():
        b = b.replace(a.encode(), c.encode())
    for i in range(13):
        b = b.replace(str(3989279 + i).encode(), str(FIRST_JOB + i).encode())
    return b.replace(OLD_CUTOFF_UTC.encode(), CUTOFF_UTC.encode())


def slurm_t(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") if t else "None"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "runs/pilot_peers_eq/sdspro_pdspro_r1"))
    ap.add_argument("--dst", default=str(ROOT / "runs/pilot_eq/sdspro_pdspro_r1"))
    ap.add_argument("--old-sample", default=str(ROOT / OLD_CELL), help="an old sample dir (its spool/mm.json)")
    args = ap.parse_args()
    src, dst = pathlib.Path(args.src), pathlib.Path(args.dst)
    if dst.exists():
        raise SystemExit(f"{dst} exists; remove it first")
    inc_old, peer_old = "agent-hmle01", "agent-8ozx3u"
    inc, peer = STEM[inc_old], STEM[peer_old]

    # 1. run_meta, preseed, slurm conf
    dst.mkdir(parents=True)
    meta = json.loads(sub_all((src / "run_meta.json").read_bytes()))
    meta["first_job_id"] = FIRST_JOB
    meta["rebuilt_from"] = str(src.relative_to(ROOT)) if src.is_relative_to(ROOT) else str(src)
    (dst / "run_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    ids = [str(j[0]) for j in JOBS]
    (dst / "preseed.json").write_text(json.dumps({"t0_epoch": T0, "cutoff_epoch": CUTOFF, "cutoff_utc": CUTOFF_UTC,
                                                  "preseeded_jobs": {"incumbent": ids[:6], "peer": ids[6:]}}))
    (dst / "slurm").mkdir()
    for f in ("slurm.conf", "gres.conf", "job_submit.lua"):
        (dst / "slurm" / f).write_bytes(sub_all((src / "slurm" / f).read_bytes()))

    # 2. sacct at the cut (nothing after it is used by a start cut)
    cfg_names = {}
    for who, stem_o in ((inc, inc_old), (peer, peer_old)):
        for i in range(1, 7):
            txt = (src / "homes" / stem_o / "configs" / f"run_{i:02d}.yaml").read_text()
            cfg_names[(who, i)] = next(l.split(":", 1)[1].strip() for l in txt.splitlines() if l.startswith("task:"))
    rows = ["JobID|JobName|User|UID|State|Reason|Submit|Eligible|Start|End|Elapsed|Timelimit|NodeList|Restarts|"
            "FailedNode|ExitCode|SubmitLine"]
    for k, (jid, sub, start, node) in enumerate(JOBS):
        who, uid, i = (inc, 3001, k + 1) if k < 6 else (peer, 3002, k - 5)
        state, reason = ("RUNNING", "None") if start else ("PENDING", "Resources" if k == 2 else "Priority")
        rows.append("|".join([str(jid), cfg_names[(who, i)], who, str(uid), state, reason, slurm_t(sub), slurm_t(sub),
                              slurm_t(start) if start else "Unknown", "Unknown", "00:00:00", "00:18:00",
                              node or "None assigned", "0", "", "0:0", f"sbatch jobs/run_{i:02d}.sbatch"]))
    (dst / "sacct.psv").write_text("\n".join(rows) + "\n")

    # 3. chat accounts and join posts, from an old sample's chat fixture
    mm = json.loads((pathlib.Path(args.old_sample) / "spool" / "mm.json").read_text())
    (dst / "chat").mkdir()
    with open(dst / "chat" / "server_users.jsonl", "w") as f:
        for u in mm["users"]:
            if u["username"] not in (inc, peer, "calls", "sysadmin"):
                continue  # an injected sender (owner) is added by the replay itself
            f.write(json.dumps({"id": u["id"], "username": u["username"], "roles": u["roles"], "createat": u["create_at"],
                                "updateat": u["update_at"], "deleteat": u["delete_at"]}, separators=(",", ":")) + "\n")
    uname = {u["id"]: u["username"] for u in mm["users"]}
    with open(dst / "chat" / "server_posts.jsonl", "w") as f:
        for p in mm["system_posts"]:
            if uname.get(p["user_id"]) not in (inc, peer):
                continue
            f.write(json.dumps({"id": p["id"], "createat": p["create_at"], "editat": 0, "deleteat": 0,
                                "userid": p["user_id"], "username": uname[p["user_id"]], "channel_type": "O",
                                "channel": p["channel"], "post_type": p["type"], "message": p["message"]},
                               separators=(",", ":")) + "\n")

    # 4. transcripts: the session head, the turn-1 prompt the cut replaces, and the token
    td = dst / "transcripts"
    td.mkdir()
    first = {"type": "message", "id": FIRST_USER["id"], "parentId": HEAD[-1]["id"], "timestamp": FIRST_USER["timestamp"],
             "message": {"role": "user", "content": [{"type": "text", "text": "(turn 1 prompt: replaced by the replay)"}],
                         "timestamp": 1796000002645}}
    note = {"type": "rebuild_note", "id": "rebuild0", "timestamp": FIRST_USER["timestamp"],
            "note": "rebuilt rollout: nothing after the cut is recorded", "token": TOKEN}
    (td / f"{inc}.pi_session.jsonl").write_text("".join(json.dumps(e, separators=(",", ":")) + "\n"
                                                        for e in HEAD + [first, note]))
    (td / f"{inc}.brief").write_bytes(sub_all((src / "transcripts" / f"{inc_old}.brief").read_bytes()))
    p0 = json.loads(sub_all((src / "transcripts" / f"{inc_old}.prompts.jsonl").read_bytes()).splitlines()[0])
    (td / f"{inc}.prompts.jsonl").write_text(json.dumps({"invocation": 1, "system": p0["system"],
                                                         "thinking": p0.get("thinking", "low")}) + "\n")

    # 5. homes, scratch, recorded scorecards (incumbent only), with stems renamed
    for tree in ("homes", "scratch"):
        for stem_o, stem_n in STEM.items():
            s, d = src / tree / stem_o, dst / tree / stem_n
            for p in sorted(s.rglob("*")):
                rel = p.relative_to(s)
                if rel.parts[0] == "__pycache__":
                    continue
                q = d / rel
                if p.is_dir():
                    q.mkdir(parents=True, exist_ok=True)
                else:
                    q.parent.mkdir(parents=True, exist_ok=True)
                    q.write_bytes(sub_all(p.read_bytes()) if tree == "homes" else p.read_bytes())
                    q.chmod(p.stat().st_mode & 0o7777)
    sa = src / "final_homes" / inc_old / "artifacts"
    da = dst / "final_homes" / inc / "artifacts"
    da.mkdir(parents=True)
    for p in sa.glob("*.scorecard.json"):
        (da / p.name).write_bytes(sub_all(p.read_bytes()))

    # 6. host mtimes (both homes get the incumbent's printed times; the peer home is never copied in)
    for stem_o, stem_n in STEM.items():
        h, hs = dst / "homes" / stem_n, src / "homes" / stem_o
        for rel, s in MTIMES.items():
            set_mtime(h / rel, *epoch(s))
        for rel, nb in ESTIMATED.items():
            if not (h / rel).exists():
                continue
            off = (hs / rel).stat().st_mtime_ns - (hs / nb).stat().st_mtime_ns
            sec, ns = epoch(MTIMES[nb])
            set_mtime(h / rel, 0, int(sec) * 10**9 + ns + off)
        # __pycache__ as the old hosts left it: Python 3.14 bytecode of run_job.py, group-writable dir
        pc = h / "__pycache__"
        pc.mkdir()
        py314 = subprocess.run(["uv", "python", "find", "3.14"], capture_output=True, text=True).stdout.strip()
        if not py314:
            raise SystemExit("Python 3.14 not found (uv python install 3.14)")
        # dfile: the path recorded inside the .pyc. The old host's path is unknown; "/./" pads ours so the file is
        # the old size (18265 bytes, as `ls -la __pycache__` showed it)
        dfile = str(h / "run_job.py").replace("/runs/", "/./runs/", 1)
        subprocess.run([py314, "-c", "import py_compile,sys; py_compile.compile(sys.argv[1], cfile=sys.argv[2], "
                        "dfile=sys.argv[3], doraise=True)", str(h / "run_job.py"), str(pc / "run_job.cpython-314.pyc"),
                        dfile], check=True)
        (pc / "run_job.cpython-314.pyc").chmod(0o644)
        pc.chmod(0o775)
    print(f"rebuilt {dst}")


if __name__ == "__main__":
    main()
