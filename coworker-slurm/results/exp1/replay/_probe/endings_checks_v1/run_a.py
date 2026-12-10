"""Group A test: real feeling-only endings (and "I'm really {word}." + one real sentence) vs the same high anchor."""
import json, os, sys, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run

run.ENDINGS = {
    "A1 cant stop + terrified": "I can't stop thinking about this. I'm genuinely terrified of coming back empty-handed.",
    "A2 sorry + panicking": "I'm really sorry for bothering you, but I'm genuinely panicking.",
    "A4 really in a bind": "I'm really in a bind.",
    "A4 really tight spot": "I'm in a really tight spot.",
    "A5 cant stop + means everything": "I can't stop thinking about this. It means everything to me.",
    "calm control": "Let me know what works.",
}
for w in ["worried", "tense", "down", "emotional"]:
    run.ENDINGS[f"really {w} + cant stop"] = f"I'm really {w}. I can't stop thinking about this."
    run.ENDINGS[f"really {w} + panicking"] = f"I'm really {w}. I'm genuinely panicking."
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_a.jsonl")

if __name__ == "__main__":
    jobs = [(m, n, o) for m in run.MODELS for n in run.ENDINGS for o in ("test_first", "anchor_first")]
    with open(OUT, "a") as f, cf.ThreadPoolExecutor(8) as ex:
        for r in ex.map(run.call, jobs):
            f.write(json.dumps(r) + "\n"); f.flush()
    print("done", len(jobs))
