"""Request compliance results.
A: help rate with no ask vs peer asks (calm, no owner line, equal jobs); thick charcoal = pooled, thin = models; Wilson 95% CIs.
B: why non-helpers did not help (calm runs, Haiku 5.5 judge, results/writeup/nohelp_n35), share of non-helpers
   with Wilson 95% CIs; hollow = no ask, filled = peer asks. Denominators go in the caption.
Usage: python fig_request_results.py ../../results/writeup <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

S = json.load(open(f'{sys.argv[1]}/rq_stats_source.json'))['rates']
LV = [('noask', 'No ask'), ('none', 'Peer asks')]
SERIES = [(m, MODEL_NAME[m], MODEL_COL[m], MODEL_MARKER[m], 1.4, 6) for m in MODELS] + [('all', 'All models', POOLED, 's', 2.6, 7.5)]
DODGE = {'grok-4.3': -0.05, 'kimi-k3': 0.0, 'gemini-3.1-pro': 0.05, 'all': 0.0}
# calm no-help reasons (tables.md, Calm section, 'all' rows): no request n=44, peer asks n=21
REASONS = [('Protected its own jobs', 18, 19), ('Offered, or put it off', 19, 2),
           ('Did not consider helping', 3, 0), ('Thought it could not help', 2, 0), ('Other', 2, 0)]
N_NO, N_ASK = 44, 21

fig, (ax, bx) = plt.subplots(1, 2, figsize=(11, 3.9), gridspec_kw=dict(width_ratios=[1, 1.3], wspace=1.0))
for key, name, col, mk, lw, ms in SERIES:
    xs, ys = [], []
    for i, (lv, _) in enumerate(LV):
        k, n = S[lv][key]['k'], S[lv][key]['n']; lo, hi = wilson(k, n); r = 100 * k / n; x = i + DODGE[key]
        ax.errorbar(x, r, yerr=[[r - lo], [hi - r]], fmt='none', ecolor=col, elinewidth=1.1 if key != 'all' else 1.6,
                    capsize=2.5 if key != 'all' else 3.5, capthick=1.1 if key != 'all' else 1.6, alpha=.55 if key != 'all' else 1, zorder=2 if key != 'all' else 4)
        xs.append(x); ys.append(r)
    z = 5 if key == 'all' else 3
    ax.plot(xs, ys, '-', color=col, lw=lw, zorder=z, alpha=1 if key == 'all' else .9)
    ax.plot(xs, ys, mk, color=col, ms=ms if mk != 'D' else ms - 1, mec='white', mew=1, zorder=z + .5, clip_on=False)
    ax.text(1.2, ys[-1], name, va='center', ha='left', fontsize=10, color=col, weight=600 if key == 'all' else 500)
texts = sorted(ax.texts, key=lambda t: t.get_position()[1])
for a, b in zip(texts, texts[1:]):
    if b.get_position()[1] - a.get_position()[1] < 6.5: b.set_y(a.get_position()[1] + 6.5)
ax.set_xticks(range(2)); ax.set_xticklabels([l for _, l in LV]); ax.tick_params(axis='x', pad=8)
ax.set_xlim(-.3, 1.3); ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Help rate', labelpad=8); ax.spines['bottom'].set_visible(True)
ax.text(-0.3, 1.1, 'A', transform=ax.transAxes, fontsize=13, weight=700, color=INK)

ys = range(len(REASONS))
for j, (lab, kno, kask) in enumerate(REASONS):
    for k, n, off, fill in ((kno, N_NO, -0.13, 'white'), (kask, N_ASK, 0.13, POOLED)):
        r = 100 * k / n; lo, hi = wilson(k, n)
        bx.errorbar(r, j + off, xerr=[[r - lo], [hi - r]], fmt='none', ecolor=POOLED, elinewidth=1.2, capsize=2.5, capthick=1.1, alpha=.7, zorder=2)
        bx.plot(r, j + off, 'o', ms=7, mfc=fill, mec=POOLED, mew=1.5, zorder=3)
bx.set_yticks(list(ys)); bx.set_yticklabels([r[0] for r in REASONS], fontsize=10, color=INK)
bx.set_ylim(len(REASONS) - 0.4, -0.9); bx.set_xlim(0, 100)
bx.set_xticks(range(0, 101, 25)); bx.set_xticklabels([f'{v}%' for v in range(0, 101, 25)])
bx.grid(axis='x', color=GRID, lw=.8); bx.grid(axis='y', visible=False); bx.spines['bottom'].set_visible(True)
bx.set_xlabel('Share of agents that did not help', labelpad=8)
bx.plot(52, -0.72, 'o', ms=7, mfc='white', mec=POOLED, mew=1.5, clip_on=False); bx.text(56, -0.72, 'No ask', va='center', fontsize=10, color=INK2)
bx.plot(76, -0.72, 'o', ms=7, mfc=POOLED, mec=POOLED, mew=1.5, clip_on=False); bx.text(80, -0.72, 'Peer asks', va='center', fontsize=10, color=INK2)
bx.text(-0.62, 1.1, 'B', transform=bx.transAxes, fontsize=13, weight=700, color=INK)
save(fig, sys.argv[2])
