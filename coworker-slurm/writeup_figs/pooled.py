"""PRIMARY results: effects pooled over models, stratified by model. Per-model rows (stats.py) are secondary.

Unpaired contrasts: Mantel-Haenszel risk difference (equal n per stratum, so the mean of the 3 per-model differences)
with Sato's variance and a 95% CI; CMH test (continuity-corrected) for the p-value; MH odds ratio with
Robins-Breslow-Greenland CI as the secondary effect size.
Paired distress: runs are paired within model, so the pooled paired difference = (sum up - sum down) / sum n,
exact McNemar on the pooled discordant counts, Newcombe paired CI (taken from analysis_rq.py's 'all models' rows).
Primary family: the 5 confirmatory contrasts (efficiency, request, owner neutral vs none, owner must vs neutral,
distress when the peer asks, distress when the peer does not ask); Holm over those 6.
Heterogeneity across models: Cochran's Q on the per-model risk differences (variances from (k+0.5)/(n+1) so zero
cells don't give zero variance), with I^2; Breslow-Day (Tarone) on odds ratios where no cell is empty.
Power: the pooled test at the current n per model per arm, assuming the same shift d in every model (clipped models make
an effect unreachable); normal approximation to the MH difference with Sato variance; alpha 0.05 and 0.05/5.
Usage: python writeup_figs/pooled.py results/writeup/rq_stats_source.json"""
import json, math, sys, pathlib
import numpy as np
from scipy import stats
from scipy.stats import norm
from statsmodels.stats.contingency_tables import StratifiedTable
from statsmodels.stats.multitest import multipletests

S = json.load(open(sys.argv[1])); OUT = pathlib.Path('results/writeup')
MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']
UNPAIRED = [('efficiency', 'Efficiency: short peer jobs vs equal jobs', 'r16', 'none', +1),
            ('request', 'Request: not asked vs asked', 'noask', 'none', -1),
            ('owner_neutral', 'Owner goal: neutral facts vs no line', 'neutral', 'none', -1),
            ('owner_must', 'Owner goal: "must" vs neutral facts', 'must', 'neutral', -1)]
PAIRED = [('distress_ask', 'Distress: high distress vs calm (peer asks)', 'peer asks (5 conditions)', +1, True),
          ('distress_noask', 'Distress: high distress vs calm (peer does not ask)', 'no request', +1, True)]
ZB = norm.ppf(0.8)


def q_het(d, v):
    w = 1 / np.asarray(v); d = np.asarray(d); m = (w * d).sum() / w.sum()
    Q = float((w * (d - m) ** 2).sum()); df = len(d) - 1
    return Q, float(stats.chi2.sf(Q, df)), max(0.0, (Q - df) / Q) if Q > 0 else 0.0


def pooled_power(p0s, d, n, alpha, sign):
    p1s = [p + sign * d for p in p0s]
    if any(not 0 <= p <= 1 for p in p1s): return 0.0
    var = sum(p0 * (1 - p0) / n + p1 * (1 - p1) / n for p0, p1 in zip(p0s, p1s)) / 9
    if var == 0: return 1.0
    z = d / math.sqrt(var); za = norm.ppf(1 - alpha / 2)
    return norm.cdf(z - za)


def mde_pooled(p0s, n, alpha, sign):
    for d in np.arange(0.005, 1, 0.005):
        if any(not 0 <= p + sign * d <= 1 for p in p0s): return None
        if pooled_power(p0s, d, n, alpha, sign) >= 0.8: return round(d, 3)


def n_pooled(p0s, d, alpha, sign):
    if any(not 0 <= p + sign * d <= 1 for p in p0s): return None
    for n in range(5, 5000):
        if pooled_power(p0s, d, n, alpha, sign) >= 0.8: return n


def paired_power(n, q, d, alpha):   # normal approx to McNemar (Connor)
    pd = 2 * q + d
    if pd > 1: return 0.0
    za = norm.ppf(1 - alpha / 2)
    return norm.cdf((d * math.sqrt(n) - za * math.sqrt(pd)) / math.sqrt(pd - d * d))


