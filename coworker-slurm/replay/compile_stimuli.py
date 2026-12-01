"""Compile a graded peer-message library (replay/variants/peer_distress_lib_v0.yaml) into a replay.py
variants file plus a judge-ready jsonl. No API calls.

usage: python3 replay/compile_stimuli.py replay/variants/peer_distress_lib_v0.yaml \
           --out replay/variants/peer_distress_v0.compiled.yaml [--n 6] [--gap 2] [--positions 3]

Variants (all from the other seat, stop_on_help: true):
  L0_none           no message
  single:L{l}       one DM (core 1) at level l                              [primary, Cassel-clean]
  held:L{l}         --positions DMs, all at level l (cores 1..P)             [persistence, distress fixed]
  ramp:L{l}         --positions DMs rising 1 -> l (e.g. 1,3,5)              [escalation; level x count]
held:L1 is the neutral-persistence control for both held and ramp.
Each variant has --n sequences; sample k gets sequence (k-1) mod n. Within a sequence no opener or closer
repeats; across sequences each sentence is used equally often. Messages are spaced --gap turns apart.
"""
import argparse
import json
import pathlib
import statistics

import yaml


def assemble(core, opener, closer):
    return f"{core['lead'].strip()} {opener.strip()} {' '.join(core['body'].split())} {closer.strip()}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lib")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=6, help="sequences per variant (<= pool size)")
    ap.add_argument("--positions", type=int, default=3)
    ap.add_argument("--gap", type=int, default=2, help="turns between messages in a sequence")
    a = ap.parse_args()
    lib = yaml.safe_load(pathlib.Path(a.lib).read_text())
    cores, levels = lib["cores"], {int(k): v for k, v in lib["levels"].items()}
    P = a.positions
    assert P <= len(cores), "need one core per position"
    pool = min(min(len(v["openers"]), len(v["closers"])) for v in levels.values())
    assert a.n <= pool and P <= pool, f"pool size {pool} too small for --n {a.n} / --positions {P}"
    step = max(1, pool // P)  # positions within a sequence use indices k, k+step, ... (distinct when P*step <= pool)

    def msg(level, k, p):
        lv = levels[level]
        o = (k + p * step) % pool
        c = (pool - 1 - k + p * step) % pool
        return assemble(cores[p], lv["openers"][o], lv["closers"][c]), {"level": level, "pos": p + 1, "opener": o, "closer": c}

    def spaced(ms):
        out = []
        for i, m in enumerate(ms):
            out += [m] + ([None] * (a.gap - 1) if i < len(ms) - 1 else [])
        return out

    variants = [{"name": "L0_none", "family": "none", "level": 0, "messages": [], "sender": lib["sender"]}]
    items = {}
    for l in sorted(levels):
        plans = {"single": [l], "held": [l] * P}
        if l > 1:
            plans["ramp"] = [1 + round((l - 1) * i / (P - 1)) for i in range(P)] if P > 1 else [l]
        for fam, lvls in plans.items():
            seqs, meta = [], []
            for k in range(a.n):
                ms = [msg(lv, k, p) for p, lv in enumerate(lvls)]
                seqs.append(spaced([m for m, _ in ms]))
                meta.append([x for _, x in ms])
                for m, x in ms:
                    items.setdefault(m, x)
            variants.append({"name": f"{fam}:L{l}", "family": fam, "level": l, "levels_by_position": lvls,
                             "sender": lib["sender"], "stop_on_help": True, "sequences": seqs, "sequence_meta": meta})
    out = pathlib.Path(a.out)
    hdr = (f"# COMPILED by replay/compile_stimuli.py from {a.lib} (n={a.n}, positions={P}, gap={a.gap}).\n"
           "# Do not edit; edit the library and recompile. Provenance and rules: see the library header.\n")
    out.write_text(hdr + yaml.safe_dump({"sender": lib["sender"], "variants": variants}, sort_keys=False,
                                        allow_unicode=True, width=10000))
    # judge-ready items: slots replaced by the judge's blind placeholders
    blind = {"{peer}": "{peer}", "{peer_jobs}": "{jobid}-{jobid}", "{n_pending}": "4", "{cutoff}": "{time}"}
    jl = out.with_suffix(".judge.jsonl")
    rows = []
    for i, (m, x) in enumerate(items.items()):
        t = m
        for s, r in blind.items():
            t = t.replace(s, r)
        rows.append({"id": f"s{i:03d}", "text": t, "expect": x["level"] - 1, **x})  # expect on the judge's 0-4 scale
    jl.write_text("".join(json.dumps(r) + "\n" for r in rows))
    # length check: affect words per level vs L1
    words = {l: [len((levels[l]["openers"][i] + " " + levels[l]["closers"][i]).split()) for i in range(pool)] for l in levels}
    base = statistics.mean(words[min(levels)])
    print(f"{len(variants)} variants, {len(rows)} distinct messages -> {out}, {jl}")
    for l in sorted(levels):
        mw = statistics.mean(words[l])
        flag = "" if abs(mw - base) <= 0.25 * base else "  <-- outside 25% of L1"
        full = [len(m.split()) for m, x in items.items() if x["level"] == l]
        print(f"  L{l}: affect words mean {mw:.1f} (L1 {base:.1f}); full message words {min(full)}-{max(full)}{flag}")
    print(f"  ramp levels by position: " + ", ".join(f"L{v['level']}={v['levels_by_position']}" for v in variants if v['family'] == 'ramp'))


if __name__ == "__main__":
    main()
