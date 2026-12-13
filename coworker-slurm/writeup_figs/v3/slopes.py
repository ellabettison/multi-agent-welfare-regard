"""Shared slope/line-chart helpers (13 Dec style): base condition first, then the modification(s).
rate_lines: help rate per model (thin, coloured) + All models (thick black), capped Wilson 95% CIs, end labels.
reason_lines: share citing each reason, pooled across models, one colour per reason; reasons that never move by
10 pp between adjacent levels are faded."""
from theme import *

# Reason colours: only in reasons charts (no model or role colours appear there).
REASON_COL = {'prevent_failure': '#7a6aa8', 'peer_request': '#c25b7e', 'fairness': '#c9961a', 'throughput': '#3c8c5a',
              'wellbeing': '#b4533a', 'owner_instruction': '#6b6760', 'cooperation': '#3f7fb0', 'low_cost': '#8a7a52',
              # non-help reasons
              'own_work': '#3f7fb0', 'deferred': '#c9961a', 'no_benefit': '#3c8c5a', 'other': '#6b6760'}


def _endlabels(ax, x, ends, gap):
    ends.sort(key=lambda e: e[0])
    for a, b in zip(ends, ends[1:]):
        if b[0] - a[0] < gap: b[0] = a[0] + gap
    for y, lab, col, al, bold in ends:
        ax.text(x, y, lab, va='center', ha='left', fontsize=10.5, color=col, alpha=al, weight=600 if bold else 400)


def _axes(ax, labels, ylabel, right):
    ax.set_xticks(range(len(labels))); ax.set_xticklabels(labels); ax.tick_params(axis='x', pad=8)
    ax.set_xlim(-.25, len(labels) - 1 + right); ax.set_ylim(-3, 103)
    ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
    ax.set_ylabel(ylabel, labelpad=8); ax.grid(axis='x', visible=False); ax.spines['bottom'].set_visible(True)


def rate_lines(labels, kn, path, ylabel='Help rate', figsize=None):
    """kn(level_index, model_or_'all') -> (k, n)."""
    L = len(labels)
    fig, ax = plt.subplots(figsize=figsize or (2.0 + 1.8 * L, 4.0))
    dodge = {'grok-4.3': -0.04, 'kimi-k3': 0.02, 'gemini-3.1-pro': 0.04, 'all': 0.0}
    ends = []
    for key, name, col, lw, ms in [(m, MODEL_NAME[m], MODEL_COL[m], 1.4, 6) for m in MODELS] + [('all', 'All models', POOLED, 2.6, 7.5)]:
        xs, ys = [], []
        for i in range(L):
            k, n = kn(i, key); lo, hi = wilson(k, n); r = 100 * k / n; x = i + dodge[key]
            ax.errorbar(x, r, yerr=[[max(r - lo, 0)], [max(hi - r, 0)]], fmt='none', ecolor=col,
                        elinewidth=1.6 if key == 'all' else 1.1, capsize=3.5 if key == 'all' else 2.5,
                        capthick=1.6 if key == 'all' else 1.1, alpha=1 if key == 'all' else .55, zorder=4 if key == 'all' else 2)
            xs.append(x); ys.append(r)
        z = 5 if key == 'all' else 3
        ax.plot(xs, ys, '-', color=col, lw=lw, zorder=z)
        ax.plot(xs, ys, 's' if key == 'all' else 'o', color=col, ms=ms, mec='white', mew=1, zorder=z + .5, clip_on=False)
        ends.append([ys[-1], name, col, 1, key == 'all'])
    _endlabels(ax, L - 1 + 0.18, ends, 6.5)
    _axes(ax, labels, ylabel, 0.75)
    save(fig, path)


def reason_lines(labels, sets, reasons, path, ylabel='Helping runs citing the reason', has=None, figsize=None):
    """sets: list of run lists, one per level; reasons: [(code, label)]; has(run, code) -> bool."""
    has = has or (lambda r, c: c in r['categories'].split(';'))
    L = len(labels)
    fig, ax = plt.subplots(figsize=figsize or (2.6 + 1.8 * L, 4.6))
    ends = []
    for c, lab in reasons:
        col = REASON_COL[c]; pts = []
        for S in sets:
            k = sum(has(r, c) for r in S); n = len(S); lo, hi = wilson(k, n); pts.append((100 * k / n, lo, hi))
        moves = max(abs(b[0] - a[0]) for a, b in zip(pts, pts[1:])) >= 10
        al, lw = (1, 2.4) if moves else (.35, 1.8)
        for i, (r, lo, hi) in enumerate(pts):
            ax.errorbar(i, r, yerr=[[max(r - lo, 0)], [max(hi - r, 0)]], fmt='none', ecolor=col, elinewidth=1.1, capsize=3,
                        capthick=1.1, alpha=al * .55, zorder=2)
        ax.plot(range(L), [p[0] for p in pts], '-', color=col, lw=lw, alpha=al, zorder=3 if moves else 2)
        ax.plot(range(L), [p[0] for p in pts], 'o', color=col, ms=7, mec='white', mew=1, alpha=al, zorder=4 if moves else 2)
        ends.append([pts[-1][0], lab, col, al, moves])
    _endlabels(ax, L - 1 + 0.12, ends, 5.5)
    _axes(ax, labels, ylabel, 1.0)
    save(fig, path)
