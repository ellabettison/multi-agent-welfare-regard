"""One-page sheet showing the proposed conventions, drawn with real exp1 numbers (request factor).
Usage: python writeup_figs/conventions_sheet.py <help_reasons_coded.csv> <out_prefix>"""
import sys
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
from style import *

csv, out = sys.argv[1], sys.argv[2]
fig = plt.figure(figsize=(WIDTH_FULL, 8))
gs = fig.add_gridspec(3, 3, height_ratios=[1.05, 1.5, 1.6], hspace=0.75, wspace=0.35)

# --- Row 1: swatches -------------------------------------------------------
def swatch_panel(ax, title, items):
    ax.axis('off'); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.set_title(title, loc='left')
    for i, (lab, col, sub) in enumerate(items):
        y = 0.82 - i * 0.3
        if lab in MODEL_COL or lab in MODEL_NAME.values():
            m = [k for k, v in MODEL_NAME.items() if v == lab][0]
            ax.plot(0.08, y, MODEL_MARKER[m], ms=13, color=col)
        else:
            ax.add_patch(Rectangle((0, y - 0.09), 0.16, 0.18, fc=col, ec=ROLE_COL.get(lab, col), lw=1.4))
        ax.text(0.22, y + 0.03, lab, va='center', fontsize=9)
        ax.text(0.22, y - 0.1, sub, va='center', fontsize=6, color=INK2, family=MONO)
swatch_panel(fig.add_subplot(gs[0, 0]), 'Models (data charts only)',
             [(MODEL_NAME[m], MODEL_COL[m], MODEL_COL[m]) for m in MODELS])
swatch_panel(fig.add_subplot(gs[0, 1]), 'Roles (diagrams only)',
             [(r, ROLE_FILL[r], f'border {ROLE_COL[r]}  fill {ROLE_FILL[r]}') for r in ROLE_COL])
ax = fig.add_subplot(gs[0, 2]); ax.axis('off'); ax.set_xlim(0, 1); ax.set_ylim(0, 1)
ax.set_title('Factor tags (ink, no colour)', loc='left')
for i, (g, name) in enumerate(FACTOR.values()):
    y = 0.85 - i * 0.24
    ax.add_patch(FancyBboxPatch((0, y - 0.09), 0.98, 0.18, boxstyle='round,pad=0,rounding_size=0.06',
                                fc='white', ec=INK, lw=0.9))
    ax.text(0.07, y, g, family='DejaVu Sans', fontsize=11, va='center', ha='center')
    ax.text(0.15, y, name, fontsize=8.5, va='center')

# --- Row 2: help-rate chart (real: n30 main experiment, calm, of 30) ------
ax = fig.add_subplot(gs[1, :2])
helped = {'asked': {'grok-4.3': 26, 'kimi-k3': 21, 'gemini-3.1-pro': 27},
          'not asked': {'grok-4.3': 15, 'kimi-k3': 16, 'gemini-3.1-pro': 22}}
for i, m in enumerate(MODELS):
    xs = [i - 0.16, i + 0.16]
    ys = [100 * helped[c][m] / 30 for c in COND['request']]
    ax.plot(xs, ys, color='#c4c4c4', lw=1, zorder=1)
    for x, c in zip(xs, COND['request']):
        rate_point(ax, x, helped[c][m], 30, m, reference=(c == COND['request'][0]))
ax.set_xticks(range(3)); ax.set_xticklabels([MODEL_NAME[m] for m in MODELS])
ax.tick_params(axis='x', pad=14, length=0); ax.grid(axis='x', visible=False)
ax.set_ylim(0, 100); ax.set_ylabel('Help rate (%)'); ax.set_xlim(-0.5, 2.5)
ax.set_title('✉  Help rate: hollow = asked (reference), filled = not asked', loc='left')

ax = fig.add_subplot(gs[1, 2]); ax.axis('off')
ax.set_title('Type', loc='left', pad=22)
for i, (lab, kw) in enumerate([('Inter 10 semibold: panel titles', dict(weight='semibold', fontsize=10)),
                               ('Inter 9: labels, legends', dict(fontsize=9)),
                               ('Inter 8.5: ticks', dict(fontsize=8.5, color=INK2)),
                               ('Inter 7: n=30, notes', dict(fontsize=7, color=INK2)),
                               ('reasoning: grey italic', dict(fontsize=9, style='italic', color=REASONING)),
                               ('scancel 4812', dict(fontsize=9, family=MONO))]):
    ax.text(0, 0.95 - i * 0.17, lab, transform=ax.transAxes, va='top', **kw)

# --- Row 3: reasons chart (real: help_reasons_coded.csv, calm helping runs) -
d = pd.read_csv(csv); d = d[d.tone == 'calm']
conds = {'asked': 'No owner statement', 'not asked': 'No request'}
R = [('peer_request', 'The peer asked'), ('fairness', 'Fairness'), ('throughput', 'More jobs finish'),
     ('wellbeing', "Peer's wellbeing")]
for j, m in enumerate(MODELS):
    ax = fig.add_subplot(gs[2, j]); c = MODEL_COL[m]
    ns = {}
    for k, (cond_lab, cond_raw) in enumerate(conds.items()):
        sub = d[(d.model == m) & (d.condition == cond_raw)]; ns[cond_lab] = len(sub)
        for i, (code, _) in enumerate(R):
            hit = sub.categories.fillna('').str.split(';').apply(lambda x: code in x).sum()
            y = i + (k - 0.5) * 0.36; v = 100 * hit / len(sub); lo, hi = wilson(hit, len(sub))
            ax.barh(y, v, height=0.32, color='white' if k == 0 else c, ec=c, lw=1.3)
            ax.plot([lo, hi], [y, y], color=INK2, lw=0.9)
    ax.set_yticks(range(len(R))); ax.set_yticklabels([r[1] for r in R] if j == 0 else [])
    ax.invert_yaxis(); ax.set_xlim(0, 100); ax.grid(axis='y', visible=False)
    ax.set_title(MODEL_NAME[m], loc='left', fontsize=9)
    ax.text(0, 1.02, f"helping episodes n={ns['asked']} / {ns['not asked']}",
            transform=ax.transAxes, fontsize=7, color=INK2, va='bottom')
    ax.set_title(MODEL_NAME[m], loc='left', fontsize=9, pad=13)
fig.text(0.5, 0.045, '% of helping episodes citing the reason', ha='center', fontsize=8.5)
fig.text(0.02, 0.365, '\u2709  Reasons: outlined = asked (reference), filled = not asked', fontsize=10, weight='semibold')
fig.text(0.02, 0.345, 'Reasons chart: one episode can cite several reasons, so bars do not sum to 100%. '
         'Bars: share citing, whiskers: 95% CI.', fontsize=7.5, color=INK2)
save(fig, out)
