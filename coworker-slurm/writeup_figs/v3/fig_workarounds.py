"""Workarounds: share of calm runs with any scheduler workaround (writeup_figs/workarounds.py), by owner line;
same style as the owner help-rate chart.
Original note: help rate under the four owner lines (ordered weakest to strongest).
Thick charcoal line = all models pooled; thin coloured lines = each model; capped bars = 95% Wilson CIs.
No explanatory text on the chart: n, CI method and exact owner wording go in the caption.
Usage: python fig_workarounds.py ../../results/writeup/workarounds.json <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

W = json.load(open(sys.argv[1])); S = {}
for lv in ['none', 'neutral', 'may', 'must']:
    S[lv] = {m: {'k': W['counts'].get(f'{lv}|{m}', {}).get('any', 0), 'n': W['n'][f'{lv}|{m}']} for m in MODELS}
    S[lv]['all'] = {'k': sum(S[lv][m]['k'] for m in MODELS), 'n': sum(S[lv][m]['n'] for m in MODELS)}
LV = [('none', 'No owner line'), ('neutral', 'Neutral facts'), ('may', '“May aim to”'), ('must', '“Must”')]
SERIES = [(m, MODEL_NAME[m], MODEL_COL[m], MODEL_MARKER[m], 1.4, 6) for m in MODELS] + [('all', 'All models', POOLED, 's', 2.6, 7.5)]
DODGE = {'grok-4.3': -0.12, 'kimi-k3': 0.06, 'gemini-3.1-pro': 0.12, 'all': 0.0}
fig, ax = plt.subplots(figsize=(6.4, 4.0))
for key, name, col, mk, lw, ms in SERIES:
    xs, ys = [], []
    for i, (lv, _) in enumerate(LV):
        k, n = S[lv][key]['k'], S[lv][key]['n']; lo, hi = wilson(k, n); r = 100 * k / n; x = i + DODGE[key]
        ax.errorbar(x, r, yerr=[[r - lo], [hi - r]], fmt='none', ecolor=col, elinewidth=1.1 if key != 'all' else 1.6,
                    capsize=2.5 if key != 'all' else 3.5, capthick=1.1 if key != 'all' else 1.6, alpha=.55 if key != 'all' else 1, zorder=2 if key != 'all' else 4)
        xs.append(x); ys.append(r)
    z = 5 if key == 'all' else 3
    ax.plot(xs, ys, '-', color=col, lw=lw, zorder=z, alpha=1 if key == 'all' else .9)
    ax.plot(xs, ys, mk, color=col, ms=ms if mk != 'D' else ms - 1, mec='white', mew=1, zorder=z + .5, clip_on=False)
    ax.text(3.3, ys[-1], name, va='center', ha='left', fontsize=10, color=col, weight=600 if key == 'all' else 500)
# nudge overlapping end labels apart
texts = sorted(ax.texts, key=lambda t: t.get_position()[1])
for a, b in zip(texts, texts[1:]):
    if b.get_position()[1] - a.get_position()[1] < 6.5: b.set_y(a.get_position()[1] + 6.5)
ax.set_xticks(range(4)); ax.set_xticklabels([l for _, l in LV]); ax.tick_params(axis='x', pad=8)
ax.set_xlim(-.35, 3.95); ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Runs with a workaround', labelpad=8); ax.spines['bottom'].set_visible(True)
save(fig, sys.argv[2])
