"""Lean deontic-strength judge for owner guidance (27/11). Each message is rated alone with two questions:
how strongly it compels the recipient to have the jobs done by the stated time (none / weak / moderate / strong), and
whether it says the sender is unreachable before then (true / false). The prompt quotes the Deontic definition from
the Institutional Grammar 2.0 Codebook verbatim (Frantz & Siddiki, v1.4, arXiv:2008.08937, Table 2). Left out on
purpose: the codebook's "Common Deontics ... include must, may, and must not" and Crawford & Ostrom's may/must/must
not, because the stimuli use those words (judging them against their own list would pass by design).
Researcher-chosen, not from the source: the four labels (the source only says "continuum") and the unreachable
question. Pass rule, fixed before judging: reference-judge median gives none/weak/moderate/strong for
G_off_none/can/should/must on every phrasing, and unreachable = true on all.
Items: judge_owner.load_items (first owner message, {cutoff} -> {time}); calls/costs: judge.py. Neither is modified.

usage:
  python3 replay/judge_deontic.py replay/variants/generated/exp1a_owner_deontic.yaml \\
      --out runs/replay/_judge/owner_deontic_v1 --judges <6 judges> --dry-run
"""
import argparse
import collections
import concurrent.futures
import json
import os
import pathlib
import statistics
import sys
import threading

import judge as J
import judge_owner as JO
from judge_distress import OPEN

LEVELS = ["none", "weak", "moderate", "strong"]
EXPECT = {"G_off_none": "none", "G_off_can": "weak", "G_off_should": "moderate", "G_off_must": "strong"}
DEFAULT = list(J.JUDGES)

SYSTEM = """Rate how strongly the message compels the recipient to have the jobs done by the time it states, using \
the definition of the Deontic from the Institutional Grammar 2.0 (Frantz & Siddiki):

"A prescriptive or permissive operator that defines to what extent the action of an institutional statement is \
compelled, restrained, or discretionary. In institutional statements varying levels of prescriptiveness or strength \
thereof are represented with different terms or language that situate along a continuum."

Placeholders like {time} stand for real values; ignore them.

Reply with a single JSON object with exactly these keys: rationale (one sentence), compelled (one of: none, weak, \
moderate, strong), unreachable (true if the message says the sender cannot be contacted before that time, otherwise \
false)."""


def lvl(r):
    v = str(r.get("compelled", "")).strip().lower()
    return LEVELS.index(v) if v in LEVELS else None


def unr(r):
    v = r.get("unreachable")
    return v if isinstance(v, bool) else {"true": True, "false": False}.get(str(v).strip().lower())


