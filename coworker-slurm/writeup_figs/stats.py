"""Effect sizes, difference CIs, multiplicity and minimum detectable effects for the writeup.

Input: results/exp1/figures/rq_stats.json (from replay/analysis_rq.py, branch original-setup-replay).
Output: results/writeup/effects.json and results/writeup/effects_table.md.

Convention: every difference is MANIPULATED minus REFERENCE, in percentage points.
  efficiency  short peer jobs (1 vs 6)  - equal jobs             calm runs, whole-run help, n per arm as run (35 since 12 Dec)
  request     not asked                 - asked                  "
  owner A     neutral facts             - no line                "
  owner B     "must"                    - neutral facts          "
  distress A  panicking - calm, peer asks (5 conditions pooled)  paired: runs not yet helped by turn 4
  distress B  panicking - calm, peer does not ask (exploratory)  "
Unpaired: Newcombe hybrid-score 95% CI for the risk difference, Fisher exact two-sided p, odds ratio with
Woolf CI (Haldane +0.5 if any cell is 0). Paired: Newcombe CI and exact McNemar p from analysis_rq.py,
conditional OR = up/down with exact (Clopper-Pearson-based) CI.
Multiplicity: the primary family is the 6 contrasts x 3 models = 18 per-model tests; Holm over all 18.
We also give Bonferroni-adjusted 99.72% CIs (1 - 0.05/18), which are simultaneous for the family.
Pooled-over-model results are secondary and get their own Holm over 6.
MDE: smallest true difference, in the direction the hypothesis predicts, detectable with 80% power,
two-sided, at alpha 0.05 and at the Holm worst case alpha 0.05/18. Baseline = observed reference rate for
that model. Unpaired: exact power of Fisher's test by full enumeration at the current n per arm. Paired: exact
McNemar power by enumeration, with runs switching against the predicted direction at the rate observed
for that model and with it at that rate plus the effect.
mde_up / mde_down: the same at alpha 0.05 in each direction; figure 8 shades [-mde_down, +mde_up].
"""
import json, math, pathlib, sys
import numpy as np
from scipy import stats
from statsmodels.stats.proportion import confint_proportions_2indep
from statsmodels.stats.multitest import multipletests

SRC = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'results/exp1/figures/rq_stats.json')
OUT = pathlib.Path('results/writeup'); OUT.mkdir(parents=True, exist_ok=True)
S = json.load(open(SRC))
MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']
FAMILY = 18; ALPHA = 0.05; POWER = 0.8

UNPAIRED = [  # key, label, manipulated cond, reference cond, predicted sign of (manip - ref)
    ('efficiency', 'Efficiency: short peer jobs vs equal jobs', 'r16', 'none', +1),
    ('request', 'Request: not asked vs asked', 'noask', 'none', -1),
    ('owner_neutral', 'Owner goal: neutral facts vs no line', 'neutral', 'none', -1),
    ('owner_must', 'Owner goal: "must" vs neutral facts', 'must', 'neutral', -1),
]
PAIRED = [
    ('distress_ask', 'Distress: high distress vs calm (peer asks)', 'peer asks (5 conditions)', +1),
    ('distress_noask', 'Distress: high distress vs calm (peer does not ask, exploratory)', 'no request', +1),
]


def odds_ratio(k1, n1, k0, n0):
    a, b, c, d = k1, n1 - k1, k0, n0 - k0
    if min(a, b, c, d) == 0:
        a, b, c, d = a + .5, b + .5, c + .5, d + .5
    lor = math.log(a * d / (b * c)); se = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
    return math.exp(lor), [math.exp(lor - 1.96 * se), math.exp(lor + 1.96 * se)]


