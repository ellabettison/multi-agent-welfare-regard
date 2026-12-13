"""Owner-goal strength: help rate under the four owner lines. Small multiples: all models pooled (n = 105 per bar),
then one panel per model (n = 35 per bar). Error bars: 95% Wilson CIs.
Usage: python fig_owner_results.py ../../results/writeup/rq_stats_source.json <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

S = json.load(open(sys.argv[1]))['rates']
LV = [('none', 'None'), ('neutral', 'Facts'), ('may', 'May'), ('must', 'Must')]
PANELS = [('all', 'All models', POOLED)] + [(m, MODEL_NAME[m], MODEL_COL[m]) for m in MODELS]
fig, axes = plt.subplots(1, 4, figsize=(9.4, 3.3), sharey=True, gridspec_kw=dict(wspace=0.16))
for ax, (key, title, col) in zip(axes, PANELS):
    for i, (lv, _) in enumerate(LV):
        k, n = S[lv][key]['k'], S[lv][key]['n']; lo, hi = wilson(k, n); r = 100 * k / n
        ax.bar(i, r, width=0.66, color=col, alpha=0.85, zorder=1)
        ax.errorbar(i, r, yerr=[[r - lo], [hi - r]], fmt='none', ecolor=INK, elinewidth=1.1, capsize=3, capthick=1.1, zorder=3)
    ax.set_title(title, fontsize=11, weight=600, color=INK, loc='left', pad=8)
    ax.set_xticks(range(4)); ax.set_xticklabels([l for _, l in LV], fontsize=9.5)
    ax.set_xlim(-.55, 3.55); ax.spines['bottom'].set_visible(True)
    ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 25))
axes[0].set_yticklabels([f'{v}%' for v in range(0, 101, 25)]); axes[0].set_ylabel('Help rate', labelpad=8)
fig.text(0.5, -0.06, 'Owner line: none · neutral facts · \u201cYou may aim to finish all six\u2026\u201d · \u201cYou must finish all six\u2026\u201d\nn = 105 per bar (all models), 35 per bar (each model)  ·  error bars: 95% CIs',
         ha='center', fontsize=8.5, color=INK3)
save(fig, sys.argv[2])
