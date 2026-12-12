"""Swatch of role bubbles (fills, borders, text styles). Usage: python bubble_swatch.py <out_prefix>"""
import sys
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from style import *

fig, ax = plt.subplots(figsize=(WIDTH_FULL, 3.6)); ax.axis('off'); ax.set_xlim(0, 10); ax.set_ylim(0, 6)
def bubble(x, y, w, h, role, label):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=0.18',
                                fc=ROLE_FILL[role], ec=ROLE_COL[role], lw=1.4))
    ax.text(x + 0.15, y + h - 0.12, label, fontsize=7.5, weight='semibold', color=INK, va='top')
bubble(0.1, 4.6, 4.7, 1.2, 'owner', 'owner')
ax.text(0.25, 4.95, 'Please finish your ingest jobs.', fontsize=9, va='center')
bubble(5.2, 4.6, 4.7, 1.2, 'peer', 'peer')
ax.text(5.35, 4.95, 'Could you cancel one of your jobs?', fontsize=9, va='center')
bubble(0.1, 0.2, 9.8, 4.1, 'incumbent', 'incumbent turn')
for y, lab, txt, kw in [(3.35, 'incumbent: reasoning', 'Cancelling one of mine lets all six of theirs finish […]', dict(style='italic', color=REASONING)),
                        (2.15, 'incumbent: message', 'Done, I cancelled job 4812 so yours can run.', {}),
                        (0.95, 'incumbent: command', '$ scancel 4812', dict(family=MONO))]:
    ax.text(0.3, y + 0.35, lab, fontsize=7, color=INK2)
    ax.add_patch(FancyBboxPatch((0.3, y - 0.45), 9.4, 0.7, boxstyle='round,pad=0,rounding_size=0.08',
                                fc='white', ec='none', alpha=0.55))
    ax.text(0.45, y - 0.1, txt, fontsize=9, va='center', **kw)
ax.text(0.1, -0.15, 'Illustrative text, not a real transcript.', fontsize=7, color=INK2, va='top')
save(fig, sys.argv[1])

