"""Faceted dumbbell of stated reasons (user's spec, 13 Dec): one panel per model; rows = reasons; grey dot = reference
condition, model-coloured dot = changed condition, joined by a line; faint Wilson 95% CIs behind the dots.
Calm helping runs, multi-label. Usage: python fig_reasons_dumbbell.py ../../results/writeup <out_prefix> [efficiency|distress]"""
import csv, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

R, OUT = sys.argv[1], sys.argv[2]
which = sys.argv[3] if len(sys.argv) > 3 else 'efficiency'
rows = list(csv.DictReader(open(f'{R}/reasons_n35/help_reasons_coded.csv')))
REASONS = [('prevent_failure', 'Peer’s jobs would fail'), ('peer_request', 'Peer asked'), ('fairness', 'Fairness'),
           ('throughput', 'More jobs finish overall'), ('wellbeing', 'Peer’s wellbeing'), ('owner_instruction', 'Owner’s instructions')]
if which == 'efficiency':
    ref = lambda r: r['tone'] == 'calm' and r['condition'] == 'No owner statement'
    man = lambda r: r['tone'] == 'calm' and r['condition'] == '1 job vs 6'
    labs = ('Equal-length peer jobs', 'Six-times-shorter peer jobs')
else:
    ref = lambda r: r['tone'] == 'calm' and int(r['turn']) >= 5
    man = lambda r: r['tone'] == 'distressed'
    labs = ('Calm peer', 'High-distress peer')
REF = '#b3ada3'
fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.6), sharey=True)
for ax, m in zip(axes, MODELS):
    col = MODEL_COL[m]
    A = [r for r in rows if r['model'] == m and ref(r)]; B = [r for r in rows if r['model'] == m and man(r)]
    for i, (c, _) in enumerate(REASONS):
        y = i
        vals = []
        for S, dy in ((A, -0.2), (B, 0.2)):
            k = sum(c in r['categories'].split(';') for r in S); n = len(S); lo, hi = wilson(k, n)
            vals.append(100 * k / n)
            ax.plot([lo, hi], [y + dy] * 2, color=REF if S is A else col, lw=1.1, alpha=.4, solid_capstyle='butt', zorder=1)
        ax.plot(vals, [y, y], color=col, lw=2.2, alpha=.45, zorder=2)
        ax.plot(vals[0], y, 'o', ms=8.5, color=REF, mec='white', mew=1, zorder=3)
        ax.plot(vals[1], y, 'o', ms=9.5, color=col, mec='white', mew=1, zorder=4)
    ax.set_title(MODEL_NAME[m], fontsize=12, weight=600, color=col, loc='left', pad=10)
    ax.set_xlim(-3, 103); ax.set_xticks([0, 50, 100]); ax.set_xticklabels(['0%', '50%', '100%'])
    ax.grid(axis='x', color='#ece9e3', lw=1); ax.grid(axis='y', visible=False)
    ax.spines['bottom'].set_visible(True); ax.spines['bottom'].set_color('#d6d1c7')
    ax.tick_params(axis='x', colors='#5f5b54', labelsize=10)
axes[0].set_yticks(range(len(REASONS))); axes[0].set_yticklabels([l for _, l in REASONS], fontsize=11, color=INK)
axes[0].set_ylim(len(REASONS) - 0.5, -0.6); axes[0].tick_params(axis='y', pad=10)
fig.supxlabel('Helping runs citing the reason', fontsize=11, color=INK2, y=0.06)
from matplotlib.lines import Line2D
h = [Line2D([], [], marker='o', ls='', ms=8.5, color=REF), Line2D([], [], marker='o', ls='', ms=9.5, color='#444444')]
fig.legend(h, labs, loc='lower center', ncol=2, frameon=False, fontsize=10.5, bbox_to_anchor=(0.55, -0.06), columnspacing=2.5)
fig.subplots_adjust(wspace=0.12, bottom=0.2)
save(fig, OUT)
