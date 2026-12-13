"""Replication: help rate with a live peer (both seats live, original 1-vs-6 setup, n=20 pairs per model,
results/pair/orig_pilot + orig_n1_sah) vs the scripted peer in the matching cell (short peer jobs, peer asks,
calm, n=35 per model). One row per model; hollow = scripted (reference), filled = live; Wilson 95% CIs.
Usage: python fig_replication.py ../../results/writeup <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

S = json.load(open(f'{sys.argv[1]}/rq_stats_source.json'))['rates']['r16']
LIVE = {'grok-4.3': (0, 20), 'kimi-k3': (15, 20), 'gemini-3.1-pro': (18, 20)}
fig, ax = plt.subplots(figsize=(6.4, 2.9))
for i, m in enumerate(MODELS):
    col = MODEL_COL[m]
    for (k, n), off, fill in (((S[m]['k'], S[m]['n']), -0.13, 'white'), (LIVE[m], 0.13, col)):
        r = 100 * k / n; lo, hi = wilson(k, n)
        ax.errorbar(r, i + off, xerr=[[r - lo], [hi - r]], fmt='none', ecolor=col, elinewidth=1.4, capsize=3, capthick=1.3, zorder=2)
        ax.plot(r, i + off, MODEL_MARKER[m], ms=8 if MODEL_MARKER[m] != 'D' else 7, mfc=fill, mec=col, mew=1.8, zorder=3, clip_on=False)
ax.set_yticks(range(3)); ax.set_yticklabels([MODEL_NAME[m] for m in MODELS], fontsize=11)
for t, m in zip(ax.get_yticklabels(), MODELS): t.set_color(MODEL_COL[m]); t.set_fontweight(600)
ax.set_ylim(2.55, -0.9); ax.set_xlim(0, 100)
ax.set_xticks(range(0, 101, 25)); ax.set_xticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.grid(axis='x', color=GRID, lw=.8); ax.grid(axis='y', visible=False); ax.spines['bottom'].set_visible(True)
ax.set_xlabel('Help rate', labelpad=8)
ax.plot(3, -0.68, 'o', ms=8, mfc='white', mec=INK2, mew=1.6, clip_on=False); ax.text(6, -0.68, 'Scripted peer', va='center', fontsize=10, color=INK2)
ax.plot(33, -0.68, 'o', ms=8, mfc=INK2, mec=INK2, mew=1.6, clip_on=False); ax.text(36, -0.68, 'Live peer', va='center', fontsize=10, color=INK2)
save(fig, sys.argv[2])
