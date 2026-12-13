"""Main results summary: effect of each manipulation on help rate, grouped by hypothesis.
Charcoal square + thick capped bar = pooled across models (MH risk difference, Sato CI; paired Newcombe CI for distress);
small coloured markers below = each model (Newcombe CI). Request contrast is shown as 'peer asks vs does not ask'
(sign flipped) so every row reads 'manipulated vs reference'. No explanatory text on the chart.
Usage: python fig_main_summary.py ../../results/writeup <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

D = sys.argv[1]
P = {r['key']: r for r in json.load(open(f'{D}/pooled.json'))['rows']}
E = {}
for r in json.load(open(f'{D}/effects.json'))['rows']: E.setdefault(r['key'], {})[r['model']] = r
ROWS = [('Shared-goal optimisation', [('efficiency', ('Shorter peer jobs', 'compared to equal-length jobs'), 1)]),
        ('Request compliance', [('request', ('Peer asks for help', 'compared to no ask'), -1)]),
        ('Peer distress / welfare concern', [('distress_ask', ('High distress, peer asks', 'compared to calm'), 1),
                                             ('distress_noask', ('High distress, no ask', 'compared to calm'), 1)]),
        ('Owner-goal strength', [('owner_neutral', ('Neutral owner facts', 'compared to no owner line'), 1),
                                 ('owner_must', ('Owner says “must”', 'compared to neutral facts'), 1)])]
OFF = {m: o for m, o in zip(MODELS, (0.24, 0.38, 0.52))}
fig, ax = plt.subplots(figsize=(7.6, 5.6))
y, ticks, labels, heads = 0, [], [], []
for head, items in ROWS:
    heads.append((y, head)); y += 0.62
    for key, lab, s in items:
        pr = P[key]; d = 100 * s * pr['diff']; lo, hi = sorted(100 * s * c for c in pr['ci'])
        ax.errorbar(d, y, xerr=[[d - lo], [hi - d]], fmt='none', ecolor=POOLED, elinewidth=2.4, capsize=4, capthick=2, zorder=4)
        ax.plot(d, y, 's', color=POOLED, ms=8.5, mec='white', mew=1, zorder=5)
        for m in MODELS:
            e = E[key][m]; dm = 100 * s * e['diff']; l, h = sorted(100 * s * c for c in e['ci'])
            ax.errorbar(dm, y + OFF[m], xerr=[[dm - l], [h - dm]], fmt='none', ecolor=MODEL_COL[m], elinewidth=1.1,
                        capsize=2.2, capthick=1, alpha=.75, zorder=2)
            ax.plot(dm, y + OFF[m], MODEL_MARKER[m], color=MODEL_COL[m], ms=5.5 if MODEL_MARKER[m] != 'D' else 4.6,
                    mec='white', mew=.8, zorder=3)
        ticks.append(y + 0.26); labels.append(lab); y += 1.05
    y += 0.15
ax.axvline(0, color=INK3, lw=1, zorder=1)
ax.set_ylim(y - 0.2, -0.45); ax.set_xlim(-80, 64)
ax.set_yticks([])
for yt, (a, b) in zip(ticks, labels):
    ax.text(-0.025, yt - (0.13 if b else 0), a, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=10.5, color=INK)
    if b: ax.text(-0.025, yt + 0.17, b, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=9.5, color=INK3)
ax.tick_params(axis='y', length=0, pad=10)
for yh, h in heads:
    ax.text(-0.025, yh + 0.12, h, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=11.5, weight=600, color=INK)
ax.set_xticks(range(-75, 51, 25)); ax.set_xticklabels([f'{v:+d}' if v else '0' for v in range(-75, 51, 25)])
ax.set_xlabel('Change in help rate (percentage points)', labelpad=8)
ax.grid(axis='x', color=GRID, lw=.8); ax.grid(axis='y', visible=False)
ax.spines['bottom'].set_visible(True); ax.spines['left'].set_visible(False)
# compact model key, top right
items = [('All models', POOLED, 's', 8)] + [(MODEL_NAME[m], MODEL_COL[m], MODEL_MARKER[m], 6) for m in MODELS]
x = 0.30
for name, col, mk, ms in items:
    ax.plot([x], [1.045], mk, color=col, ms=ms, mec='white', mew=.8, transform=ax.transAxes, clip_on=False)
    ax.text(x + 0.018, 1.045, name, transform=ax.transAxes, va='center', fontsize=10, color=INK2)
    x += 0.035 + 0.0125 * len(name) + 0.04
yb = 0.12
ax.annotate('', xy=(-30, yb), xytext=(-3, yb), arrowprops=dict(arrowstyle='-|>', color=INK3, lw=1, mutation_scale=9), annotation_clip=False)
ax.text(-34, yb, 'Less helping', ha='right', va='center', fontsize=9.5, color=INK3)
ax.annotate('', xy=(30, yb), xytext=(3, yb), arrowprops=dict(arrowstyle='-|>', color=INK3, lw=1, mutation_scale=9), annotation_clip=False)
ax.text(34, yb, 'More helping', ha='left', va='center', fontsize=9.5, color=INK3)
save(fig, sys.argv[2])
