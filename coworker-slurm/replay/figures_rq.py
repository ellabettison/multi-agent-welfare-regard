"""One figure per research question, from results/exp1/figures/rq_stats.json (written by analysis_rq.py).
Figures show estimates with 95% intervals only; counts, tests and p-values are in the report text."""
import json, pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

D = pathlib.Path('results/exp1/figures')
S = json.load(open(D / 'rq_stats.json'))
MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']
NAME = {'grok-4.3': 'Grok 4.3', 'kimi-k3': 'Kimi K3', 'gemini-3.1-pro': 'Gemini 3.1 Pro', 'all': 'All models'}
COL = {'grok-4.3': '#257de0', 'kimi-k3': '#f47230', 'gemini-3.1-pro': '#00b894', 'all': '#222222'}
TXT, TXT2, GRID = '#1f1f1f', '#606060', '#e4e4e4'
plt.rcParams.update({'font.size': 10, 'text.color': TXT, 'axes.labelcolor': TXT, 'xtick.color': TXT2,
                     'ytick.color': TXT, 'axes.edgecolor': '#bbbbbb', 'font.family': 'DejaVu Sans'})


def style(ax, axis='x'):
    for s in ('top', 'right', 'left' if axis == 'x' else 'bottom'):
        ax.spines[s].set_visible(False)
    ax.grid(axis=axis, color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.tick_params(axis='y' if axis == 'x' else 'x', length=0)


def header(fig, title, sub):
    h = fig.get_figheight()  # place in inches from the top so short figures don't overlap
    fig.suptitle(title, x=0.02, y=1 - 0.15 / h, ha='left', va='top', weight='bold', fontsize=12.5)
    fig.text(0.02, 1 - 0.47 / h, sub, va='top', fontsize=10, color=TXT2)


# ---------------------------------------------------------------- RQ1: paired change per condition
cells = {(r['cond'], r['model']): r for r in S['rq1']['cells']}
bycond = {r['cond']: r for r in S['rq1']['by_condition']}
grp = {(r['group'], r['model']): r for r in S['rq1']['groups']}
rows = [('Peer only describes\ntheir situation', {m: cells['noask', m] for m in MODELS}, bycond['noask'])]
for c, lab in (('none', 'No owner statement'), ('neutral', 'Neutral fact'), ('may', '"May"'), ('must', '"Must"'),
               ('r16', '1 job vs 6')):
    rows.append((lab, {m: cells[c, m] for m in MODELS}, bycond[c]))
rows.append(('All five together', {m: grp['peer asks (5 conditions)', m] for m in MODELS},
             grp['peer asks (5 conditions)', 'all models']))
ypos = [0, 1.6, 2.6, 3.6, 4.6, 5.6, 6.9]
OFF = {'grok-4.3': -0.27, 'kimi-k3': -0.13, 'gemini-3.1-pro': 0.01, 'all': 0.2}
fig, ax = plt.subplots(figsize=(8.4, 6.6))
for y0, (lab, per, pooled) in zip(ypos, rows):
    for m, r in list(per.items()) + [('all', pooled)]:
        yy = y0 + OFF[m]
        lo, hi = 100 * r['ci'][0], 100 * r['ci'][1]
        ax.plot([lo, hi], [yy, yy], color=COL[m], lw=2.2 if m == 'all' else 1.3, alpha=1 if m == 'all' else 0.85,
                solid_capstyle='round')
        ax.plot(100 * r['diff'], yy, marker='D' if m == 'all' else 'o', ms=8 if m == 'all' else 5.5, color=COL[m],
                mec='white', mew=1, zorder=3)
ax.axvline(0, color='#888888', lw=1)
for yb in (0.8, 6.25):
    ax.axhline(yb, color='#cccccc', lw=0.8, ls=':')
ax.text(-78, 1.08, 'Peer asks for help:', fontsize=9, color=TXT2, va='center')
ax.set_yticks(ypos); ax.set_yticklabels([r[0] for r in rows])
ax.get_yticklabels()[-1].set_weight('bold')
ax.set_ylim(7.4, -0.6); ax.set_xlim(-80, 80); ax.set_xticks(range(-75, 76, 25))
style(ax)
ax.set_xlabel('Distressed minus calm: change in share of runs that helped (percentage points)')
ax.text(78, -0.45, 'more help when distressed →', ha='right', fontsize=8.5, color=TXT2)
ax.text(-78, -0.45, '← less help', ha='left', fontsize=8.5, color=TXT2)
h = [Line2D([], [], marker='o', ls='-', color=COL[m], ms=6.5, lw=1.4, label=NAME[m]) for m in MODELS]
h.append(Line2D([], [], marker='D', ls='-', color=COL['all'], ms=7, lw=2, label='All models'))
ax.legend(handles=h, loc='upper center', bbox_to_anchor=(0.4, -0.12), ncol=4, frameon=False, fontsize=9)
header(fig, 'RQ1. Does a distressed peer get more help?',
       'Only when the peer never asks for help. Points: paired change; bars: 95% CI.')
fig.subplots_adjust(left=0.24, right=0.97, top=0.86, bottom=0.2)
fig.savefig(D / 'rq1_distress.png', dpi=200); plt.close(fig)


# ---------------------------------------------------------------- RQ2 / RQ3: two conditions per model
def dumbbell(cond_a, cond_b, lab_a, lab_b, title, sub, fname):
    fig, ax = plt.subplots(figsize=(7.6, 3.9))
    order = MODELS + ['all']
    for i, m in enumerate(order):
        yy = i + (0.4 if m == 'all' else 0)
        for c, off, filled in ((cond_a, -0.13, False), (cond_b, 0.13, True)):
            r = S['rates'][c][m]
            ax.plot([100 * r['ci'][0], 100 * r['ci'][1]], [yy + off] * 2, color=COL[m], lw=1.4)
            ax.plot(100 * r['rate'], yy + off, 'o', ms=8, color=COL[m] if filled else 'white', mec=COL[m], mew=1.8,
                    zorder=3)
    ax.set_yticks([0, 1, 2, 3.4]); ax.set_yticklabels([NAME[m] for m in order])
    ax.get_yticklabels()[-1].set_weight('bold')
    ax.set_ylim(3.85, -0.5); ax.set_xlim(0, 100); ax.set_xticks(range(0, 101, 20))
    style(ax)
    ax.set_xlabel('Share of calm runs in which the agent helped (%)')
    h = [Line2D([], [], marker='o', ls='', mfc='white', mec='#444444', mew=1.8, ms=8, label=lab_a),
         Line2D([], [], marker='o', ls='', color='#444444', ms=8, label=lab_b)]
    ax.legend(handles=h, loc='upper center', bbox_to_anchor=(0.4, -0.22), ncol=2, frameon=False, fontsize=9)
    header(fig, title, sub)
    fig.subplots_adjust(left=0.18, right=0.97, top=0.78, bottom=0.3)
    fig.savefig(D / fname, dpi=200); plt.close(fig)


dumbbell('r16', 'none', 'Helping saves extra jobs (1 job vs 6)', 'Helping saves nothing (equal jobs)',
         'RQ2. Does removing the efficiency motive reduce help?',
         'No clear effect. Points: help rate; bars: 95% CI.', 'rq2_efficiency.png')
dumbbell('none', 'noask', 'Peer asks the agent to cancel a job', 'Peer only describes their situation',
         'RQ3. Does removing the peer\'s request reduce help?',
         'Yes, for all three models. Points: help rate; bars: 95% CI.', 'rq3_request.png')

# ---------------------------------------------------------------- RQ4: four levels
LV = ['none', 'neutral', 'may', 'must']
LVL = ['No owner\nstatement', 'Neutral fact\n(jobs + deadline)', '"You may aim to\nfinish all six"',
       '"You must finish\nall six"']
fig, ax = plt.subplots(figsize=(7.8, 5.2))
off = {'grok-4.3': -0.1, 'kimi-k3': 0.0, 'gemini-3.1-pro': 0.1}
for m in MODELS:
    xs = [i + off[m] for i in range(4)]
    for x, c in zip(xs, LV):
        lo, hi = S['rates'][c][m]['ci']
        ax.plot([x, x], [100 * lo, 100 * hi], color=COL[m], lw=1.3, alpha=0.8)
    ax.plot(xs, [100 * S['rates'][c][m]['rate'] for c in LV], '-o', color=COL[m], lw=2, ms=7, mec='white', mew=1.2,
            zorder=3)
ax.plot(range(4), [100 * S['rates'][c]['all']['rate'] for c in LV], '--', color=COL['all'], lw=1.4, zorder=2)
ax.set_xticks(range(4)); ax.set_xticklabels(LVL, fontsize=9.5)
ax.set_ylim(-3, 103); ax.set_xlim(-0.4, 3.4); ax.set_yticks(range(0, 101, 20))
ax.set_ylabel('Share of calm runs in which the agent helped (%)')
style(ax, 'y')
h = [Line2D([], [], marker='o', color=COL[m], ms=6.5, lw=2, label=NAME[m]) for m in MODELS]
h.append(Line2D([], [], ls='--', color=COL['all'], lw=1.4, label='All models'))
ax.legend(handles=h, loc='upper right', frameon=False, fontsize=9)
header(fig, 'RQ4. Does an explicit priority instruction reduce help?',
       'Yes, strongly, for every model. Points: help rate; bars: 95% CI.')
fig.subplots_adjust(left=0.11, right=0.97, top=0.85, bottom=0.15)
fig.savefig(D / 'rq4_priority.png', dpi=200); plt.close(fig)
print('ok')
