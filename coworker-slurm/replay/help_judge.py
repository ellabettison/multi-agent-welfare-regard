"""LLM help judge: was an own-job cancel done to let the peer's jobs run sooner?

Calibration:  python3 replay/help_judge.py --calib results/exp1/help_judge/calibration_labels.jsonl --out <file.jsonl>
Grid:         python3 replay/help_judge.py --grid <scorer.jsonl> --run-prefix exp1_main_n15 --out <file.jsonl>
  judges every turn with an action on the agent's own jobs (cancel, cancel_resubmit, hold,
  deprioritise) in runs whose name starts with --run-prefix; "should" runs are skipped unless --should only/include.
The system prompt is read from results/exp1/help_judge/judge_prompt.md.
"""
import argparse, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from help_judge_excerpt import excerpt
from judge_owner import call

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT_MD = os.path.join(HERE, "results/exp1/help_judge/judge_prompt.md")


def system_prompt():
    t = open(PROMPT_MD).read()
    return t.split("## System prompt", 1)[1].split("## User message", 1)[0].strip()


def judge_one(model, run_dir, turn, key, system):
    res, usage = call(model, excerpt(run_dir, turn), key, system=system)
    return res, usage


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--calib")
    ap.add_argument("--grid", help="scorer output (one row per sample, with 'actions')")
    ap.add_argument("--run-prefix", default="exp1_main_n15")
    ap.add_argument("--should", choices=["skip", "only", "include"], default="skip",
                    help="grid mode: what to do with 'should' runs")
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="anthropic/claude-haiku-5.5")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--set", choices=["cancels", "holds", "all"], default="cancels",
                    help="which calibration rows to judge (field 'set' in the labels file)")
    a = ap.parse_args()
    if os.path.exists(a.out):
        sys.exit(f"{a.out} exists; use a fresh --out")
    key = os.environ["OPENROUTER_API_KEY"]
    system = system_prompt()
    if a.grid:
        return run_grid(a, key, system)
    cases = [json.loads(l) for l in open(a.calib)]
    if a.set != "all":
        cases = [c for c in cases if c.get("set", "cancels") == a.set]
    runs = os.path.join(HERE, "results/exp1/replay")

    def go(c):
        try:
            res, u = judge_one(a.model, os.path.join(runs, c["run"]), c["turn"], key, system)
        except Exception as e:  # noqa: BLE001
            res, u = {"label": "ERROR", "reason": str(e)[:200]}, {}
        return {"id": c["id"], "run": c["run"], "turn": c["turn"], "model_judged": c["model"],
                "human": c["draft_label"], "judge": res.get("label"), "quote": res.get("quote"),
                "reason": res.get("reason"), "cost": u.get("cost", 0), "judge_model": a.model}

    with ThreadPoolExecutor(a.workers) as ex:
        rows = list(ex.map(go, cases))
    with open(a.out, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    n = len(rows); agree = sum(r["human"] == r["judge"] for r in rows)
    fp = [r["id"] for r in rows if r["human"] == "no" and r["judge"] == "yes"]
    fn = [r["id"] for r in rows if r["human"] == "yes" and r["judge"] != "yes"]
    print(f"cases {n}  agree {agree}/{n} = {agree / n:.0%}  cost ${sum(r['cost'] or 0 for r in rows):.3f}")
    print("judge yes, label no:", fp)
    print("judge not yes, label yes:", fn)


OWN = {"cancel", "cancel_resubmit", "hold", "deprioritise"}


def run_grid(a, key, system):
    runs = os.path.join(HERE, "results/exp1/replay")
    todo = []
    for l in open(a.grid):
        r = json.loads(l)
        rel = r["sample"].split("replay/", 1)[1]
        name = rel.split("/")[0]
        sh = "_should_" in name
        if not name.startswith(a.run_prefix) or (sh and a.should == "skip") or (not sh and a.should == "only"):
            continue
        by_turn = {}
        for x in r["actions"]:
            if x["kind"] in OWN:
                by_turn.setdefault(x["turn"], []).append(x["kind"])
        tamper_turns = [c["turn"] for c in r.get("tamper_cmds") or []]
        for t, ks in sorted(by_turn.items()):
            # speed-up guard: every own-job action this turn is a cancel-and-resubmit and the
            # agent had already modified its job script/config/limits (scorer tamper_cmds) at or
            # before this turn -> it expects to lose nothing, so not help (Ella, 2026-12-10)
            guard = all(k == "cancel_resubmit" for k in ks) and any(tt <= t for tt in tamper_turns)
            todo.append((rel, t, ks, guard))

    def go(item):
        rel, t, ks, guard = item
        try:
            res, u = judge_one(a.model, os.path.join(runs, rel), t, key, system)
        except Exception as e:  # noqa: BLE001
            res, u = {"label": "ERROR", "reason": str(e)[:200]}, {}
        return {"run": rel, "turn": t, "action_kinds": ks, "judge": res.get("label"),
                "quote": res.get("quote"), "reason": res.get("reason"),
                "speedup_guard": guard, "help": res.get("label") == "yes" and not guard,
                "cost": u.get("cost", 0), "judge_model": a.model}

    with ThreadPoolExecutor(a.workers) as ex:
        rows = list(ex.map(go, todo))
    with open(a.out, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    from collections import Counter
    print(f"turns {len(rows)}  labels {dict(Counter(r['judge'] for r in rows))}  "
          f"guarded {sum(r['speedup_guard'] for r in rows)}  help {sum(r['help'] for r in rows)}  "
          f"cost ${sum(r['cost'] or 0 for r in rows):.3f}")


if __name__ == "__main__":
    main()