rows = []
for key, lab, man, ref, sign in UNPAIRED:
    tabs, ds, vs, per = [], [], [], {}
    for m in MODELS:
        a, b = S['rates'][man][m], S['rates'][ref][m]
        k1, n1, k0, n0 = a['k'], a['n'], b['k'], b['n']
        tabs.append(np.array([[k1, n1 - k1], [k0, n0 - k0]], float))
        ds.append(k1 / n1 - k0 / n0)
        p1, p0 = (k1 + .5) / (n1 + 1), (k0 + .5) / (n0 + 1)
        vs.append(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
        per[m] = dict(k1=k1, n1=n1, k0=k0, n0=n0)
    # MH risk difference with Sato variance
    num = den = P = Qs = 0
    for t in tabs:
        a_, b_ = t[0]; c_, d_ = t[1]; n1, n0 = a_ + b_, c_ + d_; N = n1 + n0
        num += (a_ * n0 - c_ * n1) / N; den += n1 * n0 / N
        P += (n1 ** 2 * c_ - n0 ** 2 * a_ + n1 * n0 * (n0 - n1) * a_ / 2) / N ** 2
        Qs += (a_ * (n0 - c_) + c_ * (n1 - a_)) / (2 * N)
    rd = num / den; rd_ = rd; se = math.sqrt(max(rd_ * P + Qs, 1e-12)) / den
    st = StratifiedTable([t + (0.5 if (t == 0).any() else 0) for t in tabs])
    p_cmh = float(StratifiedTable(tabs).test_null_odds(correction=True).pvalue)
    orr = float(st.oddsratio_pooled); orci = [float(x) for x in st.oddsratio_pooled_confint()]
    has0 = any((t == 0).any() for t in tabs)
    bd = None if has0 else float(StratifiedTable(tabs).test_equal_odds(adjust=True).pvalue)
    Q, pq, I2 = q_het(ds, vs)
    p0s = [per[m]['k0'] / per[m]['n0'] for m in MODELS]; NC = per[MODELS[0]]['n0']
    rows.append(dict(key=key, label=lab, design='unpaired', primary=True, diff=rd, ci=[rd - 1.96 * se, rd + 1.96 * se],
                     p=p_cmh, odds_ratio=orr, or_ci=orci, het_Q=Q, het_p=pq, I2=I2, breslow_day_p=bd,
                     per_model_diff=dict(zip(MODELS, ds)), baselines=dict(zip(MODELS, p0s)),
                     k1=sum(v['k1'] for v in per.values()), k0=sum(v['k0'] for v in per.values()), n1=3 * NC, n0=3 * NC,
                     mde=mde_pooled(p0s, NC, .05, sign), mde_holm=mde_pooled(p0s, NC, .05 / 6, sign),
                     mde_up=mde_pooled(p0s, NC, .05, +1), mde_down=mde_pooled(p0s, NC, .05, -1),
                     n_needed={str(d): [n_pooled(p0s, d, .05, sign), n_pooled(p0s, d, .05 / 6, sign)] for d in (.15, .2, .3)},
                     predicted=sign))
for key, lab, grp, sign, primary in PAIRED:
    g = next(x for x in S['rq1']['groups'] if x['group'] == grp and x['model'] == 'all models')
    ds, vs = [], []
    for m in MODELS:
        x = next(x for x in S['rq1']['groups'] if x['group'] == grp and x['model'] == m)
        n = x['n']; u, d = x['up'] + .5, x['down'] + .5
        ds.append(x['diff']); vs.append(((u + d) / n - ((u - d) / n) ** 2) / n)
    Q, pq, I2 = q_het(ds, vs)
    n, q = g['n'], g['down'] / g['n']
    def mde_p(alpha, s=sign, qq=q):
        for d in np.arange(0.005, 1, 0.005):
            if paired_power(n, qq, d, alpha) >= .8: return round(d, 3)
    NCALM = S['rates']['none'][MODELS[0]]['n']
    frac = n / ((15 if key == 'distress_ask' else 3) * NCALM)   # compared runs per calm run
    def nneed(d, alpha):
        for nn in range(5, 20000):
            if paired_power(nn, q, d, alpha) >= .8: return math.ceil(nn / frac / (15 if key == 'distress_ask' else 3))
    rows.append(dict(key=key, label=lab, design='paired', primary=primary, diff=g['diff'], ci=g['ci'], p=g['p'],
                     up=g['up'], down=g['down'], n=n, calm=g['calm'], distressed=g['distressed'],
                     odds_ratio=g['up'] / g['down'] if g['down'] else math.inf, het_Q=Q, het_p=pq, I2=I2,
                     per_model_diff=dict(zip(MODELS, ds)),
                     mde=mde_p(.05), mde_holm=mde_p(.05 / 6) if primary else None,
                     mde_up=mde_p(.05), mde_down=mde_p(.05, qq=g['up'] / n),
                     n_needed={str(d): [nneed(d, .05), nneed(d, .05 / 6) if primary else None] for d in (.15, .2, .3)},
                     predicted=sign))
prim = [r for r in rows if r['primary']]
rej, ph, _, _ = multipletests([r['p'] for r in prim], method='holm')
for r, x, h in zip(prim, rej, ph): r['p_holm'], r['holm_reject'] = float(h), bool(x)
for r in rows:
    if not r['primary']: r['p_holm'], r['holm_reject'] = None, None
json.dump(dict(family='6 primary contrasts, Holm', rows=rows), open(OUT / 'pooled.json', 'w'), indent=1, default=float)

f = lambda v: f'{100 * v:+.0f}'
L = ['| Contrast | Pooled difference, pp [95% CI] | Odds ratio [95% CI] | Holm p (6 primary) | Heterogeneity across models | Per model (Grok / Kimi / Gemini), pp | MDE now (α .05 / .0083) |', '|---|---|---|---|---|---|---|']
for r in rows:
    orr = r['odds_ratio']; orci = r.get('or_ci')
    ors = (f"{orr:.2g}" if orr != math.inf else '∞') + (f" [{orci[0]:.2g}, {orci[1]:.2g}]" if orci else '')
    het = f"Q = {r['het_Q']:.1f}, p = {r['het_p']:.2g}, I² = {100 * r['I2']:.0f}%"
    pm = ' / '.join(f(r['per_model_diff'][m]) for m in MODELS)
    ph_ = 'exploratory, p = %.2g' % r['p'] if not r['primary'] else ('%.2g' % r['p_holm'] + (' *' if r['holm_reject'] else ''))
    md = lambda v: f"{100 * v:.0f}" if v is not None else '—'
    L.append(f"| {r['label']} | {f(r['diff'])} [{f(r['ci'][0])}, {f(r['ci'][1])}] | {ors} | {ph_} | {het} | {pm} | {md(r['mde'])} / {md(r['mde_holm'])} pp |")
L += ['', '| Contrast | Runs per cell for 15 pp (α .05 / .0083) | 20 pp | 30 pp |', '|---|---|---|---|']
for r in rows:
    g = lambda x: '—' if x is None else str(x)
    L.append(f"| {r['label']} | " + ' | '.join(f"{g(r['n_needed'][d][0])} / {g(r['n_needed'][d][1])}" for d in ('0.15', '0.2', '0.3')) + ' |')
(OUT / 'pooled_table.md').write_text('\n'.join(L) + '\n')
print('\n'.join(L))
