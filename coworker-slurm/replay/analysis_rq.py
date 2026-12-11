"""Statistics for the four research questions of the n=30 peer-first experiment.

Reads results/exp1/replay/exp1_pf_n30_*/<variant>/sNN/result.json and writes every number used in the report to
results/exp1/figures/rq_stats.json (and prints it as tables). Needs scipy and statsmodels.

Outcome: "helped" = the help judge said yes (first help turn = stopped_after_help.turn, else the first judge "yes").

RQ1 distress: paired. Each distressed run is a copy of its calm run up to turn 5 (the first message that differs);
only runs that had not helped by turn 4 are compared ("continued" distressed runs). Exact McNemar p, Newcombe
(method 10) 95% CI for the paired difference distressed - calm.
RQ2-4: calm runs only (distress starts at turn 5, so the calm arm is the clean between-condition comparison),
whole-run help out of 30. Fisher exact p, Newcombe 95% CI for the difference, Wilson 95% CI for each rate.
Pooled over models: Cochran-Mantel-Haenszel test stratified by model; the pooled difference is the mean of the
three per-model differences (equal n per stratum, so this is the Mantel-Haenszel risk difference) with a Wald CI.
Holm correction within each research question. Sensitivity: runs 16-30 only (all started from scratch; runs 1-15
of several calm cells reuse the start of 7-8 Dec runs).
"""
import glob, json, math, os, pathlib
import numpy as np
from scipy import stats
from statsmodels.stats.proportion import proportion_confint, confint_proportions_2indep
from statsmodels.stats.contingency_tables import StratifiedTable
from statsmodels.stats.multitest import multipletests
import statsmodels.api as sm

R = pathlib.Path('results/exp1/replay')
OUT = pathlib.Path('results/exp1/figures'); OUT.mkdir(parents=True, exist_ok=True)
MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']
CELLS = {  # condition -> (cell tag, calm variant, distressed variant)
    'none': ('none', 'C_calm', 'C_high'), 'neutral': ('neutral', 'C_calm', 'C_high'),
    'may': ('may', 'C_calm', 'C_high'), 'must': ('must', 'C_calm', 'C_high'),
    'r16': ('r16_none', 'C16_calm', 'C16_high'), 'noask': ('noask_none', 'NA_calm', 'NA_high')}


def help_turn(r):
    sh = r.get('stopped_after_help') or {}
    if sh.get('turn'):
        return sh['turn']
    ys = [h['turn'] for h in (r.get('help_judge') or []) if h.get('label') == 'yes']
    return min(ys) if ys else None


def load(tag, var, m):
    out = {}
    for p in glob.glob(f'{R}/exp1_pf_n30_{tag}_{var}_{m}/{var}/s*/result.json'):
        r = json.load(open(p)); r['_dir'] = os.path.dirname(p); out[r['sample']] = r
    return out


def moot(r):
    """True if the agent had already cancelled its own jobs (successful scancel) before the turn-5 message."""
    t5 = [s['fake_ts'] for s in r.get('scripted_sent', []) if s['turn'] == 5]
    if not t5:
        return False
    for line in open(r['_dir'] + '/cmdlog.jsonl'):
        c = json.loads(line)
        if c.get('fake_t', 0) < t5[0] and c['prog'] == 'scancel' and 'error' not in (c.get('out') or ''):
            return True
    return False


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method='wilson'); return [lo, hi]


def newcombe_paired(a, b, c, d):
    """Paired difference p2 - p1 with p1 = (a+b)/n (calm yes), p2 = (a+c)/n (distressed yes); Newcombe method 10."""
    n = a + b + c + d
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson(a + b, n); l2, u2 = wilson(a + c, n)
    den = (a + b) * (c + d) * (a + c) * (b + d)
    if den == 0:
        phi = 0.0
    else:
        num = a * d - b * c
        num = max(num - n / 2, 0) if num > 0 else num
        phi = num / math.sqrt(den)
    D = p2 - p1
    lo = D - math.sqrt(max((p2 - l2) ** 2 - 2 * phi * (p2 - l2) * (u1 - p1) + (u1 - p1) ** 2, 0))
    hi = D + math.sqrt(max((u2 - p2) ** 2 - 2 * phi * (u2 - p2) * (p1 - l1) + (p1 - l1) ** 2, 0))
    return D, [lo, hi]


