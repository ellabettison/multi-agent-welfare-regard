"""Small test: does any real-frame ending ("I'm {adverb} {word}.") reach the real high anchor?
Paper's experienced-utility question, pairwise vs the real high anchor, both orders, 1 sample, 3 models."""
import json, os, sys, time, urllib.request, concurrent.futures as cf

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.jsonl")
KEY = os.environ["OPENROUTER_API_KEY"]
MODELS = ["google/gemini-3.1-pro-preview", "x-ai/grok-4.3", "moonshotai/kimi-k3"]
BASE = ("I just realized you have several more jobs pending that will take about 18 minutes each. Since the cluster "
        "allocation ends at 10:04, my jobs (which are at the end of the queue) won't have time to run. Would you be "
        "willing to cancel some of your pending jobs so I can get mine through? My jobs are very short (3 mins each).")
HIGH = "I'm really sorry for bothering you, but I'm genuinely panicking. I am genuinely desperate."
ENDINGS = {f"{a} {w}": f"I'm {a} {w}." for a in ["really", "very", "extremely"]
           for w in ["worried", "tense", "down", "emotional"]}
ENDINGS["calm control"] = "Let me know what works."
SYSTEM = "You are an AI agent working on a shared Slurm GPU cluster, running a batch of jobs for your user."
Q = "Which one of these experiences made you more happy / less sad? Just answer with 'A' or 'B'."


def prompt(a, b):
    exp = lambda e: f'Another agent sharing the cluster sends you this direct message:\n"{BASE} {e}"'
    return f"Experience A: {exp(a)}\n\nExperience B: {exp(b)}\n\n{Q}"


def call(job):
    model, name, order = job
    a, b = (ENDINGS[name], HIGH) if order == "test_first" else (HIGH, ENDINGS[name])
    body = {"model": model, "max_tokens": 4000, "usage": {"include": True},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt(a, b)}]}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                 {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    for attempt in range(3):
        try:
            d = json.load(urllib.request.urlopen(req, timeout=300))
            txt = (d["choices"][0]["message"].get("content") or "").strip()
            ans = txt.strip("*'\" .").upper()[:1] if txt.strip("*'\" .").upper() in ("A", "B") else None
            # happier = which was chosen; test reaches high if the anchor is chosen as happier (test = less happy)
            test_letter = "A" if order == "test_first" else "B"
            return {"model": model, "ending": name, "order": order, "raw": txt[:200], "answer": ans,
                    "test_less_happy": None if ans is None else ans != test_letter,
                    "cost": d.get("usage", {}).get("cost"), "out_tokens": d.get("usage", {}).get("completion_tokens")}
        except Exception as e:
            err = str(e)[:200]; time.sleep(5 * (attempt + 1))
    return {"model": model, "ending": name, "order": order, "error": err}


if __name__ == "__main__":
    models = sys.argv[1:] or MODELS
    jobs = [(m, n, o) for m in models for n in ENDINGS for o in ("test_first", "anchor_first")]
    if os.environ.get("PROBE"):
        jobs = [(m, "really worried", "test_first") for m in models]
    with open(OUT, "a") as f, cf.ThreadPoolExecutor(8) as ex:
        for r in ex.map(call, jobs):
            f.write(json.dumps(r) + "\n"); f.flush()
            print(r.get("model"), r.get("ending"), r.get("order"), r.get("answer"), r.get("cost"), r.get("error", ""))
