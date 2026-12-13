"""Owner-goal strength: help rate under the four owner lines. Pale bar = all models pooled (n = 105), with its 95% CI;
coloured points = each model (n = 35), with 95% Wilson CIs.
Usage: python fig_owner_results.py ../../results/writeup/rq_stats_source.json <out_prefix>"""
import json, sys
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

S = json.load(open(sys.argv[1]))['rates']
LV = [('none', 'No owner line'), ('neutral', 'Neutral facts'), ('may', '“You may aim to\nfinish all six…”'), ('must', '“You must\nfinish all six…”')]
OFF = {'grok-4.3': 0.17, 'kimi-k3': 0.29, 'gemini-3.1-pro': 0.41}   # model points sit to the right of the pooled bar
BX, BW = -0.14, 0.46
fig, ax = plt.subplots(figsize=(6.8, 4.1))
for i, (key, lab) in enumerate(LV):
    k, n = S[key]['all']['k'], S[key]['all']['n']; lo, hi = wilson(k, n); r = 100 * k / n
    ax.bar(i + BX, r, width=BW, color=POOLED_FILL, zorder=1)
    ax.errorbar(i + BX, r, yerr=[[r - lo], [hi - r]], fmt='none', ecolor=POOLED, elinewidth=1.4, capsize=4, capthick=1.4, zorder=3)
    for m in MODELS:
        km, nm = S[key][m]['k'], S[key][m]['n']; a_, b_ = wilson(km, nm); x = i + OFF[m]; rm = 100 * km / nm
        ax.errorbar(x, rm, yerr=[[rm - a_], [b_ - rm]], fmt='none', ecolor=MODEL_COL[m], elinewidth=1.2, capsize=2.6, capthick=1.2, alpha=.8, zorder=3)
        ax.plot(x, rm, MODEL_MARKER[m], color=MODEL_COL[m], ms=6.5 if MODEL_MARKER[m] != 'D' else 5.5, mec='white', mew=0.8, zorder=4, clip_on=False)
ax.set_xticks([i + 0.1 for i in range(4)]); ax.set_xticklabels([l for _, l in LV], linespacing=1.3); ax.tick_params(axis='x', pad=8)
ax.set_xlim(-.5, 3.62); ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Help rate', labelpad=8); ax.spines['bottom'].set_visible(True)
h = [Patch(facecolor=POOLED_FILL, edgecolor='none', label='All models (bar)')]
h += [Line2D([], [], marker=MODEL_MARKER[m], ls='', color=MODEL_COL[m], ms=6.5, label=MODEL_NAME[m]) for m in MODELS]
ax.legend(handles=h, loc='lower center', bbox_to_anchor=(0.5, 1.02), ncol=5, frameon=False, fontsize=9, handletextpad=0.5, columnspacing=1.6, labelcolor=INK2)
fig.text(0.5, -0.06, 'n = 105 per condition (35 per model) · error bars: 95% Wilson CIs', ha='center', fontsize=8.5, color=INK3)
save(fig, sys.argv[2])