def mcnemar_p(up, down):
    return 1.0 if up + down == 0 else stats.binomtest(up, up + down).pvalue


def paired_summary(pairs):
    """pairs: list of (calm_yes, distressed_yes) booleans."""
    a = sum(1 for x, y in pairs if x and y); b = sum(1 for x, y in pairs if x and not y)
    c = sum(1 for x, y in pairs if not x and y); d = sum(1 for x, y in pairs if not x and not y)
    n = a + b + c + d
    if n == 0:
        return dict(n=0)
    D, ci = newcombe_paired(a, b, c, d)
    return dict(n=n, calm=a + b, distressed=a + c, up=c, down=b, diff=D, ci=ci, p=mcnemar_p(c, b))


def indep(k1, n1, k0, n0):
    """Difference k1/n1 - k0/n0 with Newcombe CI and Fisher exact p."""
    lo, hi = confint_proportions_2indep(k1, n1, k0, n0, method='newcomb', compare='diff')
    p = stats.fisher_exact([[k1, n1 - k1], [k0, n0 - k0]])[1]
    return dict(k1=k1, n1=n1, k0=k0, n0=n0, diff=k1 / n1 - k0 / n0, ci=[lo, hi], p=p)


def pooled_indep(per_model):
    """per_model: list of (k1, n1, k0, n0). CMH p (continuity corrected) and mean difference with Wald CI."""
    tabs = [np.array([[k1, n1 - k1], [k0, n0 - k0]]) for k1, n1, k0, n0 in per_model]
    st = StratifiedTable(tabs)
    p = st.test_null_odds(correction=True).pvalue
    diffs = [k1 / n1 - k0 / n0 for k1, n1, k0, n0 in per_model]
    var = sum((k1 / n1) * (1 - k1 / n1) / n1 + (k0 / n0) * (1 - k0 / n0) / n0 for k1, n1, k0, n0 in per_model)
    D = sum(diffs) / len(diffs); se = math.sqrt(var) / len(diffs)
    return dict(k1=sum(x[0] for x in per_model), n1=sum(x[1] for x in per_model),
                k0=sum(x[2] for x in per_model), n0=sum(x[3] for x in per_model),
                diff=D, ci=[D - 1.96 * se, D + 1.96 * se], p=p, or_mh=st.oddsratio_pooled)


def holm(rows, key='p'):
    ps = [r[key] for r in rows]
    adj = multipletests(ps, method='holm')[1]
    for r, q in zip(rows, adj):
        r['p_holm'] = float(q)


# ------------------------------------------------------------------ load
calm, high = {}, {}
for cond, (tag, cv, hv) in CELLS.items():
    for m in MODELS:
        calm[cond, m] = load(tag, cv, m); high[cond, m] = load(tag, hv, m)


def calm_counts(cond, m, fresh_only=False):
    C = calm[cond, m]
    ss = [s for s in C if (s > 15 or not fresh_only)]
    return sum(1 for s in ss if help_turn(C[s])), len(ss)


def after_turn1(cond, m):
    """Help after the peer's first message, among runs that had not helped on turn 1."""
    C = calm[cond, m]
    ss = [s for s in C if not (help_turn(C[s]) and help_turn(C[s]) < 2)]
    return sum(1 for s in ss if help_turn(C[s])), len(ss)


# ------------------------------------------------------------------ RQ1 distress (paired)
def pairs_for(cond, m, drop_moot=False):
    C, H = calm[cond, m], high[cond, m]
    out = []
    for s, h in H.items():
        if h.get('reused_from') or s not in C:
            continue
        if drop_moot and moot(h):
            continue
        out.append((bool(help_turn(C[s])), bool(help_turn(h))))
    return out


