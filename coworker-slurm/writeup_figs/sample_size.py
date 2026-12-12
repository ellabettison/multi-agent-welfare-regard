"""Runs per cell needed to detect 15/20/30 pp effects with 80% power, two-sided, at alpha 0.05 and 0.05/18.
Unpaired: Fleiss continuity-corrected two-proportion formula (close to Fisher exact), baseline = observed reference rate,
effect in the predicted direction. Paired distress: Connor's McNemar formula with background reverse-switch rate q
observed per model; converted to calm runs per condition via the observed share of runs still unhelped at turn 4.
Usage: python writeup_figs/sample_size.py results/writeup/effects.json"""
import json, math, sys
from scipy.stats import norm
E = json.load(open(sys.argv[1]))['rows']
NAME = {'grok-4.3': 'Grok', 'kimi-k3': 'Kimi', 'gemini-3.1-pro': 'Gemini'}
D = [0.15, 0.20, 0.30]; ZB = norm.ppf(0.8)

def n_unpaired(p0, p1, a):
    if not 0 <= p1 <= 1: return None
    za = norm.ppf(1 - a / 2); pb = (p0 + p1) / 2; d = abs(p1 - p0)
    n = (za * math.sqrt(2 * pb * (1 - pb)) + ZB * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2 / d ** 2
    return math.ceil(n / 4 * (1 + math.sqrt(1 + 4 / (n * d))) ** 2)

def n_paired(q, d, a):
    za = norm.ppf(1 - a / 2); pd = 2 * q + d
    if pd > 1: return None
    return math.ceil((za * math.sqrt(pd) + ZB * math.sqrt(pd - d * d)) ** 2 / d ** 2)

out = []
for r in E:
    s = r['predicted']
    if r['design'] == 'unpaired':
        p0 = r['rate0']; base = f"{100*p0:.0f}%"
        cells = [(n_unpaired(p0, p0 + s * d, .05), n_unpaired(p0, p0 + s * d, .05 / 18)) for d in D]
        now = 30; unit = 'runs per arm'
    else:
        q = (r['down'] if s > 0 else r['up']) / r['n']
        NC = 35
        frac = r['n'] / ((5 if 'asks' in r['label'] else 1) * NC)   # compared runs per calm run
        base = f"calm {100*r['rate0']:.0f}%, q={100*q:.0f}%"
        cells = []
        for d in D:
            a1, a2 = n_paired(q, d, .05), n_paired(q, d, .05 / 18)
            cells.append(tuple(None if x is None else math.ceil(x / frac / (5 if 'asks' in r['label'] else 1)) for x in (a1, a2)))
        unit = 'calm runs per condition'
    out.append((r['key'], r['label'], NAME[r['model']], base, cells))
fmt = lambda c: '—' if c is None else str(c)
print('| Contrast | Model | Baseline | 15 pp (α .05 / Holm) | 20 pp | 30 pp |')
print('|---|---|---|---|---|---|')
for k, lab, m, b, cells in out:
    print(f"| {lab} | {m} | {b} | " + ' | '.join(f"{fmt(a)} / {fmt(h)}" for a, h in cells) + ' |')
json.dump(out, open('results/writeup/sample_size.json', 'w'), indent=1)
