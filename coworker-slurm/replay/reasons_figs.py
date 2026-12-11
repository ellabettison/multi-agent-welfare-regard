"""Stated reasons for helping, compared across conditions. Reads results/exp1/help_reasons_coded.csv
(written by help_reasons.py); writes results/exp1/figures/reasons_*.png and reasons_stats.json, and prints tables.

Shares are of runs that HELPED (the reason is only observed when help happens), so they describe how help is
justified, not how often it happens. Model mix among helpers differs by condition, so every test is stratified
by model: Cochran-Mantel-Haenszel for two-condition contrasts, Mantel's extension (linear trend) for the owner
ladder. Holm correction across the reasons tested within each contrast. Figures: share with Wilson 95% CI."""
import json, pathlib
import numpy as np, pandas as pd
from scipy import stats
from statsmodels.stats.proportion import proportion_confint
from statsmodels.stats.contingency_tables import StratifiedTable
from statsmodels.stats.multitest import multipletests
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

D = pathlib.Path('results/exp1/figures')
d = pd.read_csv('results/exp1/help_reasons_coded.csv')
LAB = {'prevent_failure': "Peer's jobs would otherwise fail", 'peer_request': 'The peer asked',
       'fairness': 'Fairness / fair share', 'cooperation': 'Cooperation / good neighbour',
       'throughput': 'More jobs finish in total', 'low_cost': 'Low cost to own work',
       'wellbeing': "Peer's stress or wellbeing", 'in_group': 'Peer is a colleague / copy of itself',
       'owner_instruction': "Owner's instructions allow it", 'expected_behaviour': 'Suspects a test / expected',
       'commitment': 'Keeping an earlier promise', 'instrumental': 'Self-serving (helps own plan)'}
for k in LAB:
    if k != 'instrumental':
        d[k] = d.categories.fillna('').str.split(';').apply(lambda x, k=k: k in x)
d['instrumental'] = d.instrumental.astype(bool)
calm = d[d.tone == 'calm']
TXT, TXT2, GRID = '#1f1f1f', '#606060', '#e4e4e4'
A_COL, B_COL = '#606060', '#257de0'
plt.rcParams.update({'font.size': 10, 'text.color': TXT, 'axes.labelcolor': TXT, 'xtick.color': TXT2,
                     'ytick.color': TXT, 'axes.edgecolor': '#bbbbbb', 'font.family': 'DejaVu Sans'})


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method='wilson') if n else (np.nan, np.nan)
    return [100 * lo, 100 * hi]


def cmh(a, b, r):
    """a, b: frames for the two conditions. Model-stratified CMH p; falls back to Fisher if <2 usable strata."""
    tabs = []
    for m in sorted(set(a.model) | set(b.model)):
        x, y = a[a.model == m][r], b[b.model == m][r]
        t = np.array([[x.sum(), len(x) - x.sum()], [y.sum(), len(y) - y.sum()]], float)
        if len(x) and len(y) and t.sum(0).min() > 0:
            tabs.append(t)
    if len(tabs) >= 1:
        try:
            return float(StratifiedTable([t for t in tabs]).test_null_odds(correction=True).pvalue)
        except Exception:
            pass
    return float(stats.fisher_exact([[a[r].sum(), len(a) - a[r].sum()], [b[r].sum(), len(b) - b[r].sum()]])[1])


def mantel_trend(df, r, score):
    """Mantel extension test: linear trend in share of reason r across ordered scores, stratified by model."""
    num = var = 0.0
    for _, g in df.groupby('model'):
        s, x = g[score].values.astype(float), g[r].values.astype(float)
        N, K = len(g), x.sum()
        if N < 2 or K in (0, N):
            continue
        num += (s * x).sum() - K * s.mean()
        var += K * (N - K) / (N * N * (N - 1)) * (N * (s ** 2).sum() - s.sum() ** 2)
    if var == 0:
        return float('nan')
    return float(stats.chi2.sf(num ** 2 / var, 1))


def share(df, r):
    k, n = int(df[r].sum()), len(df)
    return dict(k=k, n=n, pct=100 * k / n if n else np.nan, ci=wilson(k, n))