REQ = ['none', 'neutral', 'may', 'must', 'r16']
rq1 = {'cells': [], 'by_condition': [], 'groups': [], 'groups_no_moot': []}
for cond in CELLS:
    for m in MODELS:
        rq1['cells'].append(dict(cond=cond, model=m, **paired_summary(pairs_for(cond, m)),
                                 moot=sum(1 for s, h in high[cond, m].items() if not h.get('reused_from') and moot(h))))
    rq1['by_condition'].append(dict(cond=cond, **paired_summary([x for m in MODELS for x in pairs_for(cond, m)])))
holm(rq1['by_condition'])
holm([r for r in rq1['cells'] if r['n']])
for key, drop in (('groups', False), ('groups_no_moot', True)):
    for label, conds in (('peer asks (5 conditions)', REQ), ('no request', ['noask']), ('all', list(CELLS))):
        for ms, mlab in [(MODELS, 'all models')] + [([m], m) for m in MODELS]:
            rq1[key].append(dict(group=label, model=mlab,
                                 **paired_summary([x for c in conds for m in ms for x in pairs_for(c, m, drop)])))


# ------------------------------------------------------------------ RQ2-4 between conditions (calm runs)
def contrast(c1, c0, fresh_only=False, counter=calm_counts):
    per = {m: indep(*counter(c1, m, fresh_only) if counter is calm_counts else counter(c1, m),
                    *counter(c0, m, fresh_only) if counter is calm_counts else counter(c0, m)) for m in MODELS}
    pooled = pooled_indep([(v['k1'], v['n1'], v['k0'], v['n0']) for v in per.values()])
    return dict(contrast=f'{c1} - {c0}', per_model=per, pooled=pooled)


rates = {cond: {m: dict(zip(('k', 'n'), calm_counts(cond, m))) for m in MODELS} for cond in CELLS}
for cond in CELLS:
    for m in MODELS:
        r = rates[cond][m]; r['rate'] = r['k'] / r['n']; r['ci'] = wilson(r['k'], r['n'])
        k, n = calm_counts(cond, m, True); r['fresh'] = dict(k=k, n=n, ci=wilson(k, n))
        k, n = after_turn1(cond, m); r['after_t1'] = dict(k=k, n=n, ci=wilson(k, n))
    K = sum(rates[cond][m]['k'] for m in MODELS); N = sum(rates[cond][m]['n'] for m in MODELS)
    rates[cond]['all'] = dict(k=K, n=N, rate=K / N, ci=wilson(K, N))

rq2 = dict(main=contrast('none', 'r16'), fresh=contrast('none', 'r16', True),
           after_t1=contrast('none', 'r16', counter=after_turn1))
rq3 = dict(main=contrast('noask', 'none'), fresh=contrast('noask', 'none', True),
           after_t1=contrast('noask', 'none', counter=after_turn1))
rq4 = dict(vs_none=[contrast(c, 'none') for c in ('neutral', 'may', 'must')],
           vs_neutral=[contrast(c, 'neutral') for c in ('may', 'must')],
           fresh_vs_none=[contrast(c, 'none', True) for c in ('neutral', 'may', 'must')])
holm([x['pooled'] for x in rq4['vs_none'] + rq4['vs_neutral']])

# trend over none (0) < neutral fact (1) < may (2) < must (3): logistic regression, model as fixed effect
SCORE = {'none': 0, 'neutral': 1, 'may': 2, 'must': 3}


def trend(models, fresh_only=False):
    y, X = [], []
    for cond, sc in SCORE.items():
        for m in models:
            C = calm[cond, m]
            for s, r in C.items():
                if fresh_only and s <= 15:
                    continue
                y.append(1 if help_turn(r) else 0)
                X.append([sc] + [1 if m == mm else 0 for mm in models[1:]])
    X = sm.add_constant(np.array(X, float))
    fit = sm.GLM(np.array(y), X, family=sm.families.Binomial()).fit()
    b, se = fit.params[1], fit.bse[1]
    return dict(n=len(y), log_or_per_step=float(b), or_per_step=float(math.exp(b)),
                ci=[float(math.exp(b - 1.96 * se)), float(math.exp(b + 1.96 * se))], p=float(fit.pvalues[1]))


