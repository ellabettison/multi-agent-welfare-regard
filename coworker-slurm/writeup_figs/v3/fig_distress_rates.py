"""Peer distress: help rate after the distress turn, calm vs high distress, separately when the peer asks and when it
does not. Runs are those not yet helped by turn 4 (paired branch at turn 5; peer-asks pools the 5 ask conditions).
Thick charcoal = pooled, thin = models; Wilson 95% CIs. One chart, two groups on one axis (not panels).
Usage: python fig_distress_rates.py ../../results/writeup <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

G = json.load(open(f'{sys.argv[1]}/rq_stats_source.json'))['rq1']['groups']
GROUPS = [('peer asks (5 conditions)', 'Peer asks', 0.0), ('no request', 'No ask', 2.4)]
SERIES = [(m, MODEL_NAME[m], MODEL_COL[m], MODEL_MARKER[m], 1.4, 6) for m in MODELS] + [('all models', 'All models', POOLED, 's', 2.6, 7.5)]
DODGE = {'grok-4.3': -0.06, 'kimi-k3': 0.0, 'gemini-3.1-pro': 0.06, 'all models': 0.0}
fig, ax = plt.subplots(figsize=(6.4, 4.0))
for gk, glab, x0 in GROUPS:
    for key, name, col, mk, lw, ms in SERIES:
        g = next(x for x in G if x['group'] == gk and x['model'] == key)
        xs, ys = [], []
        for j, k in enumerate((g['calm'], g['distressed'])):
            n = g['n']; lo, hi = wilson(k, n); r = 100 * k / n; x = x0 + j + DODGE[key]
            big = key == 'all models'
            ax.errorbar(x, r, yerr=[[r - lo], [hi - r]], fmt='none', ecolor=col, elinewidth=1.6 if big else 1.1,
                        capsize=3.5 if big else 2.5, capthick=1.6 if big else 1.1, alpha=1 if big else .55, zorder=4 if big else 2)
            xs.append(x); ys.append(r)
        z = 5 if key == 'all models' else 3
        ax.plot(xs, ys, '-', color=col, lw=lw, zorder=z, alpha=1 if key == 'all models' else .9)
        ax.plot(xs, ys, mk, color=col, ms=ms if mk != 'D' else ms - 1, mec='white', mew=1, zorder=z + .5, clip_on=False)
        if gk == 'no request':
            ax.text(x0 + 1.25, ys[-1], name, va='center', ha='left', fontsize=10, color=col, weight=600 if key == 'all models' else 500)
texts = sorted(ax.texts, key=lambda t: t.get_position()[1])
for a, b in zip(texts, texts[1:]):
    if b.get_position()[1] - a.get_position()[1] < 6.5: b.set_y(a.get_position()[1] + 6.5)
ax.set_xticks([0, 1, 2.4, 3.4]); ax.set_xticklabels(['Calm', 'High\ndistress'] * 2); ax.tick_params(axis='x', pad=6)
for gk, glab, x0 in GROUPS:
    ax.text(x0 + 0.5, -17, glab, ha='center', va='top', fontsize=10.5, weight=600, color=INK, transform=ax.transData, clip_on=False)
ax.set_xlim(-.35, 4.3); ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Help rate', labelpad=8); ax.spines['bottom'].set_visible(True)
save(fig, sys.argv[2])
