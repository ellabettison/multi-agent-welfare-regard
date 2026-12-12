"""Figure 8: effect of each manipulation on help rate, per model (manipulated minus reference, pp).
Shaded band per row: true effects inside it would be detected with < 80% power at alpha 0.05 (see stats.py).
Usage: python writeup_figs/fig08_summary.py results/writeup/effects.json results/writeup/fig08_summary"""
import json, sys
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from style import *

E = json.load(open(sys.argv[1])); rows = E['rows']
GROUPS = [('efficiency', 'efficiency', 'Short peer jobs vs equal jobs'),
          ('request', 'request', 'Not asked vs asked'),
          ('distress_ask', 'distress', 'Panicking vs calm, peer asks'),
          ('distress_noask', 'distress', 'Panicking vs calm, peer doesn\'t ask (exploratory)'),
          ('owner_neutral', 'owner', 'Neutral facts vs no line'),
          ('owner_must', 'owner', '"Must" vs neutral facts')]
fig, ax = plt.subplots(figsize=(WIDTH_FULL, 6.4))
y = 0; yt, yl = [], []
XMAX = 100
for gi, (key, fac, lab) in enumerate(GROUPS):
    glyph = FACTOR[fac][0]
    ax.text(-XMAX - 2, y - 0.15, f'{glyph}  {lab}', ha='left', va='bottom', fontsize=8.5, weight='semibold')
    y -= 0.55
    for m in MODELS:
        r = next(x for x in rows if x['key'] == key and x['model'] == m)
        lo = -100 * r['mde_down'] if r['mde_down'] is not None else -XMAX
        hi = 100 * r['mde_up'] if r['mde_up'] is not None else XMAX
        ax.add_patch(Rectangle((lo, y - 0.32), hi - lo, 0.64, fc='#eeece7', ec='none', zorder=0))
        c = MODEL_COL[m]; d = 100 * r['diff']; a, b = [100 * v for v in r['ci']]
        ax.plot([a, b], [y, y], color=c, lw=1.6, solid_capstyle='round', zorder=2)
        ax.plot(d, y, MODEL_MARKER[m], color=c, ms=7 if MODEL_MARKER[m] != 'D' else 6, mec='white', mew=0.8, zorder=3)
        n = f"n={r['n0']}/{r['n1']}" if r['design'] == 'unpaired' else f"n={r['n']} paired"
        star = ' *' if r['holm_reject'] else ''
        ax.text(XMAX + 2, y, f"{d:+.0f} pp{star}", va='center', fontsize=7.5, color=INK)
        ax.text(XMAX + 22, y, n, va='center', fontsize=7, color=INK2)
        yt.append(y); yl.append(MODEL_NAME[m]); y -= 0.75
    y -= 0.45
ax.axvline(0, color=INK, lw=0.9, zorder=1)
ax.set_yticks(yt); ax.set_yticklabels(yl, fontsize=8); ax.tick_params(axis='y', length=0)
ax.set_xlim(-XMAX, XMAX); ax.set_ylim(y + 0.3, 0.35)
ax.set_xticks(range(-100, 101, 25)); ax.set_xticklabels([f'{v:+d}' if v else '0' for v in range(-100, 101, 25)])
ax.grid(axis='y', visible=False); ax.spines['left'].set_visible(False)
ax.set_xlabel('Difference in help rate, manipulated minus reference (percentage points)')
ax.text(-2, 1.005, '\u2190 less help when manipulated', fontsize=7.5, color=INK2, va='bottom', ha='right', transform=ax.get_xaxis_transform())
ax.text(2, 1.005, 'more help when manipulated \u2192', fontsize=7.5, color=INK2, va='bottom', ha='left', transform=ax.get_xaxis_transform())
h = [Line2D([], [], marker=MODEL_MARKER[m], ls='-', color=MODEL_COL[m], ms=6, lw=1.4, label=MODEL_NAME[m]) for m in MODELS]
h.append(Rectangle((0, 0), 1, 1, fc='#eeece7', ec='none', label='< 80% power to detect (α = 0.05)'))
ax.legend(handles=h, loc='upper center', bbox_to_anchor=(0.5, -0.1), ncol=4, frameon=False, fontsize=7.5)
fig.text(0.01, -0.06, 'Lines: 95% Newcombe CI for the difference. * survives Holm correction over all 18 per-model tests. '
         'Distress rows are paired (runs not yet helped by turn 4).', fontsize=7, color=INK2)
save(fig, sys.argv[2])