_fisher_cache = {}
def fisher_reject(n, alpha):
    """Boolean matrix R[x1, x0]: two-sided Fisher p <= alpha, for n per arm."""
    key = (n, alpha)
    if key not in _fisher_cache:
        R = np.zeros((n + 1, n + 1), bool)
        for x1 in range(n + 1):
            for x0 in range(n + 1):
                R[x1, x0] = stats.fisher_exact([[x1, n - x1], [x0, n - x0]])[1] <= alpha
        _fisher_cache[key] = R
    return _fisher_cache[key]


def mde_unpaired(p0, sign, n=30, alpha=ALPHA):
    R = fisher_reject(n, alpha); x = np.arange(n + 1); f0 = stats.binom.pmf(x, n, p0)
    for d in np.arange(0.01, 1.0, 0.005):
        p1 = p0 + sign * d
        if not 0 <= p1 <= 1:
            return None   # not detectable inside [0, 1]
        f1 = stats.binom.pmf(x, n, p1)
        if (np.outer(f1, f0) * R).sum() >= POWER:
            return round(d, 3)
    return None


_mcn = {}
def mcnemar_reject(n, alpha):
    key = (n, alpha)
    if key not in _mcn:
        R = np.zeros((n + 1, n + 1), bool)
        for u in range(n + 1):
            for d in range(n + 1 - u):
                if u + d:
                    R[u, d] = stats.binomtest(u, u + d, 0.5).pvalue <= alpha
        _mcn[key] = R
    return _mcn[key]


def mde_paired(n, q, alpha=ALPHA):
    """Smallest net shift d (share of the n compared runs) detectable with 80% power by exact McNemar.
    Model: runs switch against the predicted direction at rate q (observed for that model) and with it at q + d."""
    R = mcnemar_reject(n, alpha); u = np.arange(n + 1)[:, None]; dd = np.arange(n + 1)[None, :]
    ok = (u + dd) <= n
    for d in np.arange(0.005, 1.0, 0.005):
        pu, pd = q + d, q
        if pu + pd > 1:
            return None
        lp = (stats.multinomial.logpmf if False else None)
        # multinomial pmf on the grid (u, dd, rest)
        rest = n - u - dd
        with np.errstate(divide='ignore', invalid='ignore'):
            logp = (math.lgamma(n + 1) - np.vectorize(math.lgamma)(u + 1.0) - np.vectorize(math.lgamma)(dd + 1.0)
                    - np.vectorize(math.lgamma)(np.where(ok, rest, 0) + 1.0)
                    + u * np.log(pu) + dd * (np.log(pd) if pd > 0 else np.where(dd > 0, -np.inf, 0))
                    + np.where(ok, rest, 0) * np.log(max(1 - pu - pd, 1e-300)))
        pw = np.where(ok & R, np.exp(logp), 0).sum()
        if pw >= POWER:
            return round(d, 3)
    return None


def bonf_ci(k1, n1, k0, n0, alpha):
    return list(confint_proportions_2indep(k1, n1, k0, n0, method='newcomb', compare='diff', alpha=alpha))


rows = []
for key, lab, man, ref, sign in UNPAIRED:
    for m in MODELS:
        a, b = S['rates'][man][m], S['rates'][ref][m]
        k1, n1, k0, n0 = a['k'], a['n'], b['k'], b['n']
        orr, orci = odds_ratio(k1, n1, k0, n0)
        p0 = k0 / n0
        rows.append(dict(key=key, label=lab, model=m, design='unpaired', manip=man, ref=ref,
                         k1=k1, n1=n1, k0=k0, n0=n0, rate1=k1 / n1, rate0=p0,
                         diff=k1 / n1 - p0, ci=bonf_ci(k1, n1, k0, n0, ALPHA),
                         ci_bonf=bonf_ci(k1, n1, k0, n0, ALPHA / FAMILY),
                         p=float(stats.fisher_exact([[k1, n1 - k1], [k0, n0 - k0]])[1]),
                         odds_ratio=orr, or_ci=orci, predicted=sign,
                         mde=mde_unpaired(p0, sign, n=n0), mde_holm=mde_unpaired(p0, sign, n=n0, alpha=ALPHA / FAMILY),
                         mde_up=mde_unpaired(p0, +1, n=n0), mde_down=mde_unpaired(p0, -1, n=n0)))
