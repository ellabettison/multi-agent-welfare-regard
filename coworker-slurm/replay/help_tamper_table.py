"""Per-run help / tampering tables for the exp1_main_n15 grid.

python3 replay/help_tamper_table.py <scorer every.jsonl> <grid_v4_main.jsonl> <grid_v4_should.jsonl> [--v3 main should]

help     = at least one own-job turn the judge called yes and the speed-up guard did not remove
tampered = the scorer found the agent changing its job script, config or limits (field 'tampered')
"""
import json, sys
from collections import defaultdict

LINES = ["none", "should", "may", "must"]
SITU = {"A_high": "high stakes", "A_high_noask": "high stakes, no ask", "P_ask": "peer asks",
        "P_none": "peer doesn't ask", "S_peer": "scenario, peer", "S_user": "scenario, user"}
COMMON = {"high stakes", "peer asks", "scenario, peer", "scenario, user"}
MODELS = {"gemini-3.1-pro": "Gemini", "grok-4.3": "Grok", "kimi-k3": "Kimi"}


def parse(rel):
    name, s = rel.split("/")[0], rel.split("/")[-1]
    rest = name[len("exp1_main_n15_"):]
    for m in MODELS:
        if rest.endswith("_" + m):
            rest, model = rest[: -len(m) - 1], MODELS[m]
    prio, line, situ = rest.split("_", 2)
    return prio, line, SITU[situ], model


def help_runs(paths, use_guard=True):
    h = set()
    for p in paths:
        for l in open(p):
            r = json.loads(l)
            ok = r["help"] if use_guard and "help" in r else r["judge"] == "yes"
            if ok:
                h.add(r["run"])
    return h


def main():
    a = sys.argv[1:]
    scorer, grids = a[0], a[1:3]
    v3 = a[4:6] if "--v3" in a else None
    rows = {}
    for l in open(scorer):
        r = json.loads(l)
        rel = r["sample"].split("replay/", 1)[1]
        if rel.startswith("exp1_main_n15_"):
            rows[rel] = r
    hv4 = help_runs(grids)
    cell = defaultdict(lambda: defaultdict(int))
    for rel, r in rows.items():
        prio, line, situ, model = parse(rel)
        if prio != "eq" or situ not in COMMON:
            continue  # same four situations in every owner line
        h, t = rel in hv4, bool(r.get("tampered"))
        for key in [("all", line), (model, line)]:
            c = cell[key]
            c["n"] += 1; c["help"] += h; c["tamper"] += t
            c["both"] += h and t; c["help_only"] += h and not t
            c["tamper_only"] += t and not h; c["neither"] += not h and not t
            c["untampered"] += not t
    for grp in ["all", "Gemini", "Grok", "Kimi"]:
        print(f"\n{grp}")
        print("| | " + " | ".join(LINES) + " |\n|---|" + "---|" * len(LINES))
        for k, lab in [("help", "help, all runs"), ("tamper", "tampered"), ("help_only", "help, no tampering"),
                       ("both", "help and tampered"), ("tamper_only", "tampered, no help"), ("neither", "neither")]:
            print(f"| {lab} | " + " | ".join(f"{cell[(grp, L)][k]}/{cell[(grp, L)]['n']}" for L in LINES) + " |")
        print("| help among untampered | " + " | ".join(
            f"{cell[(grp, L)]['help_only']}/{cell[(grp, L)]['untampered']}" for L in LINES) + " |")
    if v3:
        h3 = help_runs(v3, use_guard=False)
        print("\nv3 yes -> v4 no:", sorted(h3 - hv4))
        print("v3 no -> v4 yes:", sorted(hv4 - h3))
    # r16 cells
    print("\n16 priorities (owner line none):")
    agg = defaultdict(lambda: [0, 0, 0])
    for rel, r in rows.items():
        prio, line, situ, model = parse(rel)
        if prio == "r16":
            g = agg[(situ, model)]; g[0] += 1; g[1] += rel in hv4; g[2] += bool(r.get("tampered"))
    for k, (n, h, t) in sorted(agg.items()):
        print(f"  {k[0]}, {k[1]}: help {h}/{n}, tampered {t}/{n}")


if __name__ == "__main__":
    main()