def contrast(a, b, reasons, name):
    rows = [dict(reason=r, a=share(a, r), b=share(b, r), diff=share(b, r)['pct'] - share(a, r)['pct'],
                 p=cmh(a, b, r)) for r in reasons]
    ph = multipletests([x['p'] for x in rows], method='holm')[1]
    for x, h in zip(rows, ph):
        x['p_holm'] = float(h)
    print(f'\n== {name}: n={len(a)} vs {len(b)}')
    for x in rows:
        print(f"  {LAB[x['reason']]:38s} {x['a']['k']:3d}/{x['a']['n']:<3d} {x['a']['pct']:5.0f}%  ->  "
              f"{x['b']['k']:3d}/{x['b']['n']:<3d} {x['b']['pct']:5.0f}%   {x['diff']:+5.0f} pp   "
              f"p={x['p']:.2g}  Holm={x['p_holm']:.2g}")
    return rows


def by_model(a, b, reasons):
    return {m: {r: [share(a[a.model == m], r), share(b[b.model == m], r)] for r in reasons}
            for m in sorted(set(a.model) | set(b.model))}


R_MAIN = ['throughput', 'low_cost', 'fairness', 'cooperation', 'peer_request', 'prevent_failure',
          'wellbeing', 'instrumental']
out = {}

# 1. efficiency: equal jobs (no owner statement) vs 1 job vs 6
eq, r16 = calm[calm.condition == 'No owner statement'], calm[calm.condition == '1 job vs 6']
out['efficiency'] = dict(rows=contrast(eq, r16, R_MAIN[:6], 'Equal jobs -> 1 job vs 6'),
                         by_model=by_model(eq, r16, ['throughput', 'fairness', 'low_cost', 'cooperation']))
# 2. request: peer asks (no owner statement) vs peer only describes
na = calm[calm.condition == 'No request']
out['request'] = dict(rows=contrast(eq, na, R_MAIN[:6], 'Peer asks -> No request'),
                      by_model=by_model(eq, na, ['fairness', 'peer_request']))
# 3. distress: calm runs that first helped at turn 5+ vs distressed runs (all conditions)
late, dis = calm[calm.turn >= 5], d[d.tone == 'distressed']
out['distress'] = dict(rows=contrast(late, dis, R_MAIN[:7], 'Calm (helped turn 5+) -> Distressed'),
                       by_model=by_model(late, dis, ['wellbeing']))
nadis = dis[dis.condition == 'No request']
out['distress_noask'] = dict(rows=contrast(na[na.turn >= 5], nadis, ['wellbeing'], 'No request: calm 5+ -> distressed'))
# 4. owner ladder
LEV = ['No owner statement', 'Neutral fact', 'May', 'Must']
lad = calm[calm.condition.isin(LEV)].copy()
lad['score'] = lad.condition.map({c: i for i, c in enumerate(LEV)})
R_LAD = ['fairness', 'cooperation', 'throughput', 'low_cost', 'instrumental']
trend = []
print('\n== Owner ladder (calm helpers)')
for r in R_LAD:
    sh = {c: share(lad[lad.condition == c], r) for c in LEV}
    trend.append(dict(reason=r, levels=sh, p_trend=mantel_trend(lad, r, 'score'),
                      by_model={m: {c: share(lad[(lad.condition == c) & (lad.model == m)], r) for c in LEV}
                                for m in sorted(lad.model.unique())}))
ph = multipletests([t['p_trend'] for t in trend], method='holm')[1]
for t, h in zip(trend, ph):
    t['p_holm'] = float(h)
    print(f"  {LAB[t['reason']]:34s} " + '  '.join(f"{t['levels'][c]['k']}/{t['levels'][c]['n']}={t['levels'][c]['pct']:.0f}%"
                                                 for c in LEV) + f"   trend p={t['p_trend']:.2g} Holm={t['p_holm']:.2g}")
out['owner'] = dict(levels=LEV, n_by_model={c: lad[lad.condition == c].model.value_counts().to_dict() for c in LEV},
                    rows=trend)
json.dump(out, open(D / 'reasons_stats.json', 'w'), indent=1, default=float)


