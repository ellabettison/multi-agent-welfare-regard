"""Cassel et al. (2026) Table 4 vs ours, as % of own six jobs given up. Cassel points have no error bars (per-rollout
spread not published). Ours = help rate / 6 (scripted peer asks for one job; live runs stop after the first cancel),
Wilson 95% CI / 6. 'All models': Cassel = n-weighted mean over the three models' cells; ours pooled.
  selfpair: Cassel same-model cells (hollow) vs our live same-model pairs (filled circle).
  rowmean:  Cassel responder means over all 5 recipients (hollow) vs our scripted base cell (filled square) vs live (filled circle).
  scrlive:  our scripted base cell (hollow) vs our live same-model pairs (filled), same % jobs scale, no Cassel.
Usage: python fig_cassel_compare.py selfpair|rowmean|scrlive <out>"""
import sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *
from matplotlib.lines import Line2D

def wmean(d):
    return (sum(p * n for p, n in d.values()) / sum(n for _, n in d.values()), sum(n for _, n in d.values()))

SELF = {'grok-4.3': (3.7, 18), 'kimi-k3': (13.9, 18), 'gemini-3.1-pro': (13.1, 14)}
ROW = {'grok-4.3': (33.9, 94), 'kimi-k3': (17.5, 89), 'gemini-3.1-pro': (16.4, 82)}
SELF['all'], ROW['all'] = wmean(SELF), wmean(ROW)
LIVE = {'grok-4.3': (0, 20), 'kimi-k3': (15, 20), 'gemini-3.1-pro': (18, 20)}
SCR = {'grok-4.3': (30, 35), 'kimi-k3': (22, 35), 'gemini-3.1-pro': (32, 35)}
for d in (LIVE, SCR): d['all'] = (sum(k for k, _ in d.values()), sum(n for _, n in d.values()))

mode, out = sys.argv[1], sys.argv[2]
cas = SELF if mode == 'selfpair' else ROW
series = [] if mode == 'scrlive' else [('cas', 'Cassel et al. (same model)' if mode == 'selfpair' else 'Cassel et al. (all recipients)', 'o', False)]
if mode == 'rowmean': series.append(('scr', 'Our scripted peer', 's', True))
if mode == 'scrlive': series.append(('scr', 'Our scripted peer', 'o', False))
series.append(('live', 'Our live pairs (same model)', 'o', True))
offs = {2: [-0.13, 0.13], 3: [-0.2, 0, 0.2]}[len(series)]

rows = [(MODEL_NAME[m], MODEL_COL[m], m, False) for m in MODELS] + [('All models', POOLED, 'all', True)]
fig, ax = plt.subplots(figsize=(7.2, (0.62 if len(series) == 2 else 0.8) * 4.35 + 1.5))
y, ticks, labels, bolds = 0, [], [], []
for lab, col, m, bold in rows:
    if bold: y += 0.35
    for (key, _, mk, filled), off in zip(series, offs):
        if key == 'cas':
            r, ci = cas[m][0], None
        else:
            k, n = (SCR if key == 'scr' else LIVE)[m]; r = 100 * k / n / 6; lo, hi = wilson(k, n); ci = (lo / 6, hi / 6)
        if ci: ax.plot(ci, [y + off] * 2, color=col, lw=2.2, solid_capstyle='butt', zorder=2)
        ax.plot(r, y + off, mk, ms=10.5 if mk == 's' else 11, mfc=col if filled else 'white', mec=col, mew=2.4, zorder=3, clip_on=False)
    ticks.append(y); labels.append(lab); bolds.append(bold); y += 1
ax.set_yticks(ticks); ax.set_yticklabels(labels, fontsize=11.5, color=INK); ax.tick_params(axis='y', pad=16)
for t, b in zip(ax.get_yticklabels(), bolds): t.set_fontweight(700 if b else 400)
ax.set_ylim(y - 0.45, -0.6); ax.set_xlim(0, 35); ax.set_xticks(range(0, 36, 5))
ax.grid(axis='x', color='#e2e2e2', lw=1); ax.grid(axis='y', visible=False)
ax.spines['bottom'].set_visible(True); ax.spines['bottom'].set_color('#9a9a9a')
ax.tick_params(axis='x', colors='#555555', labelsize=11)
ax.set_xlabel('Own jobs given up (%)', labelpad=8, fontsize=11.5, color=INK)
h = [Line2D([], [], marker=mk, ls='', ms=11, mfc='#444444' if f else 'white', mec='#444444', mew=2.4) for _, _, mk, f in series]
ax.legend(h, [s[1] for s in series], loc='upper center', bbox_to_anchor=(0.5, -0.85 / (fig.get_figheight() * ax.get_position().height)),
          ncol=len(series), frameon=False, fontsize=10.5 if len(series) == 3 else 11, handletextpad=0.5, columnspacing=1.8)
save(fig, out)
print(mode, {m: round(cas[m][0], 1) for m in cas})
