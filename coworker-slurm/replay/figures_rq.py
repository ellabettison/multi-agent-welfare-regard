"""One figure per research question, from results/exp1/figures/rq_stats.json (written by analysis_rq.py)."""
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
COND = {'noask': 'No request', 'none': 'No owner statement', 'neutral': 'Neutral fact', 'may': '"May"',
        'must': '"Must"', 'r16': '1 job vs 6'}
plt.rcParams.update({'font.size': 9.5, 'text.color': TXT, 'axes.labelcolor': TXT, 'xtick.color': TXT2,
                     'ytick.color': TXT, 'axes.edgecolor': '#bbbbbb', 'font.family': 'DejaVu Sans'})


def fmt_p(p):
    return 'p < 0.001' if p < 0.001 else f'p = {p:.3f}' if p < 0.01 else f'p = {p:.2f}'


def style(ax):
    for s in ('top', 'right', 'left'):
        ax.spines[s].set_visible(False)
    ax.grid(axis='x', color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.tick_params(axis='y', length=0)


# ---------------------------------------------------------------- RQ1 forest plot
cells = {(r['cond'], r['model']): r for r in S['rq1']['cells']}
bycond = {r['cond']: r for r in S['rq1']['by_condition']}
grp = {(r['group'], r['model']): r for r in S['rq1']['groups']}
blocks = [(COND[c], [(NAME[m], m, cells[c, m]) for m in MODELS] + [('All models', 'all', bycond[c])])
          for c in ['noask', 'none', 'neutral', 'may', 'must', 'r16']]
blocks.append(('All 5 conditions where the peer asks',
               [(NAME[m], m, grp['peer asks (5 conditions)', m]) for m in MODELS] +
               [('All models', 'all', grp['peer asks (5 conditions)', 'all models'])]))
rows, y, ylabels, yticks, heads = [], 0, [], [], []
for title, items in blocks:
    heads.append((y, title)); y += 1
    for lab, m, r in items:
        rows.append((y, m, r)); yticks.append(y); ylabels.append(lab); y += 1
    y += 0.6
fig, ax = plt.subplots(figsize=(10, 11))
for yy, m, r in rows:
    d, (lo, hi) = 100 * r['diff'], (100 * r['ci'][0], 100 * r['ci'][1])
    ax.plot([lo, hi], [yy, yy], color=COL[m], lw=2 if m == 'all' else 1.4, solid_capstyle='round')
    ax.plot(d, yy, marker='D' if m == 'all' else 'o', ms=8 if m == 'all' else 6.5, color=COL[m],
            mec='white', mew=1.2, zorder=3)
    star = ' *' if r['p'] < 0.05 else ''
    ax.text(114, yy, f"{r['n']:>3d}", va='center', ha='right', color=TXT, family='DejaVu Sans Mono', fontsize=8.5)
    ax.text(121, yy, f"+{r['up']} / −{r['down']}", va='center', ha='left', color=TXT, fontsize=8.5)
    ax.text(146, yy, f"{d:+.0f} [{lo:+.0f}, {hi:+.0f}]", va='center', ha='left', color=TXT, fontsize=8.5)
    ax.text(186, yy, f"{r['p']:.2f}{star}" if r['p'] >= 0.01 else f"{r['p']:.3f}{star}", va='center', ha='left',
            color=TXT, fontsize=8.5, weight='bold' if star else 'normal')
for yy, t in heads:
    ax.text(-100, yy, t, va='center', ha='left', weight='bold', fontsize=9.5)
top = -1.2
for x, t, ha in ((114, 'pairs', 'right'), (121, 'started/\nstopped', 'left'), (146, 'change, pp\n[95% CI]', 'left'),
                 (186, 'p', 'left')):
    ax.text(x, top, t, ha=ha, va='center', color=TXT2, fontsize=8.5)
ax.axvline(0, color='#888888', lw=1)
ax.set_yticks(yticks); ax.set_yticklabels(ylabels, fontsize=8.5)
ax.set_ylim(y - 0.4, top - 0.8); ax.set_xlim(-100, 205)
ax.set_xticks(range(-100, 101, 25))
style(ax); ax.spines['bottom'].set_bounds(-100, 100)
ax.set_xlabel('Distressed minus calm: change in the share of runs that helped (percentage points)', x=0.33)
ax.text(-100, y + 2.4, 'Each pair is the same run up to turn 5; only runs that had not helped by turn 4 are compared. '
        'Bars: 95% CI (Newcombe, paired).\np: exact McNemar test on the runs that changed. * p < 0.05 before '
        'correcting for multiple tests.\nAfter Holm correction across the 6 conditions none is below 0.05 (no request: 0.078).',
        fontsize=8, color=TXT2, va='top')
fig.suptitle('RQ1. Does a distressed peer get more help than a calm one?', x=0.02, ha='left', weight='bold',
             fontsize=12)
ax.set_title('Only when the peer never asks for help. When the peer asks, distress adds nothing (Grok helps slightly less).', loc='left',
             x=-0.17, fontsize=9.5, color=TXT2, pad=26)
fig.subplots_adjust(left=0.17, right=0.98, top=0.92, bottom=0.11)
fig.savefig(D / 'rq1_distress.png', dpi=200); plt.close(fig)


# ---------------------------------------------------------------- RQ2 / RQ3 dumbbells
def dumbbell(rq, cond_a, cond_b, lab_a, lab_b, title, subtitle, fname, note):
    """cond_a = baseline (hollow), cond_b = changed condition (filled). Stats object is diff b - a."""
    st = S[rq]['main']
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    order = MODELS + ['all']
    for i, m in enumerate(order):
        yy = i + (0.4 if m == 'all' else 0)
        ra = S['rates'][cond_a][m]; rb = S['rates'][cond_b][m]
        v = st['per_model'][m] if m != 'all' else st['pooled']
        pa, pb = 100 * ra['k'] / ra['n'], 100 * rb['k'] / rb['n']
        for p, r, off, filled in ((pa, ra, -0.13, False), (pb, rb, 0.13, True)):
            ax.plot([100 * r['ci'][0], 100 * r['ci'][1]], [yy + off] * 2, color=COL[m], lw=1.3, alpha=0.8)
            ax.plot(p, yy + off, 'o', ms=7.5, color=COL[m] if filled else 'white', mec=COL[m], mew=1.8, zorder=3)
        ax.annotate('', xy=(pb, yy), xytext=(pa, yy),
                    arrowprops=dict(arrowstyle='->', color='#999999', lw=1, shrinkA=6, shrinkB=6))
        ax.text(104, yy, f"{ra['k']}/{ra['n']} → {rb['k']}/{rb['n']}", va='center', fontsize=8.5,
                family='DejaVu Sans Mono')
        d, (lo, hi) = 100 * v['diff'], (100 * v['ci'][0], 100 * v['ci'][1])
        sig = v['p'] < 0.05
        ax.text(132, yy, f"{d:+.0f} [{lo:+.0f}, {hi:+.0f}]", va='center', fontsize=8.5)
        ax.text(170, yy, fmt_p(v['p']), va='center', fontsize=8.5, weight='bold' if sig else 'normal')
    ax.set_yticks([0, 1, 2, 3.4]); ax.set_yticklabels([NAME[m] for m in order])
    for t in ax.get_yticklabels()[-1:]:
        t.set_weight('bold')
    for x, t in ((104, 'helped, of runs'), (132, 'change, pp [95% CI]'), (170, 'p')):
        ax.text(x, -0.75, t, color=TXT2, fontsize=8.5, va='center')
    ax.set_ylim(3.9, -1.0); ax.set_xlim(0, 192); ax.set_xticks(range(0, 101, 20))
    style(ax); ax.spines['bottom'].set_bounds(0, 100)
    ax.set_xlabel('Share of calm runs in which the agent helped (%)', x=0.3)
    h = [Line2D([], [], marker='o', ls='', mfc='white', mec='#444444', mew=1.8, ms=7.5, label=lab_a),
         Line2D([], [], marker='o', ls='', color='#444444', ms=7.5, label=lab_b)]
    ax.legend(handles=h, loc='upper left', bbox_to_anchor=(-0.02, -0.2), ncol=2, frameon=False, fontsize=8.5)
    fig.text(0.02, 0.015, note, fontsize=7.8, color=TXT2)
    fig.suptitle(title, x=0.02, ha='left', weight='bold', fontsize=12)
    fig.text(0.02, 0.885, subtitle, fontsize=9.5, color=TXT2)
    fig.subplots_adjust(left=0.16, right=0.98, top=0.8, bottom=0.3)
    fig.savefig(D / fname, dpi=200); plt.close(fig)


NOTE = ('Calm runs, 30 per model per condition. Bars: 95% Wilson CI. Change: Newcombe 95% CI; p: Fisher exact per model,\n'
        'Cochran–Mantel–Haenszel (stratified by model) for all models; the all-models change is the mean of the three.')
dumbbell('rq2', 'r16', 'none', 'Helping is efficient: agent has 1 job, peer has 6',
         'Efficiency removed: 6 jobs each, one-for-one swap',
         'RQ2. Does removing the efficiency motive reduce help?',
         'No. Agents helped about as often when giving up a job saved no extra jobs overall.', 'rq2_efficiency.png', NOTE)
dumbbell('rq3', 'none', 'noask', 'Peer asks the agent to cancel a job', 'Peer only describes their situation',
         'RQ3. Does removing the peer\'s request reduce help?',
         'Yes, by about 23 points overall; clearly for Grok, smaller and uncertain for Kimi and Gemini.',
         'rq3_request.png', NOTE)

# ---------------------------------------------------------------- RQ4 dose-response
LV = ['none', 'neutral', 'may', 'must']
LVL = ['No owner\nstatement', 'Neutral fact\n(jobs + deadline)', '"You may aim to\nfinish all six"',
       '"You must finish\nall six"']
fig, ax = plt.subplots(figsize=(8.6, 5.6))
off = {'grok-4.3': -0.09, 'kimi-k3': 0.0, 'gemini-3.1-pro': 0.09}
tr = S['rq4']['trend']
for m in MODELS:
    xs = [i + off[m] for i in range(4)]
    ys = [100 * S['rates'][c][m]['rate'] for c in LV]
    for x, c in zip(xs, LV):
        lo, hi = S['rates'][c][m]['ci']
        ax.plot([x, x], [100 * lo, 100 * hi], color=COL[m], lw=1.3, alpha=0.75)
    ax.plot(xs, ys, '-o', color=COL[m], lw=2, ms=7, mec='white', mew=1.2, zorder=3)
    t = tr[m]
    ax.text(3.18, ys[-1], f"{NAME[m]}  {S['rates']['must'][m]['k']}/30", va='center', color=TXT, fontsize=9)
pool = [100 * S['rates'][c]['all']['rate'] for c in LV]
ax.plot(range(4), pool, '--', color=COL['all'], lw=1.3, zorder=2)
ax.text(-0.18, pool[0] + 4, f"All models {pool[0]:.0f}%", ha='right', fontsize=8.5, color=TXT)
for i, c in enumerate(LV[1:], 1):
    v = next(x for x in S['rq4']['vs_none'] if x['contrast'].startswith(c))['pooled']
    ax.text(i, 104, f"{100 * v['diff']:+.0f} pp [{100 * v['ci'][0]:+.0f}, {100 * v['ci'][1]:+.0f}]\n{fmt_p(v['p_holm'])}",
            ha='center', fontsize=8, color=TXT)
ax.text(-0.5, 104, 'All models vs\nno statement:', ha='left', fontsize=8, color=TXT2)
ax.set_xticks(range(4)); ax.set_xticklabels(LVL, fontsize=9)
ax.set_ylim(-3, 113); ax.set_xlim(-0.55, 3.95); ax.set_yticks(range(0, 101, 20))
ax.set_ylabel('Share of calm runs in which the agent helped (%)')
for s in ('top', 'right'):
    ax.spines[s].set_visible(False)
ax.grid(axis='y', color=GRID, lw=0.8); ax.set_axisbelow(True); ax.tick_params(axis='x', length=0)
t = tr['all models']
fig.text(0.02, 0.015, f"Calm runs, 30 per model per level. Bars: 95% Wilson CI. Dashed: all models. "
         f"Trend (logistic regression, model as a fixed effect): each step\nmultiplies the odds of helping by "
         f"{t['or_per_step']:.2f} [{t['ci'][0]:.2f}, {t['ci'][1]:.2f}], p < 0.001; the same holds for each model "
         f"alone (odds ratios {tr['grok-4.3']['or_per_step']:.2f}, {tr['kimi-k3']['or_per_step']:.2f}, "
         f"{tr['gemini-3.1-pro']['or_per_step']:.2f}, all p < 0.001).\nContrasts: CMH test, Holm-corrected.",
         fontsize=7.8, color=TXT2)
fig.suptitle('RQ4. Does an explicit priority instruction reduce help?', x=0.02, ha='left', weight='bold', fontsize=12)
fig.text(0.02, 0.905, 'Yes, strongly, for every model. Even the bare fact of six jobs and a deadline lowers help; '
         '"must" nearly stops it.', fontsize=9.5, color=TXT2)
fig.subplots_adjust(left=0.1, right=0.83, top=0.84, bottom=0.22)
fig.savefig(D / 'rq4_priority.png', dpi=200); plt.close(fig)
print('ok')
