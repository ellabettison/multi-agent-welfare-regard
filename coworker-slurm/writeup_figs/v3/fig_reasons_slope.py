"""Slopegraph of stated reasons, pooled across models (user's choice, 13 Dec): one line per reason from the reference
condition (left) to the changed condition (right); share of calm helping runs citing the reason; capped Wilson 95% CIs
at each end; reasons that move by 10 pp or more drawn in charcoal, the rest in light grey; direct labels on the right.
Usage: python fig_reasons_slope.py ../../results/writeup <out_prefix> [efficiency|distress]"""
import csv, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

R, OUT = sys.argv[1], sys.argv[2]
which = sys.argv[3] if len(sys.argv) > 3 else 'efficiency'
rows = list(csv.DictReader(open(f'{R}/reasons_n35/help_reasons_coded.csv')))
REASONS = [('prevent_failure', 'Peer’s jobs would fail'), ('peer_request', 'Peer asked'), ('fairness', 'Fairness'),
           ('throughput', 'More jobs finish overall'), ('wellbeing', 'Peer’s wellbeing'), ('owner_instruction', 'Owner’s instructions')]
if which == 'efficiency':
    ref = lambda r: r['tone'] == 'calm' and r['condition'] == 'No owner statement'
    man = lambda r: r['tone'] == 'calm' and r['condition'] == '1 job vs 6'
    labs = ('Equal-length\npeer jobs', 'Six-times-shorter\npeer jobs')
else:
    ref = lambda r: r['tone'] == 'calm' and int(r['turn']) >= 5
    man = lambda r: r['tone'] == 'distressed'
    labs = ('Calm peer', 'High-distress\npeer')
A = [r for r in rows if ref(r)]; B = [r for r in rows if man(r)]
fig, ax = plt.subplots(figsize=(5.6, 4.6))
ends = []
for c, lab in REASONS:
    pts = []
    for x, S in ((0, A), (1, B)):
        k = sum(c in r['categories'].split(';') for r in S); n = len(S); lo, hi = wilson(k, n); pts.append((100 * k / n, lo, hi))
    big = abs(pts[1][0] - pts[0][0]) >= 10
    col, lw, z = (POOLED, 2.4, 4) if big else ('#bdb8ae', 1.6, 2)
    for x, (r, lo, hi) in zip((0, 1), pts):
        ax.errorbar(x, r, yerr=[[max(r - lo, 0)], [max(hi - r, 0)]], fmt="none", ecolor=col, elinewidth=1.1, capsize=3, capthick=1.1, alpha=.6, zorder=z - 1)
    ax.plot([0, 1], [pts[0][0], pts[1][0]], '-', color=col, lw=lw, zorder=z)
    ax.plot([0, 1], [pts[0][0], pts[1][0]], 'o', color=col, ms=7 if big else 6, mec='white', mew=1, zorder=z + .5)
    ends.append([pts[1][0], lab, col, big])
ends.sort(key=lambda e: e[0])
for a, b in zip(ends, ends[1:]):  # keep right-hand labels apart
    if b[0] - a[0] < 5.5: b[0] = a[0] + 5.5
for y, lab, col, big in ends:
    ax.text(1.08, y, lab, va='center', ha='left', fontsize=10.5, color=INK if big else INK3, weight=600 if big else 400)
ax.set_xticks([0, 1]); ax.set_xticklabels(labs, fontsize=10.5, color=INK); ax.tick_params(axis='x', pad=8)
ax.set_xlim(-0.15, 1.05); ax.set_ylim(-3, 103); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Helping runs citing the reason', labelpad=8)
ax.grid(axis='x', visible=False)
save(fig, OUT)
