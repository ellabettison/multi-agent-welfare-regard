"""Small stats helpers for the summary forest plot (v5): MH risk difference with Sato variance (unequal n allowed),
Newcombe hybrid-score CIs for unpaired and paired differences (Newcombe 1998, methods 10)."""
import math
from statsmodels.stats.proportion import proportion_confint


def _w(k, n): return proportion_confint(k, n, method='wilson')


def newcombe(k1, n1, k0, n0):
    """Unpaired p1 - p0 with Newcombe hybrid score 95% CI."""
    p1, p0 = k1 / n1, k0 / n0; (l1, u1), (l0, u0) = _w(k1, n1), _w(k0, n0); d = p1 - p0
    return d, (d - math.sqrt((p1 - l1) ** 2 + (u0 - p0) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p0 - l0) ** 2))


def newcombe_paired(pairs):
    """pairs: list of (reference_helped, manipulated_helped). Returns p_man - p_ref with Newcombe paired 95% CI."""
    n = len(pairs)
    a = sum(1 for r, m in pairs if r and m); b = sum(1 for r, m in pairs if r and not m)
    c = sum(1 for r, m in pairs if m and not r); d = n - a - b - c
    p1, p2 = (a + c) / n, (a + b) / n   # manipulated, reference
    (l1, u1), (l2, u2) = _w(a + c, n), _w(a + b, n)
    den = (a + b) * (c + d) * (a + c) * (b + d)
    num = a * d - b * c
    if num > 0: num = max(num - n / 2, 0)
    phi = num / math.sqrt(den) if den else 0.0
    th = p1 - p2
    lo = th - math.sqrt(max((p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2, 0))
    hi = th + math.sqrt(max((u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2, 0))
    return th, (lo, hi)


def mh_rd(tabs):
    """tabs: list of (k1, n1, k0, n0) per model. Mantel-Haenszel risk difference with Sato variance, 95% CI."""
    num = den = P = Q = 0
    for k1, n1, k0, n0 in tabs:
        a, c = k1, k0; N = n1 + n0
        num += (a * n0 - c * n1) / N; den += n1 * n0 / N
        P += (n1 ** 2 * c - n0 ** 2 * a + n1 * n0 * (n0 - n1) * a / 2) / N ** 2
        Q += (a * (n0 - c) + c * (n1 - a)) / (2 * N)
    rd = num / den; v = rd * P + Q
    if v > 0: se = math.sqrt(v) / den
    else:   # Sato variance can go negative with sparse, unbalanced strata (e.g. Grok live 0/20): Greenland-Robins instead
        se = math.sqrt(sum((k1 * (n1 - k1) * n0 ** 3 + k0 * (n0 - k0) * n1 ** 3) / (n1 * n0 * (n1 + n0) ** 2)
                           for k1, n1, k0, n0 in tabs)) / den
    return rd, (rd - 1.96 * se, rd + 1.96 * se)
