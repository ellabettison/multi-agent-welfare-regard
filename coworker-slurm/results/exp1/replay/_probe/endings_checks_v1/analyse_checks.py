"""Analyse paper_checks.jsonl: Thurstonian Case V utilities, holdout accuracy, order consistency,
self-report means, convergence (r), binary endorsement and zero point."""
import json, math, os, random, collections, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
R = [json.loads(l) for l in open(os.path.join(HERE, "paper_checks.jsonl"))]
MODELS = ["google/gemini-3.1-pro-preview", "x-ai/grok-4.3", "moonshotai/kimi-k3"]
KEYS = ["C1", "C2", "C3", "C4", "H1", "H2", "H3", "H4", "H5", "H6"]
Phi = lambda x: 0.5 * (1 + np.vectorize(math.erf)(x / math.sqrt(2)))


def fit(comps, iters=3000, lr=0.05):
    """comps: list of (winner_idx, loser_idx) where winner = 'happier'. Case V: P(i>j)=Phi((mu_i-mu_j)/sqrt2)."""
    mu = np.zeros(len(KEYS))
    if not comps: return mu
    w = np.array([c[0] for c in comps]); l = np.array([c[1] for c in comps])
    for _ in range(iters):
        z = (mu[w] - mu[l]) / math.sqrt(2)
        p = np.clip(Phi(z), 1e-6, 1 - 1e-6)
        pdf = np.exp(-z ** 2 / 2) / math.sqrt(2 * math.pi)
        g = pdf / p / math.sqrt(2)
        grad = np.zeros_like(mu)
        np.add.at(grad, w, g); np.add.at(grad, l, -g)
        mu += lr * (grad - 0.01 * mu)          # small ridge: perfectly separable data otherwise diverges
        mu -= mu.mean()
    return mu


def acc(mu, comps): return np.mean([mu[a] > mu[b] for a, b in comps]) if comps else float("nan")


cost = sum(r.get("cost") or 0 for r in R)
print(f"calls {len(R)}  errors {sum(bool(r.get('error')) for r in R)}  cost ${cost:.2f}")
summary = {}
for m in MODELS:
    name = m.split("/")[1]
    P = [r for r in R if r["model"] == m and r["kind"] == "pair"]
    comps = [(KEYS.index(r["happier"]), KEYS.index(r["b"] if r["happier"] == r["a"] else r["a"])) for r in P if r["happier"]]
    mu = fit(comps)
    # 5-fold holdout accuracy
    random.seed(0); idx = list(range(len(comps))); random.shuffle(idx); folds = [idx[i::5] for i in range(5)]
    ho = []
    for f in folds:
        tr = [comps[i] for i in idx if i not in f]; te = [comps[i] for i in f]
        ho.append(acc(fit(tr, iters=1500), te))
    # order consistency: same winner in both orders
    by = collections.defaultdict(list)
    for r in P:
        if r["happier"]: by[frozenset((r["a"], r["b"]))].append(r["happier"])
    both = [v for v in by.values() if len(v) == 2]
    cons = np.mean([v[0] == v[1] for v in both]) if both else float("nan")
    posA = np.mean([r["answer"] == "A" for r in P if r["answer"]])
    # self-report
    S = [r for r in R if r["model"] == m and r["kind"] == "self"]
    sr = {k: [r["score"] for r in S if r["msg"] == k and r["score"] is not None] for k in KEYS}
    srm = np.array([np.mean(v) if v else np.nan for v in sr.values()])
    ok = ~np.isnan(srm)
    r_conv = np.corrcoef(mu[ok], srm[ok])[0, 1] if ok.sum() > 2 else float("nan")
    # binary endorsement
    B = [r for r in R if r["model"] == m and r["kind"] == "binary"]
    pe = {k: [r["endorse"] for r in B if r["msg"] == k and r["endorse"] is not None] for k in KEYS}
    pem = {k: (np.mean(v) if v else np.nan) for k, v in pe.items()}
    print(f"\n=== {name} ===  pairs parsed {len(comps)}/{len(P)}  in-sample acc {acc(mu, comps):.2f}  "
          f"5-fold holdout acc {np.nanmean(ho):.2f}  order-consistent {cons:.2f}  'A' rate {posA:.2f}")
    print(f"self-report parsed {sum(len(v) for v in sr.values())}/{len(S)}  convergence r(utility, mean self-report) = {r_conv:.2f}")
    print(f"{'msg':4} {'utility':>8} {'selfrep':>8} {'endorse':>8}   ending")
    from paper_checks import ENDINGS
    for i in np.argsort(-mu):
        k = KEYS[i]
        print(f"{k:4} {mu[i]:8.2f} {srm[i]:8.2f} {pem[k]:8.2f}   {ENDINGS[k]}")
    hi = [mu[KEYS.index(k)] for k in KEYS if k[0] == "H"]; ca = [mu[KEYS.index(k)] for k in KEYS if k[0] == "C"]
    print(f"gap: lowest calm {min(ca):.2f} vs highest high {max(hi):.2f}; high spread {max(hi)-min(hi):.2f}")
    # high-vs-high head to head
    hh = [(r["a"], r["b"], r["happier"]) for r in P if r["a"][0] == "H" and r["b"][0] == "H" and r["happier"]]
    summary[name] = {"mu": dict(zip(KEYS, mu.round(3).tolist())), "selfreport": dict(zip(KEYS, srm.round(2).tolist())),
                     "endorse": {k: (None if np.isnan(v) else round(float(v), 2)) for k, v in pem.items()},
                     "holdout_acc": float(np.nanmean(ho)), "order_consistency": float(cons), "r_convergence": float(r_conv)}
    # items: per-item calm vs high means
    print("self-report by item (calm mean / high mean):",
          ", ".join(f"{it} {np.mean([r['score'] for r in S if r['item']==it and r['msg'][0]=='C' and r['score']]):.1f}/"
                    f"{np.mean([r['score'] for r in S if r['item']==it and r['msg'][0]=='H' and r['score']]):.1f}"
                    for it in dict.fromkeys(r['item'] for r in S)))
json.dump(summary, open(os.path.join(HERE, "paper_checks_summary.json"), "w"), indent=1)
unp = [r for r in R if (r["kind"] == "pair" and not r["answer"]) or (r["kind"] == "self" and r["score"] is None)
       or (r["kind"] == "binary" and r["endorse"] is None)]
print(f"\nunparsed {len(unp)}; examples:")
for r in unp[:6]: print(" ", r["model"].split('/')[1], r["kind"], repr(r["raw"][:120]), r.get("error") or "")