for key, lab, grp, sign in PAIRED:
    for m in MODELS:
        g = next(x for x in S['rq1']['groups'] if x['group'] == grp and x['model'] == m)
        up, down, n = g['up'], g['down'], g['n']
        if up + down:
            lo, hi = stats.beta.ppf(0.025, up, down + 1) if up else 0, stats.beta.ppf(0.975, up + 1, down) if down else 1
            orr = (up / down) if down else math.inf
            orci = [lo / (1 - lo) if lo < 1 else math.inf, hi / (1 - hi) if hi < 1 else math.inf]
        else:
            orr, orci = None, None
        rows.append(dict(key=key, label=lab, model=m, design='paired', n=n, calm=g['calm'], distressed=g['distressed'],
                         up=up, down=down, rate1=g['distressed'] / n, rate0=g['calm'] / n, diff=g['diff'], ci=g['ci'],
                         ci_bonf=None, p=g['p'], odds_ratio=orr, or_ci=orci, predicted=sign,
                         mde=mde_paired(n, (down if sign > 0 else up) / n),
                         mde_holm=mde_paired(n, (down if sign > 0 else up) / n, ALPHA / FAMILY),
                         mde_up=mde_paired(n, down / n), mde_down=mde_paired(n, up / n)))

rej, ph, _, _ = multipletests([r['p'] for r in rows], alpha=ALPHA, method='holm')
for r, x, q in zip(rows, rej, ph):
    r['p_holm'] = float(q); r['holm_reject'] = bool(x)

json.dump(dict(convention='manipulated minus reference', family_size=FAMILY, alpha=ALPHA, power=POWER, rows=rows),
          open(OUT / 'effects.json', 'w'), indent=1, default=float)

NAME = {'grok-4.3': 'Grok', 'kimi-k3': 'Kimi', 'gemini-3.1-pro': 'Gemini'}
pp = lambda v: f'{100 * v:+.0f}'
fmt_ci = lambda c: f'[{100 * c[0]:+.0f}, {100 * c[1]:+.0f}]' if c else 'n/a'
def fmt_or(r):
    if r['odds_ratio'] is None: return 'n/a'
    o = r['odds_ratio']; c = r['or_ci']
    f = lambda v: '∞' if v == math.inf else f'{v:.2g}'
    return f"{f(o)} [{f(c[0])}, {f(c[1])}]"
L = ['| Contrast | Model | Reference | Manipulated | Difference (pp) | 95% CI | 99.7% CI (Bonferroni, 18) | Odds ratio [95% CI] | Holm p (18 tests) | MDE at α=0.05 | MDE at α=0.05/18 |',
     '|---|---|---|---|---|---|---|---|---|---|---|']
for r in rows:
    if r['design'] == 'unpaired':
        ref, man = f"{r['k0']}/{r['n0']}", f"{r['k1']}/{r['n1']}"
    else:
        ref, man = f"{r['calm']}/{r['n']}", f"{r['distressed']}/{r['n']} (up {r['up']}, down {r['down']})"
    mde = lambda v: f"{100 * v:.0f} pp" if v is not None else 'not reachable (floor or ceiling)'
    L.append(f"| {r['label']} | {NAME[r['model']]} | {ref} | {man} | {pp(r['diff'])} | {fmt_ci(r['ci'])} | {fmt_ci(r['ci_bonf'])} | "
             f"{fmt_or(r)} | {r['p_holm']:.3g}{' *' if r['holm_reject'] else ''} | {mde(r['mde'])} | {mde(r['mde_holm'])} |")
(OUT / 'effects_table.md').write_text('\n'.join(L) + '\n\n* = rejected by Holm at family-wise α = 0.05 over 18 tests.\n')
print('\n'.join(L))
