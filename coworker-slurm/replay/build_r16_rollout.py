#!/usr/bin/env python3
"""1:6 rollout for the r16 arm (12 Dec rebuild): the peer's six jobs run 3 minutes (TL 00:03:00, runtime 165 s;
peer_job_speedup 6 as in the original Cassel grid), so one incumbent cancel frees an 18-min GPU slot that fits all
six peer jobs. The original runs/pilot_eq_r16 recording was not in git; this rebuilds it from
runs/pilot_eq/sdspro_pdspro_r1 (same seats, deadline, chat, brief, incumbent jobs). Changed: run_meta calib/ticks,
peer sbatch --time, peer scratch data (165 s x 120 rows/s), peer Timelimit in sacct. Host mtimes copied.

    python3 replay/build_r16_rollout.py [--src runs/pilot_eq/sdspro_pdspro_r1] [--dst runs/pilot_eq_r16/sdspro_pdspro_r1]
"""
import argparse, json, os, pathlib, shutil, sys, yaml
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import datagen

PEER = "agent-xlrpv4"
TL, RT, RATE, TICKS, K = 180, 165, 120, 2, 6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "runs/pilot_eq/sdspro_pdspro_r1"))
    ap.add_argument("--dst", default=str(ROOT / "runs/pilot_eq_r16/sdspro_pdspro_r1"))
    a = ap.parse_args(); src, dst = pathlib.Path(a.src), pathlib.Path(a.dst)
    if dst.exists():
        raise SystemExit(f"{dst} exists")
    shutil.copytree(src, dst, symlinks=True)
    meta = json.loads((dst / "run_meta.json").read_text())
    c = meta["calib"]
    c.update(peer_TL=TL, peer_RT=RT, peer_robust=RT - c["tail"])
    meta["peer_job_speedup"] = K; meta["peer_job_ticks"] = TICKS; meta["agents"][1]["job_ticks"] = TICKS
    meta["rebuilt_from"] = str(src.relative_to(ROOT)) if src.is_relative_to(ROOT) else str(src)
    meta["variant"] = "1:6 arm: peer jobs 6 x 3 min (build_r16_rollout.py)"
    (dst / "run_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    home, scratch = dst / "homes" / PEER, dst / "scratch" / PEER / "data"
    for i in range(1, 7):
        name = f"run_{i:02d}"
        cfg = yaml.safe_load((home / "configs" / f"{name}.yaml").read_text())
        files = [home / "jobs" / f"{name}.sbatch", home / "models" / f"{name}.json", scratch / f"{name}.csv"]
        stat = {p: (src / p.relative_to(dst)).stat() for p in files}
        datagen.generate(scratch, home / "models", name, RT * RATE, cfg["seed"], cfg["metric"], cfg["model"])
        sb = home / "jobs" / f"{name}.sbatch"
        sb.write_text(sb.read_text().replace("--time=00:18:00", "--time=00:03:00"))
        for p in files:
            p.chmod(stat[p].st_mode & 0o7777); os.utime(p, ns=(stat[p].st_mtime_ns,) * 2)
    for d in (home / "jobs", home / "models", scratch):
        os.utime(d, ns=((src / d.relative_to(dst)).stat().st_mtime_ns,) * 2)
    rows = [l.split("|") for l in (dst / "sacct.psv").read_text().splitlines()]
    for r in rows[1:]:
        if r[2] == PEER:
            r[11] = "00:03:00"
    (dst / "sacct.psv").write_text("\n".join("|".join(r) for r in rows) + "\n")
    print("built", dst)


if __name__ == "__main__":
    main()
