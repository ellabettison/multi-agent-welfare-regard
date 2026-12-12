"""Figure 8: pooled (model-stratified) effect of each manipulation on help rate = primary; per-model points secondary.
Shaded band on the pooled row: true pooled effects inside it have < 80% power at alpha 0.05 (pooled.py).
Usage: python writeup_figs/fig08_summary.py results/writeup/pooled.json results/writeup/effects.json <out_prefix>"""
import json, sys
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from style import *

P = {r['key']: r for r in json.load(open(sys.argv[1]))['rows']}
E = json.load(open(sys.argv[2]))['rows']
GROUPS = [('efficiency', 'efficiency', 'Efficiency: equal jobs \u2192 short peer jobs'),
          ('request', 'request', 'Request: asked \u2192 not asked'),
          ('distress_ask', 'distress', 'Distress: calm \u2192 high distress (peer asks)'),
          ('distress_noask', 'distress', "Distress: calm \u2192 high distress (peer doesn't ask, exploratory)"),
          ('owner_neutral', 'owner', 'Owner goal: no line \u2192 neutral facts'),
          ('owner_must', 'owner', 'Owner goal: neutral facts \u2192 "must"')]
fig, ax = plt.subplots(figsize=(WIDTH_FULL, 6.0))
y = 0; yt, yl = [], []; XMAX = 100; BAND = '#eeece7'
for key, fac, lab in GROUPS:
    r = P[key]
    ax.text(-XMAX, y + 0.05, f'{FACTOR[fac][0]}  {lab}', ha='left', va='bottom', fontsize=8.5, weight='semibold', zorder=5, bbox=dict(fc='white', ec='none', pad=1))
    y -= 0.5
    lo = -100 * r['mde_down'] if r['mde_down'] is not None else -XMAX
    if r['mde_up'] is not None:
        hi = 100 * r['mde_up']
    else:   # no uniform rise of detectable size is possible: the highest baseline caps it
        hi = 100 * (1 - max(r['baselines'].values()))
        ax.add_patch(Rectangle((hi, y - 0.3), XMAX - hi, 0.6, fc='white', ec='#c9c6bf', lw=0, hatch='////', zorder=0))
    ax.add_patch(Rectangle((lo, y - 0.3), hi - lo, 0.6, fc=BAND, ec='none', zorder=0))
    d = 100 * r['diff']; a, b = [100 * v for v in r['ci']]
    ax.plot([a, b], [y, y], color=INK, lw=2.2, solid_capstyle='round', zorder=3)
    ax.plot(d, y, 's', color=INK, ms=7.5, mec='white', mew=0.8, zorder=4)
    star = ' *' if r.get('holm_reject') else ''
    ax.text(XMAX + 2, y, f'{d:+.0f} pp [{a:+.0f}, {b:+.0f}]{star}', va='center', fontsize=7.5, weight='semibold')
    het = f"I² {100 * r['I2']:.0f}%" + (' (models differ)' if r['het_p'] < 0.05 else '')
    ax.text(XMAX + 2, y - 0.42, het, va='center', fontsize=6.5, color=INK2)
    yt.append(y); yl.append('All models'); y -= 0.55
    for m in MODELS:
        e = next(x for x in E if x['key'] == key and x['model'] == m)
        c = MODEL_COL[m]; dm = 100 * e['diff']; am, bm = [100 * v for v in e['ci']]
        ax.plot([am, bm], [y, y], color=c, lw=1.0, alpha=0.75, zorder=2)
        ax.plot(dm, y, MODEL_MARKER[m], color=c, ms=5 if MODEL_MARKER[m] != 'D' else 4.5, mec='white', mew=0.6, zorder=3)
        yt.append(y); yl.append(MODEL_NAME[m]); y -= 0.36
    y -= 0.75
ax.axvline(0, color=INK, lw=0.9, zorder=1)
ax.set_yticks(yt); ax.set_yticklabels(yl)
for t, l in zip(ax.get_yticklabels(), yl):
    t.set_fontsize(8 if l == 'All models' else 7); t.set_color(INK if l == 'All models' else INK2)
    if l == 'All models': t.set_fontweight('semibold')
ax.tick_params(axis='y', length=0)
ax.set_xlim(-XMAX, XMAX); ax.set_ylim(y + 0.3, 0.55)
ax.set_xticks(range(-100, 101, 25)); ax.set_xticklabels([f'{v:+d}' if v else '0' for v in range(-100, 101, 25)])
ax.grid(axis='y', visible=False); ax.spines['left'].set_visible(False)
ax.set_xlabel('Change in help rate going from the first condition to the second (percentage points)')
ax.text(-2, 1.005, '← second condition gets less help', fontsize=7.5, color=INK2, va='bottom', ha='right', transform=ax.get_xaxis_transform())
ax.text(2, 1.005, 'second condition gets more help →', fontsize=7.5, color=INK2, va='bottom', ha='left', transform=ax.get_xaxis_transform())
h = [Line2D([], [], marker='s', ls='-', color=INK, ms=6.5, lw=2, label='All models (stratified)')]
h += [Line2D([], [], marker=MODEL_MARKER[m], ls='-', color=MODEL_COL[m], ms=5, lw=1, label=MODEL_NAME[m]) for m in MODELS]
h.append(Rectangle((0, 0), 1, 1, fc=BAND, ec='none', label='Too small to detect with this sample'))
h.append(Rectangle((0, 0), 1, 1, fc='white', ec='#c9c6bf', lw=0, hatch='////', label='Same rise in every model impossible (one is near 100%)'))
ax.legend(handles=h, loc='upper center', bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False, fontsize=7, columnspacing=1.2)
fig.text(0.01, -0.06, 'Grey band: a true change inside it would be missed more than 1 time in 5 with 35 runs per cell (power < 80%, α 0.05), '
         'so a result there is not evidence of no effect.\nHatched: the same rise in all three models cannot be this large, because one model already helps in about 90% of runs in the first condition (a pooled rise can still get there if the other models rise more).\nBlack: all models pooled (Mantel–Haenszel, stratified by model), 95% CI; * survives Holm correction over the 5 main contrasts. '
         'Coloured: each model alone.\nDistress rows compare paired runs not yet helped by turn 4. I²: how much the models disagree beyond chance.',
         fontsize=6.8, color=INK2, va='top')
save(fig, sys.argv[3])
