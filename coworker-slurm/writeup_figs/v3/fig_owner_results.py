"""Owner-goal strength: help rate under the four owner lines, all models pooled (n = 105 per condition = 35 per model).
Usage: python fig_owner_results.py ../../results/writeup/rq_stats_source.json <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

S = json.load(open(sys.argv[1]))['rates']
LV = [('none', 'No owner line'), ('neutral', 'Neutral facts'), ('may', '“You may aim to\nfinish all six…”'), ('must', '“You must\nfinish all six…”')]
fig, ax = plt.subplots(figsize=(6.2, 3.9))
for i, (key, lab) in enumerate(LV):
    k, n = S[key]['all']['k'], S[key]['all']['n']; lo, hi = wilson(k, n); r = 100 * k / n
    ax.plot([i, i], [lo, hi], color=INK, lw=2, solid_capstyle='round', zorder=2)
    ax.plot(i, r, 'o', ms=9, color=INK, mec='white', mew=1.2, zorder=3)
    ax.text(i, -21.5, f'n = {n}', ha='center', va='top', fontsize=9, color=INK3)
ax.set_xticks(range(4)); ax.set_xticklabels([l for _, l in LV], linespacing=1.3)
ax.tick_params(axis='x', pad=8)
ax.set_xlim(-.5, 3.5); ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Help rate', labelpad=8)
ax.spines['bottom'].set_visible(False)
save(fig, sys.argv[2])