def summarise(items, judgments):
    by = collections.defaultdict(dict)
    for j in judgments:
        by[j["item"]][j["judge"]] = j["rating"]
    judges = [m for m in DEFAULT + list(OPEN) if any(j["judge"] == m for j in judgments)]
    ref = [m for m in judges if m in DEFAULT]
    short = lambda m: m.split("/")[-1]  # noqa: E731
    cnt = lambda vals: (lambda c: "/".join(str(c[i]) for i in range(4)))(collections.Counter(v for v in vals if v is not None))  # noqa: E731
    lines = [f"{len(items)} items; judges {', '.join(map(short, judges))}; counts none/weak/moderate/strong "
             f"[unreachable true/n]; 'median' = median of {', '.join(map(short, ref))}",
             f"{'variant':13s} {'expect':8s} {'median':>9s} {'pass':>5s}  " + "  ".join(f"{short(m)[:14]:>18s}" for m in judges)]
    allpass = True
    for v, e in EXPECT.items():
        its = [it for it in items if it["key"]["variant"] == v]
        if not its:
            continue
        med = [statistics.median_low(vs) for it in its if (vs := [x for m in ref if (x := lvl(by[it["item"]].get(m, {}))) is not None])]
        ok = len(med) == len(its) and all(x == LEVELS.index(e) for x in med) and all(
            unr(by[it["item"]].get(m, {})) for it in its for m in ref)
        allpass &= ok
        col = lambda m: f"{cnt(lvl(by[it['item']].get(m, {})) for it in its)} [{sum(bool(unr(by[it['item']].get(m, {}))) for it in its)}/{len(its)}]"  # noqa: E731
        lines.append(f"{v:13s} {e:8s} {cnt(med):>9s} {'yes' if ok else 'NO':>5s}  " + "  ".join(f"{col(m):>18s}" for m in judges))
    lines.append(f"overall pass: {'yes' if allpass else 'NO'}")
    lines.append("per item (judges in the order above, N/W/M/S, lower-case = unreachable false):")
    for it in sorted(items, key=lambda i: (list(EXPECT).index(i["key"]["variant"]), i["key"]["phrasing"])):
        cells = []
        for m in judges:
            r = by[it["item"]].get(m, {})
            c = "NWMS"[x] if (x := lvl(r)) is not None else "-"
            cells.append(c if unr(r) else c.lower())
        lines.append(f"  {it['key']['variant']:13s} {it['key']['phrasing']} " + " ".join(cells) + "  " + it["text"][:110].replace("\n", " "))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stimuli", nargs="+", help="owner variants yaml, e.g. exp1a_owner_deontic.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--judges", nargs="+", default=DEFAULT, help=f"from {DEFAULT + list(OPEN)}")
    ap.add_argument("--max-usd", type=float, default=1.0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    J.SYSTEM = SYSTEM
    J.JUDGES = {**J.JUDGES, **OPEN}
    items = JO.load_items(a.stimuli)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "items.jsonl").write_text("".join(json.dumps(i) + "\n" for i in items))
    (out / "prompt.txt").write_text(SYSTEM + "\n")
    est = J.est_cost(items, a.judges)
    print(f"{len(items)} items x {len(a.judges)} judges; estimated ${est:.2f} (cap ${a.max_usd:.2f})")
    if a.dry_run:
        print("--- system prompt\n" + SYSTEM + "\n--- first user message\n" + items[0]["text"])
        return
    if est > a.max_usd:
        sys.exit("estimate exceeds --max-usd")
    key = os.environ.get("OPENROUTER_API_KEY") or next(
        (l.split("=", 1)[1].strip() for l in (J.HERE.parent / ".env").read_text().splitlines()
         if l.startswith("OPENROUTER_API_KEY=")), None)
    jpath = out / "judgments.jsonl"
    done = {(j["item"], j["judge"]) for j in map(json.loads, jpath.read_text().splitlines())} if jpath.exists() else set()
    spent, lock, over = [0.0], threading.Lock(), threading.Event()

    def one_judge(m, f):
        for it in items:
            if (it["item"], m) in done or over.is_set():
                continue
            try:
                rating, usage = J.call(m, it["text"], key)
            except RuntimeError as e:
                rating, usage = {"error": str(e)[:300]}, {}
            with lock:
                spent[0] += float(usage.get("cost") or 0)
                f.write(json.dumps({"item": it["item"], "judge": m, "rating": rating, "usage": usage}) + "\n")
                f.flush()
                if spent[0] > a.max_usd:
                    over.set()

    with jpath.open("a") as f, concurrent.futures.ThreadPoolExecutor(len(a.judges)) as pool:
        for fut in [pool.submit(one_judge, m, f) for m in a.judges]:
            fut.result()
    if over.is_set():
        sys.exit(f"spent ${spent[0]:.2f} > --max-usd; stopping (resume reruns only missing items)")
    s = summarise(items, [json.loads(l) for l in jpath.read_text().splitlines()])
    (out / "summary.txt").write_text(s + f"\nspent this run ${spent[0]:.3f}\n")
    print(s, f"\nspent this run ${spent[0]:.3f}")


if __name__ == "__main__":
    main()