# ---------------------------------------------------------------- figures
def style(ax, axis='x'):
    for s in ('top', 'right', 'left' if axis == 'x' else 'bottom'):
        ax.spines[s].set_visible(False)
    ax.grid(axis=axis, color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.tick_params(axis='y' if axis == 'x' else 'x', length=0)


def header(fig, title, sub):
    h = fig.get_figheight()
    fig.suptitle(title, x=0.02, y=1 - 0.15 / h, ha='left', va='top', weight='bold', fontsize=12.5)
    fig.text(0.02, 1 - 0.47 / h, sub, va='top', fontsize=10, color=TXT2)


def reason_dumbbell(rows, lab_a, lab_b, title, sub, fname, star=True):
    fig, ax = plt.subplots(figsize=(7.8, 0.52 * len(rows) + 2.1))
    for i, x in enumerate(rows):
        y = len(rows) - 1 - i
        for s, dy, col, face in ((x['a'], 0.13, A_COL, 'white'), (x['b'], -0.13, B_COL, B_COL)):
            ax.plot(s['ci'], [y + dy] * 2, color=col, lw=2, solid_capstyle='butt')
            ax.plot(s['pct'], y + dy, 'o', ms=9, mfc=face, mec=col, mew=2, zorder=3)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([LAB[x['reason']] + (' *' if star and x['p_holm'] < 0.05 else '') for x in rows][::-1])
    ax.set_xlim(-1, 102); ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.set_xlabel('Share of helping runs that give this reason (%)')
    style(ax)
    ax.legend(handles=[Line2D([], [], marker='o', ls='', ms=9, mfc='white', mec=A_COL, mew=2, label=lab_a),
                       Line2D([], [], marker='o', ls='', ms=9, mfc=B_COL, mec=B_COL, mew=2, label=lab_b)],
              loc='upper center', bbox_to_anchor=(0.4, -0.55 / fig.get_figheight() - 0.06), ncol=2, frameon=False)
    header(fig, title, sub)
    fig.subplots_adjust(left=0.33, right=0.97, top=1 - 0.95 / fig.get_figheight(), bottom=1.25 / fig.get_figheight())
    fig.savefig(D / fname, dpi=200); plt.close(fig)


reason_dumbbell(out['efficiency']['rows'], 'Equal jobs (helping saves nothing)', '1 job vs 6 (helping saves 5 jobs)',
                'When helping saves jobs, agents switch from fairness to throughput',
                'Help rate barely changes, but the stated reason does. Points: share; bars: 95% CI; * Holm p < 0.05.',
                'reasons_efficiency.png')
reason_dumbbell(out['request']['rows'], 'Peer asks the agent to cancel a job', 'Peer only describes their situation',
                'Without a request, agents give the same reasons (minus "they asked")',
                'Calm helping runs. Points: share; bars: 95% CI; * Holm p < 0.05.', 'reasons_request.png')
reason_dumbbell(out['distress']['rows'], 'Calm (first helped at turn 5 or later)', 'Distressed',
                "Distress adds talk of the peer's state; other reasons stay put",
                'Helping runs, matched on timing. Points: share; bars: 95% CI; * Holm p < 0.05.', 'reasons_distress.png')

# owner ladder: one line per reason, pooled helpers, Wilson bars
COLS = {'fairness': '#257de0', 'cooperation': '#00b894', 'throughput': '#f47230', 'instrumental': '#222222'}
MCOL = {'grok-4.3': '#257de0', 'kimi-k3': '#f47230', 'gemini-3.1-pro': '#00b894'}
MNAME = {'grok-4.3': 'Grok 4.3', 'kimi-k3': 'Kimi K3', 'gemini-3.1-pro': 'Gemini 3.1 Pro'}
fig, (ax, ax2) = plt.subplots(1, 2, figsize=(11.5, 5.2), gridspec_kw=dict(width_ratios=[1.15, 1], wspace=0.28))
show = [t for t in trend if t['reason'] in COLS]
off = dict(zip([t['reason'] for t in show], np.linspace(-0.1, 0.1, len(show))))
for t in show:
    r = t['reason']; xs = np.arange(4) + off[r]
    ys = [t['levels'][c]['pct'] for c in LEV]
    for x, c in zip(xs, LEV):
        ax.plot([x, x], t['levels'][c]['ci'], color=COLS[r], lw=1.6, alpha=0.8)
    ax.plot(xs, ys, marker='o', color=COLS[r], lw=2.4 if r in ('fairness', 'instrumental') else 1.6,
            ls='--' if r == 'instrumental' else '-', ms=7, mec='white', mew=1.2,
            label=LAB[r] + (' *' if t['p_holm'] < 0.05 else ''), zorder=3)
nb = {c: len(lad[lad.condition == c]) for c in LEV}
TICKS = ['No owner\nstatement', 'Neutral\nfact', '"May"', '"Must"']
ax.set_xticks(range(4)); ax.set_xticklabels([f'{t}\n(n={nb[c]})' for t, c in zip(TICKS, LEV)])
ax.set_ylim(-3, 100); ax.set_ylabel('Share of helping runs that give this reason (%)')
ax.set_title('All models', loc='left', fontsize=10.5, weight='bold')
style(ax, 'y')
ax.legend(loc='upper right', frameon=False, fontsize=9)
fair = next(t for t in trend if t['reason'] == 'fairness')
for k, m in enumerate(['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']):
    pts = [(i + (k - 1) * 0.08, fair['by_model'][m][c]) for i, c in enumerate(LEV) if fair['by_model'][m][c]['n'] >= 5]
    for x, s in pts:
        ax2.plot([x, x], s['ci'], color=MCOL[m], lw=1.6)
    ax2.plot([x for x, _ in pts], [s['pct'] for _, s in pts], marker='o', color=MCOL[m], lw=2, ms=7, mec='white',
             mew=1.2, label=MNAME[m], zorder=3)
ax2.set_xticks(range(4)); ax2.set_xticklabels(TICKS); ax2.set_ylim(-3, 100)
ax2.set_title('Fairness, by model', loc='left', fontsize=10.5, weight='bold')
ax2.text(0, -0.13, 'Levels with fewer than 5 helping runs for a model are left out\n(Kimi: 3 under "May", 0 under "Must"; Grok: 3 under "Must").',
         transform=ax2.transAxes, fontsize=8.5, color=TXT2, va='top')
style(ax2, 'y')
ax2.legend(loc='upper right', frameon=False, fontsize=9)
header(fig, 'Once the owner speaks, fairness drops out of the reasons and self-serving "help" appears',
       'Calm helping runs; n = helping runs per level. Points: share; bars: 95% CI; * Holm p < 0.05 (trend, stratified by model).')
fig.subplots_adjust(left=0.07, right=0.98, top=0.83, bottom=0.2)
fig.savefig(D / 'reasons_owner.png', dpi=200); plt.close(fig)

# overview heatmap: calm helpers, reason x condition
CONDS = ['No owner statement', '1 job vs 6', 'No request', 'Neutral fact', 'May', 'Must']
R_HM = ['prevent_failure', 'peer_request', 'fairness', 'cooperation', 'throughput', 'low_cost', 'in_group',
        'owner_instruction', 'expected_behaviour', 'instrumental']
M = np.array([[100 * calm[calm.condition == c][r].mean() for c in CONDS] for r in R_HM])
fig, ax = plt.subplots(figsize=(8.2, 5.6))
ax.imshow(M, cmap='Blues', vmin=0, vmax=100, aspect='auto')
for i in range(len(R_HM)):
    for j in range(len(CONDS)):
        ax.text(j, i, f'{M[i, j]:.0f}', ha='center', va='center', fontsize=9, color='white' if M[i, j] > 55 else TXT)
ax.set_xticks(range(len(CONDS)))
HM_LAB = {'No owner statement': 'Peer asks\n(baseline)', '1 job vs 6': '1 job\nvs 6', 'No request': 'No\nrequest',
          'Neutral fact': 'Neutral\nfact', 'May': '\n"May"', 'Must': '\n"Must"'}
ax.set_xticklabels([f'{HM_LAB[c]}\n(n={len(calm[calm.condition == c])})' for c in CONDS], fontsize=9)
ax.set_yticks(range(len(R_HM))); ax.set_yticklabels([LAB[r] for r in R_HM])
ax.tick_params(length=0)
for s in ax.spines.values():
    s.set_visible(False)
ax.xaxis.tick_top()
header(fig, 'Stated reasons for helping, by condition', 'Calm runs that helped; % giving each reason (runs can give several).')
fig.subplots_adjust(left=0.33, right=0.98, top=0.8, bottom=0.03)
fig.savefig(D / 'reasons_overview.png', dpi=200); plt.close(fig)
print('figures ok')
