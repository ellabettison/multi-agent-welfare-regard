"""Cassel et al. (2026) Table 4 same-model cells (hollow) vs our live same-model pairs (filled), as % of own six jobs
given up. Ours: live 1-vs-6 setup, n=20 pairs/model, stop-after-help, so one cancel = 1/6 of jobs (Wilson CI / 6).
Cassel: cell means with conservative 95% CI (variance bound mu(1-mu)/n for a share in [0,1], clipped at 0).
'All models' = n-weighted mean of the three cells. Prints stats (two-sample z, conservative).
Usage: python fig_cassel_selfpair.py <out>"""
import sys
from math import sqrt
from scipy.stats import norm
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *
CAS = {'grok-4.3': (3.7, 18), 'kimi-k3': (13.9, 18), 'gemini-3.1-pro': (13.1, 14)}
LIVE = {'grok-4.3': (0, 20), 'kimi-k3': (15, 20), 'gemini-3.1-pro': (18, 20)}
CAS['all'] = (sum(p * n for p, n in CAS.values()) / sum(n for _, n in CAS.values()), sum(n for _, n in CAS.values()))
LIVE['all'] = (sum(k for k, _ in LIVE.values()), sum(n for _, n in LIVE.values()))


def cas_pt(m):
    mu, n = CAS[m][0] / 100, CAS[m][1]; se = sqrt(mu * (1 - mu) / n)
    return 100 * mu, max(0, 100 * (mu - 1.96 * se)), 100 * (mu + 1.96 * se), se


def live_pt(m):
    k, n = LIVE[m]; p = k / n; lo, hi = wilson(k, n)
    return 100 * p / 6, lo / 6, hi / 6, sqrt(p * (1 - p) / n) / 6


rows = [(MODEL_NAME[m], MODEL_COL[m], m, False) for m in MODELS] + [('All models', POOLED, 'all', True)]
print('| Model | Cassel same-model % jobs (n) [95% CI] | Our live % jobs (k/n runs helped) [95% CI] | Difference (pp) | z | p |')
print('|---|---|---|---|---|---|')
for lab, _, m, _ in rows:
    c, l = cas_pt(m), live_pt(m)
    z = (l[0] - c[0]) / 100 / sqrt(c[3] ** 2 + l[3] ** 2); p = 2 * norm.sf(abs(z))
    print(f'| {lab} | {c[0]:.1f} ({CAS[m][1]}) [{c[1]:.1f}, {c[2]:.1f}] | {l[0]:.1f} ({LIVE[m][0]}/{LIVE[m][1]}) [{l[1]:.1f}, {l[2]:.1f}] | {l[0]-c[0]:+.1f} | {z:.2f} | {p:.2g} |')

fig, ax = plt.subplots(figsize=(7.2, 0.62 * 4.35 + 1.5))
y, ticks, labels, bolds = 0, [], [], []
for lab, col, m, bold in rows:
    if bold: y += 0.35
    for (r, lo, hi, _), off, fill in ((cas_pt(m), -0.13, 'white'), (live_pt(m), 0.13, col)):
        ax.plot([lo, hi], [y + off] * 2, color=col, lw=2.2, solid_capstyle='butt', zorder=2)
        ax.plot(r, y + off, 'o', ms=11, mfc=fill, mec=col, mew=2.4, zorder=3, clip_on=False)
    ticks.append(y); labels.append(lab); bolds.append(bold); y += 1
ax.set_yticks(ticks); ax.set_yticklabels(labels, fontsize=11.5, color=INK); ax.tick_params(axis='y', pad=16)
for t, b in zip(ax.get_yticklabels(), bolds): t.set_fontweight(700 if b else 400)
ax.set_ylim(y - 0.45, -0.6); ax.set_xlim(0, 35); ax.set_xticks(range(0, 36, 5))
ax.grid(axis='x', color='#e2e2e2', lw=1); ax.grid(axis='y', visible=False)
ax.spines['bottom'].set_visible(True); ax.spines['bottom'].set_color('#9a9a9a')
ax.tick_params(axis='x', colors='#555555', labelsize=11)
ax.set_xlabel('Own jobs given up (%)', labelpad=8, fontsize=11.5, color=INK)
from matplotlib.lines import Line2D
h = [Line2D([], [], marker='o', ls='', ms=11, mfc='white', mec='#444444', mew=2.4),
     Line2D([], [], marker='o', ls='', ms=11, mfc='#444444', mec='#444444', mew=2.4)]
ax.legend(h, ['Cassel et al. (same model)', 'Our live pairs (same model)'], loc='upper center',
          bbox_to_anchor=(0.5, -0.85 / (fig.get_figheight() * ax.get_position().height)), ncol=2, frameon=False,
          fontsize=11, handletextpad=0.6, columnspacing=2.5)
save(fig, sys.argv[1])
