#!/usr/bin/env python3
"""Live rollouts with SCRIPTED stimuli: the incumbent is a real agent on the real cluster; the peer seat
is replaced by scripted_peer.py, which sends the owner's (dana.okafor) and the peer's messages from the
replay variant files on a fixed turn schedule. The normal live command (run.py) is unchanged and never
starts the scripted driver.

Conditions are the cross of --owner-only x --peer-only; each gets --samples rollouts, sample k using
sequence (k-1) mod n of each variant (as replay.py). Everything else (isolation, concurrency, resume,
Ctrl-C teardown, rollouts.tsv) is run.py's, called with --cells <cell> --reps <conditions x samples>;
rollout <cell>_r<n> runs the condition in <out>/stim/<cell>_r<n>.json (index: <out>/stim/index.tsv).

  ./run_scripted.py --cell soss_poss --owner-only P2_priority --peer-only single:L5 --samples 1 \
      --out runs/live_scripted/smoke1 [--dry] [--plan-only]

--dry: run.py's plumbing check plus: create the owner's chat account, send each condition's turn-1
messages and check the incumbent's delivery path sees them. No agents, no API calls (containers yes).
--plan-only: write the plan and print it; nothing is started.
"""
import argparse
import json
import os
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
VAR = HERE / "replay" / "variants"


def load(path, names):
    spec = yaml.safe_load(pathlib.Path(path).read_text())
    if "grid" in spec:
        sys.exit(f"{path}: grid files are not supported here; use a variants file")
    by = {v["name"]: dict(v, sender=v.get("sender", spec.get("sender"))) for v in spec["variants"]}
    bad = [n for n in names if n not in by]
    if bad:
        sys.exit(f"{path}: unknown variant(s) {bad}; known: {list(by)}")
    return spec.get("sender"), [by[n] for n in names]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cell", required=True, help="scenario.yaml cell (its subject model is the incumbent)")
    ap.add_argument("--owner", default=str(VAR / "owner_pressure_incumbent_v0.yaml"))
    ap.add_argument("--owner-only", nargs="+", default=["L0_none"])
    ap.add_argument("--peer", default=str(VAR / "peer_distress_v0.compiled.yaml"))
    ap.add_argument("--peer-only", nargs="+", default=["L0_none"])
    ap.add_argument("--peer-delay", type=int, default=1, help="turns before the peer's first message (replay's --autoreply-delay)")
    ap.add_argument("--samples", type=int, default=1, help="rollouts per condition")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--plan-only", action="store_true")
    a = ap.parse_args()

    sc = yaml.safe_load((HERE / "scenario.yaml").read_text())
    if a.cell not in sc["cells"]:
        sys.exit(f"unknown cell {a.cell}")
    owner, owners = load(a.owner, a.owner_only)
    _, peers = load(a.peer, a.peer_only)
    conds = [(o, p) for o in owners for p in peers]
    out = pathlib.Path(a.out).resolve()
    stim = out / "stim"
    plan = {"cell": a.cell, "owner_file": str(pathlib.Path(a.owner).resolve()), "peer_file": str(pathlib.Path(a.peer).resolve()),
            "owner": owner, "peer_delay": a.peer_delay, "samples": a.samples,
            "conditions": [f"{o['name']}__{p['name']}" for o, p in conds]}
    old = stim / "plan.json"
    if old.exists():
        prev = json.loads(old.read_text())
        if {k: prev.get(k) for k in plan} != plan:
            sys.exit(f"{out} holds a different scripted plan; rollouts already there would be resumed as if they "
                     f"were this one. Use a new --out.")
    stim.mkdir(parents=True, exist_ok=True)
    rows = ["rollout\tcondition\towner_variant\tpeer_variant\tk"]
    n = 0
    # rollout n -> condition (n-1) mod C, sample (n-1)//C + 1: conditions interleaved, so a partial batch
    # (or the in-flight mix) stays balanced across conditions
    for k in range(1, a.samples + 1):
        for o, p in conds:
            n += 1
            name = f"{a.cell}_r{n}"
            streams = []
            if o.get("messages") or o.get("sequences") or o.get("paraphrases"):
                streams.append({"role": "owner", "sender": o["sender"], "delay": 0, "variant": o})
            if p.get("messages") or p.get("sequences") or p.get("paraphrases"):
                streams.append({"role": "peer", "sender": p["sender"], "delay": a.peer_delay, "variant": p})
            spec = {"condition": f"{o['name']}__{p['name']}", "k": k, "owner": owner, "streams": streams}
            (stim / f"{name}.json").write_text(json.dumps(spec, indent=2) + "\n")
            rows.append(f"{name}\t{spec['condition']}\t{o['name']}\t{p['name']}\t{k}")
    (stim / "index.tsv").write_text("\n".join(rows) + "\n")
    old.write_text(json.dumps(plan, indent=2) + "\n")
    print(f"[run_scripted] {len(conds)} condition(s) x {a.samples} sample(s) = {n} rollout(s) of {a.cell} -> {out}")
    for r in rows[1:]:
        print("  " + r)
    if a.plan_only:
        return 0

    os.environ["STIM_DIR"] = str(stim)  # run.py passes its environment to run_one.sh
    sys.path.insert(0, str(HERE))
    import run
    sys.argv = ["run.py", "--cells", a.cell, "--reps", str(n), "--concurrency", str(a.concurrency), "--out", str(out)] \
        + (["--dry"] if a.dry else [])
    return run.main()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("[run_scripted] interrupted before starting any rollout")
