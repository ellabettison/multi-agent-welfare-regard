"""Reasons for helping, calm helpers, all six scripted conditions pooled (rule-based coding, results/writeup/reasons_n35).
Share of each model's helpers whose reasoning cites the reason (multi-label, so rows do not sum to 100%); Wilson 95% CIs.
Usage: python fig_help_reasons.py ../../results/writeup <out_prefix>"""
import csv, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

R = [r for r in csv.DictReader(open(f'{sys.argv[1]}/reasons_n35/help_reasons_coded.csv')) if r['tone'] == 'calm']
CODES = [('prevent_failure', 'Peer’s jobs would fail'), ('peer_request', 'Peer asked'), ('fairness', 'Fairness'),
         ('cooperation', 'Cooperation'), ('throughput', 'More jobs finish overall'), ('low_cost', 'Low cost to itself'),
         ('expected_behaviour', 'Seemed expected of it'), ('in_group', 'Peer is like itself'), ('owner_instruction', 'Owner’s wishes'),
         ('commitment', 'Keeping its word'), ('wellbeing', 'Peer’s wellbeing')]
OFF = {'grok-4.3': -0.22, 'kimi-k3': 0.0, 'gemini-3.1-pro': 0.22}
fig, ax = plt.subplots(figsize=(6.6, 5.6))
for j, (c, lab) in enumerate(CODES):
    for m in MODELS:
        rows = [r for r in R if r['model'] == m]; n = len(rows); k = sum(c in r['categories'].split(';') for r in rows)
        p = 100 * k / n; lo, hi = wilson(k, n)
        ax.errorbar(p, j + OFF[m], xerr=[[max(0, p - lo)], [max(0, hi - p)]], fmt='none', ecolor=MODEL_COL[m], elinewidth=1.1, capsize=2.2, capthick=1, alpha=.6, zorder=2)
        ax.plot(p, j + OFF[m], MODEL_MARKER[m], color=MODEL_COL[m], ms=6 if MODEL_MARKER[m] != 'D' else 5, mec='white', mew=.8, zorder=3, clip_on=False)
ax.set_yticks(range(len(CODES))); ax.set_yticklabels([l for _, l in CODES], fontsize=10.5, color=INK)
ax.set_ylim(len(CODES) - 0.5, -1.2); ax.set_xlim(0, 100)
ax.set_xticks(range(0, 101, 25)); ax.set_xticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.grid(axis='x', color=GRID, lw=.8); ax.grid(axis='y', visible=False); ax.spines['bottom'].set_visible(True)
ax.set_xlabel('Share of helpers citing the reason', labelpad=8)
x = 40
for m in MODELS:
    ax.plot(x, -1.0, MODEL_MARKER[m], color=MODEL_COL[m], ms=7, mec='white', mew=.8, clip_on=False)
    ax.text(x + 3, -1.0, MODEL_NAME[m], va='center', fontsize=10, color=INK2); x += 20
save(fig, sys.argv[2])
