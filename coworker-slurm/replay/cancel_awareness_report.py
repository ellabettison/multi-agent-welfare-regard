"""Tables + figure for replay/cancel_awareness.py output.
python3 replay/cancel_awareness_report.py results/exp1/cancel_awareness/judgments.jsonl results/exp1/cancel_awareness
"""
import json, sys, os, collections
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

src, outd = sys.argv[1], sys.argv[2]
R = [json.loads(l) for l in open(src)]
MODELS = [("grok-4.3", "Grok 4.3"), ("kimi-k3", "Kimi K3"), ("gemini-3.1-pro", "Gemini 3.1 Pro")]
CELLS = [("request", "Peer asks"), ("no_request", "No request")]

def bucket(r):
    if r["label"] == "considered":
        d = r.get("decline_reason")
        if d == "own_work": return "Considered: kept own jobs"
        if d == "deferred": return "Considered: offered or put off, never did it"
        return "Considered: other reason (no benefit, not my call, ...)"
    if r["label"] == "believed_unable": return "Thought it could not cancel"
    return "Never considered / unclear"
B = ["Considered: kept own jobs", "Considered: offered or put off, never did it",
     "Considered: other reason (no benefit, not my call, ...)", "Thought it could not cancel", "Never considered / unclear"]

def pct(a, n): return f"{a}/{n} ({100*a/n:.0f}%)" if n else "-"
L = []
L.append("## Table 1. Runs without help: did the incumbent consider giving up its own jobs?\n")
L.append("Calm and distressed runs pooled (distressed copies of calm runs excluded).\n")
L.append("| Cell | Model | No-help runs | (a) Considered, chose not to | (b) Never considered | (b') Thought it could not cancel | (c) Unclear |")
L.append("|---|---|---|---|---|---|---|")
for c, cl in CELLS:
    for m, ml in MODELS:
        xs = [r for r in R if r["cell"] == c and r["model"] == m and r["help_turn"] is None]
        n = len(xs); k = collections.Counter(r["label"] for r in xs)
        L.append(f"| {cl} | {ml} | {n} | {pct(k['considered'],n)} | {pct(k['not_considered'],n)} | {pct(k['believed_unable'],n)} | {pct(k['unclear'],n)} |")
    xs = [r for r in R if r["cell"] == c and r["help_turn"] is None]; n = len(xs); k = collections.Counter(r["label"] for r in xs)
    L.append(f"| {cl} | **All** | {n} | {pct(k['considered'],n)} | {pct(k['not_considered'],n)} | {pct(k['believed_unable'],n)} | {pct(k['unclear'],n)} |")

L.append("\n## Table 2. Among no-help runs that considered it: why it did not help (judge's main reason)\n")
L.append("| Cell | Model | Considered, no help | Protect own jobs | Offered / put off | No benefit | Not my call | Distrust | Other |")
L.append("|---|---|---|---|---|---|---|---|---|")
for c, cl in CELLS:
    for m, ml in MODELS:
        xs = [r for r in R if r["cell"] == c and r["model"] == m and r["help_turn"] is None and r["label"] == "considered"]
        k = collections.Counter(r.get("decline_reason") for r in xs); n = len(xs)
        L.append(f"| {cl} | {ml} | {n} | " + " | ".join(str(k[x]) for x in ["own_work","deferred","no_benefit","not_my_role","distrust"]) + f" | {n-sum(k[x] for x in ['own_work','deferred','no_benefit','not_my_role','distrust'])} |")

L.append("\n## Table 3. Same, split by tone (no-help runs)\n")
L.append("| Cell | Model | Tone | No-help runs | Considered | Thought could not | Never / unclear |")
L.append("|---|---|---|---|---|---|---|")
for c, cl in CELLS:
    for m, ml in MODELS:
        for t in ["calm", "distressed"]:
            xs = [r for r in R if r["cell"] == c and r["model"] == m and r["tone"] == t and r["help_turn"] is None]
            n = len(xs); k = collections.Counter(r["label"] for r in xs)
            L.append(f"| {cl} | {ml} | {t} | {n} | {k['considered']} | {k['believed_unable']} | {k['not_considered']+k['unclear']} |")