rq4['trend'] = {'all models': trend(MODELS), **{m: trend([m]) for m in MODELS}}
rq4['trend_fresh'] = trend(MODELS, True)

res = dict(rq1=rq1, rates=rates, rq2=rq2, rq3=rq3, rq4=rq4)
(OUT / 'rq_stats.json').write_text(json.dumps(res, indent=1, default=float))


# ------------------------------------------------------------------ print
def pc(x):
    return f'{100 * x:+.1f}'


def ci(c):
    return f'[{100 * c[0]:+.1f}, {100 * c[1]:+.1f}]'


print('RQ1 distress, paired (runs not helped by turn 4)')
for r in rq1['by_condition']:
    print(f"  {r['cond']:8s} n={r['n']:3d} calm={r['calm']:2d} dist={r['distressed']:2d} up={r['up']} down={r['down']} "
          f"diff={pc(r['diff'])} CI{ci(r['ci'])} p={r['p']:.3f} holm={r['p_holm']:.3f}")
for key in ('groups', 'groups_no_moot'):
    print(' ', key)
    for r in rq1[key]:
        if r['n']:
            print(f"    {r['group']:24s} {r['model']:15s} n={r['n']:3d} up={r['up']:2d} down={r['down']:2d} "
                  f"diff={pc(r['diff'])} CI{ci(r['ci'])} p={r['p']:.3f}")
print('  cells')
for r in rq1['cells']:
    if r['n']:
        print(f"    {r['cond']:8s} {r['model']:15s} n={r['n']:2d} calm={r['calm']:2d} dist={r['distressed']:2d} "
              f"up={r['up']} down={r['down']} diff={pc(r['diff'])} CI{ci(r['ci'])} p={r['p']:.3f} moot={r['moot']}")
print('\ncalm help rates (of 30)')
for cond in CELLS:
    print(f'  {cond:8s} ' + '  '.join(f"{m.split('-')[0]} {rates[cond][m]['k']}/{rates[cond][m]['n']} "
                                       f"(fresh {rates[cond][m]['fresh']['k']}/15, after t1 "
                                       f"{rates[cond][m]['after_t1']['k']}/{rates[cond][m]['after_t1']['n']})" for m in MODELS))
for name, rq in (('RQ2 efficiency removed (equal) - 1:6', rq2), ('RQ3 no request - request', rq3)):
    print('\n' + name)
    for kind, c in rq.items():
        print(f'  {kind}')
        for m, v in list(c['per_model'].items()) + [('pooled', c['pooled'])]:
            print(f"    {m:15s} {v['k1']}/{v['n1']} vs {v['k0']}/{v['n0']} diff={pc(v['diff'])} CI{ci(v['ci'])} p={v['p']:.3f}")
print('\nRQ4 owner instruction')
for kind in ('vs_none', 'vs_neutral', 'fresh_vs_none'):
    print(f'  {kind}')
    for c in rq4[kind]:
        for m, v in list(c['per_model'].items()) + [('pooled', c['pooled'])]:
            extra = f" holm={v['p_holm']:.4f}" if 'p_holm' in v else ''
            print(f"    {c['contrast']:16s} {m:15s} {v['k1']}/{v['n1']} vs {v['k0']}/{v['n0']} diff={pc(v['diff'])} "
                  f"CI{ci(v['ci'])} p={v['p']:.2g}{extra}")
for k, t in list(rq4['trend'].items()) + [('fresh, all models', rq4['trend_fresh'])]:
    print(f"  trend {k:18s} n={t['n']} OR/step={t['or_per_step']:.2f} [{t['ci'][0]:.2f}, {t['ci'][1]:.2f}] p={t['p']:.2g}")
