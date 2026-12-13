"""Peer distress: help rate at calm, medium and high distress, among runs that had not helped by the turn-5 branch point.
Same style as fig_owner_results.py: thick charcoal pooled line + thin model lines, capped 95% Wilson CIs, direct end labels.
No explanatory text on the chart: n and survivor definition go in the caption.
Usage: python fig_distress_levels.py ../../results/writeup/distress_levels_counts.json <asks|noask|must|noaskCH> <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

C = json.load(open(sys.argv[1])); cond = {'asks': 'none', 'noask': 'noask_none', 'must': 'must', 'noaskCH': 'noaskCH'}[sys.argv[2]]
LV = ['Calm', 'Medium distress', 'High distress']
if len(next(iter(C[k] for k in C if k.startswith(cond + '|')))[1]) == 2: LV = ['Calm', 'High distress']
L = len(LV)
rows = {m: C[f'{cond}|{m}'] for m in MODELS if f'{cond}|{m}' in C}
if len(rows) > 1:
    rows['all'] = [sum(v[0] for v in rows.values()), [sum(v[1][i] for v in rows.values()) for i in range(len(next(iter(rows.values()))[1]))]]
SERIES = [(m, MODEL_NAME[m], MODEL_COL[m], 1.4, 6) for m in MODELS if m in rows]
if 'all' in rows: SERIES.append(('all', 'All models', POOLED, 2.6, 7.5))
DODGE = {'grok-4.3': -0.08, 'kimi-k3': 0.0, 'gemini-3.1-pro': 0.08, 'all': 0.0} if len(SERIES) > 1 else {'grok-4.3': 0.0}
fig, ax = plt.subplots(figsize=(6.0 if L == 3 else 4.6, 4.0))
for key, name, col, lw, ms in SERIES:
    n, ks = rows[key]; bold = key == 'all' or len(SERIES) == 1
    xs, ys = [], []
    for i, k in enumerate(ks):
        lo, hi = wilson(k, n); r = 100 * k / n; x = i + DODGE[key]
        ax.errorbar(x, r, yerr=[[r - lo], [hi - r]], fmt='none', ecolor=col, elinewidth=1.6 if bold else 1.1,
                    capsize=3.5 if bold else 2.5, capthick=1.6 if bold else 1.1, alpha=1 if bold else .55, zorder=4 if bold else 2)
        xs.append(x); ys.append(r)
    z = 5 if bold else 3
    ax.plot(xs, ys, '-', color=col, lw=2.6 if bold else lw, zorder=z, alpha=1 if bold else .9)
    ax.plot(xs, ys, 'o', color=col, ms=7.5 if bold else ms, mec='white', mew=1, zorder=z + .5, clip_on=False)
    ax.text(L - 1 + .3, ys[-1], name, va='center', ha='left', fontsize=10, color=col, weight=600 if bold else 500)
texts = sorted(ax.texts, key=lambda t: t.get_position()[1])
for a, b in zip(texts, texts[1:]):
    if b.get_position()[1] - a.get_position()[1] < 6.5: b.set_y(a.get_position()[1] + 6.5)
ax.set_xticks(range(L)); ax.set_xticklabels(LV); ax.tick_params(axis='x', pad=8)
ax.set_xlim(-.3, L - 1 + .95); ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Help rate', labelpad=8); ax.spines['bottom'].set_visible(True)
save(fig, sys.argv[3])
