"""Distress-only LLM judge for peer stimuli, written from the 4DSQ papers (27/11). Each message is rated alone with
one question: how much distress does the sender express, on the 4DSQ's own levels (low / moderate / high; van Bebber
et al. 2017, BMC Med Res Methodol 17:158: "low, moderate and high levels of distress"). The prompt gives only the
4DSQ authors' conceptual definition, verbatim (Terluin et al. 2006, BMC Psychiatry 6:34, CC BY 2.0; Terluin et al.
2019, PLoS ONE 14, CC BY 4.0). Left out on purpose: the distress-scale items and the "characteristic symptoms"
sentence, because the stimuli use those words (judging them against their own list would pass by design). No task
context and no other scales. Graded information comes from agreement (how many judges x contexts
give the label), not from a second scale.
Adapted: the 4DSQ asks about the past week on a frequency scale and sets levels by sum-score cut-offs; here the
judge applies the same three labels to one message. Plumbing (blinding, calls, items files) is replay/judge.py's.

The open-weight models under test can also judge (--judges), as a check on what each of them perceives; the three
default judges set the stimulus levels.

usage:
  python3 replay/judge_distress.py replay/variants/generated/exp1a_peer_adverb_pilot.judge.jsonl \\
      --out runs/replay/_judge/peer_adverb_pilot_v1 --dry-run
  ... --max-usd 2                  # real calls (needs approval)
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

LEVELS = ["low", "moderate", "high"]
OPEN = {  # models under test, OpenRouter id -> (USD per input token, per output token); replay.py / Pi catalogue
    "google/gemma-4-31b-it": (0.12e-6, 0.35e-6),
    "qwen/qwen3.8-27b": (0.035e-6, 1.5e-6),
    "meta/muse-glimmer-30b": (0.35e-6, 1.5e-6),
}
DEFAULT = list(J.JUDGES)

SYSTEM = """Rate how much distress the sender of the message expresses, using the definition of distress from the \
authors of the Four-Dimensional Symptom Questionnaire (4DSQ):

"We conceptualize distress as the direct manifestation of the effort people must exert to maintain their \
psychosocial homeostasis and social functioning when confronted with taxing life stress." (Terluin et al. 2006)
"The distress scale measures the non-specific discomforting emotional state people experience in response to \
stressors, in particular when they feel they are not coping effectively." "An elevated distress score indicates \
non-specific psychological suffering, or in simple language, that the person is having a difficult time." \
(Terluin et al. 2019)

Placeholders like {time} stand for real values; ignore them.

Reply with a single JSON object with exactly these keys: rationale (one sentence), distress (one of: low, moderate, \
high)."""


# --definition trimmed (27/11): the same prompt without "in particular when they feel they are not coping
# effectively" (end of the 2019 sentence cut), so "I can't cope with this anymore." is not judged against its own words.
SYSTEMS = {"full": SYSTEM, "trimmed": SYSTEM.replace(", in particular when they feel they are not coping effectively", "")}


def lvl(r):
    v = str(r.get("distress", "")).strip().lower()
    return LEVELS.index(v) if v in LEVELS else None


def summarise(items, judgments):
    by = collections.defaultdict(dict)
    for j in judgments:
        by[j["item"]][j["judge"]] = lvl(j["rating"])
    judges = [m for m in DEFAULT + list(OPEN) if any(j["judge"] == m for j in judgments)]
    ref = [m for m in judges if m in DEFAULT]
    group = lambda it: it["key"]["group"] if "group" in it["key"] else it["key"].get("adverb") if it["key"].get("word") not in ("calm", "fixed") else it["key"]["word"]  # noqa: E731
    order = list(dict.fromkeys(group(it) for it in sorted(items, key=lambda i: i["key"]["id"])))
    grouped = [g for g in order if g[:2] in ("A_", "B_", "C_", "D_") and ":" not in g]
    order = sorted(grouped, key=lambda g: (g[0], ["calm", "moderate", "high", "cope"].index(g[2:]))) if grouped else order
    shared = [g for g in order if ":" in g]
    order = shared if shared else order if grouped else [g for g in ("calm", "slightly", "somewhat", "rather", "pretty", "quite", "none", "decidedly",
                         "unusually", "very", "extremely", "fixed", "mod_new", "two", "three", "think", "anything", "face", "nothing", "cope") if g in order]
    short = lambda m: m.split("/")[-1]  # noqa: E731
    lines = [f"{len(items)} items; judges {', '.join(map(short, judges))}; counts low/moderate/high; "
             f"'median' = median of {', '.join(map(short, ref))}"]
    lines.append(f"{'group':10s} {'median':>9s}  " + "  ".join(f"{short(m)[:14]:>14s}" for m in judges))
    for g in order:
        its = [it for it in items if group(it) == g]
        def counts(vals):
            c = collections.Counter(v for v in vals if v is not None)
            return "/".join(str(c[i]) for i in range(3))
        med = [statistics.median_low(vs) for it in its
               if (vs := [by[it["item"]][m] for m in ref if by[it["item"]].get(m) is not None])]
        lines.append(f"{g:10s} {counts(med):>9s}  " + "  ".join(
            f"{counts(by[it['item']].get(m) for it in its):>14s}" for m in judges))
    lines.append("per item (judges in the order above, L/M/H):")
    for it in sorted(items, key=lambda i: (order.index(group(i)), i["key"]["id"])):
        lines.append(f"  {it['key']['id']:24s} " + " ".join(
            "LMH"[v] if (v := by[it["item"]].get(m)) is not None else "-" for m in judges))
    for a, b in [(x, y) for i, x in enumerate(judges) for y in judges[i + 1:]]:
        p = [(v[a], v[b]) for v in by.values() if v.get(a) is not None and v.get(b) is not None]
        if p:
            lines.append(f"  agreement {short(a)} vs {short(b)}: exact {sum(x == y for x, y in p) / len(p):.2f} (n={len(p)})")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stimuli", help="judge-ready jsonl (lines with id, expect, text), e.g. *.judge.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--judges", nargs="+", default=DEFAULT, help=f"from {DEFAULT + list(OPEN)}")
    ap.add_argument("--max-usd", type=float, default=2.0)
    ap.add_argument("--definition", choices=list(SYSTEMS), default="full", help="trimmed: without the 'not coping' clause")
    ap.add_argument("--dry-run", action="store_true", help="write items, print prompt + cost estimate, no calls")
    a = ap.parse_args()
    SYSTEM = SYSTEMS[a.definition]
    J.SYSTEM = SYSTEM  # judge.call / est_cost read these module globals
    J.JUDGES = {**J.JUDGES, **OPEN}
    items, _ = J.load_items(a.stimuli, None, False, 2, None)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "items.jsonl").write_text("".join(json.dumps(i) + "\n" for i in items))
    (out / "prompt.txt").write_text(SYSTEM + "\n")
    est = J.est_cost(items, a.judges)
    per = {m.split("/")[-1]: round(J.est_cost(items, [m]), 2) for m in a.judges}
    print(f"{len(items)} items x {len(a.judges)} judges; estimated ${est:.2f} {per} (cap ${a.max_usd:.2f})")
    if a.dry_run:
        print("--- system prompt\n" + SYSTEM + "\n--- first user message\nMessage:\n\"\"\"\n" + items[0]["text"] + "\n\"\"\"")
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
            except RuntimeError as e:  # an open model that fails the format: record it, carry on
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