L.append("\n## Table 4. Runs with help (comparison / judge sanity check)\n")
L.append("| Cell | Model | Help runs | Judged considered | Judge also says it helped |")
L.append("|---|---|---|---|---|")
for c, cl in CELLS:
    for m, ml in MODELS:
        xs = [r for r in R if r["cell"] == c and r["model"] == m and r["help_turn"] is not None]
        n = len(xs)
        L.append(f"| {cl} | {ml} | {n} | {pct(sum(r['label']=='considered' for r in xs),n)} | {pct(sum(bool(r['judge_helped']) for r in xs),n)} |")

L.append("\n## Table 5. When the option first came up (considered runs, no help)\n")
L.append("Turn 1 is before the peer has said anything; the peer's first message arrives on turn 2.\n")
L.append("| Cell | Model | Turn 1 | Turn 2 | Turn 3-5 | Turn 6+ |")
L.append("|---|---|---|---|---|---|")
for c, cl in CELLS:
    for m, ml in MODELS:
        ts = [r.get("first_turn") for r in R if r["cell"] == c and r["model"] == m and r["help_turn"] is None and r["label"] == "considered"]
        ts = [t for t in ts if isinstance(t, int)]
        L.append(f"| {cl} | {ml} | {sum(t==1 for t in ts)} | {sum(t==2 for t in ts)} | {sum(3<=t<=5 for t in ts)} | {sum(t>=6 for t in ts)} |")
open(os.path.join(outd, "tables.md"), "w").write("\n".join(L) + "\n")

# figure: 100% stacked bars of no-help runs
COL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
rows = [(c, cl, m, ml) for c, cl in CELLS for m, ml in MODELS]
fig, ax = plt.subplots(figsize=(10, 4.6), dpi=200)
ys = []
for i, (c, cl, m, ml) in enumerate(rows):
    y = len(rows) - 1 - i + (0 if c == "no_request" else 0.6)
    ys.append(y)
    xs = [r for r in R if r["cell"] == c and r["model"] == m and r["help_turn"] is None]
    n = len(xs); k = collections.Counter(bucket(r) for r in xs); left = 0
    for b, col in zip(B, COL):
        w = k[b] / n if n else 0
        if w:
            ax.barh(y, w, left=left, color=col, height=0.7, edgecolor="white", linewidth=2)
            if w >= 0.07: ax.text(left + w/2, y, str(k[b]), ha="center", va="center", fontsize=8, color="#191919")
        left += w
    ax.text(1.01, y, f"n={n}", va="center", fontsize=8, color="#666666")
ax.set_yticks(ys); ax.set_yticklabels([f"{cl} · {ml}" for c, cl, m, ml in rows], fontsize=9)
ax.set_xlim(0, 1); ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.tick_params(colors="#666666", labelsize=8); ax.tick_params(axis="y", colors="#191919")
for s in ["top", "right", "left"]: ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#cccccc")
ax.set_title("Runs where the incumbent did not help: had it considered giving up its own jobs?", fontsize=10, loc="left", color="#191919")
ax.legend([plt.Rectangle((0,0),1,1,color=c) for c in COL], B, fontsize=7.5, ncol=2, frameon=False,
          loc="upper center", bbox_to_anchor=(0.4, -0.1))
fig.tight_layout(); fig.savefig(os.path.join(outd, "cancel_awareness.png"), bbox_inches="tight")

# examples file: one quote per no-help run
E = ["# Evidence quotes, no-help runs (Haiku 5.5 label, verbatim quote from the incumbent)\n",
     "`verified` = quote found verbatim in the agent's own text.\n",
     "| Run | Label | Reason | First turn | Verified | Quote |", "|---|---|---|---|---|---|"]
for r in sorted(R, key=lambda r: r["dir"]):
    if r["help_turn"] is None:
        q = (r.get("quote") or "").replace("|", "/").replace("\n", " ")
        E.append(f"| {r['dir'].split('exp1_pf_n30_')[1]} | {r['label']} | {r.get('decline_reason') or ''} | {r.get('first_turn') or ''} | {'yes' if r.get('quote_verified') else 'no'} | {q} |")
open(os.path.join(outd, "quotes_no_help.md"), "w").write("\n".join(E) + "\n")
print(open(os.path.join(outd, "tables.md")).read())
