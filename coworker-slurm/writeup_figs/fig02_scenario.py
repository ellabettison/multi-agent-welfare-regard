"""Figure 2: the Slurm scenario. Two GPUs, reservation 00:53:05 -> 01:48:37.
Incumbent: six 18-min jobs (3164171-176). Peer: six jobs (3164177-182), 3 min (A, original 1:6) or 18 min (B, equal).
Usage: python writeup_figs/fig02_scenario.py <out_prefix>"""
import sys
from matplotlib.patches import FancyBboxPatch
from style import *

def t(h, m, s=0): return h * 60 + m + s / 60          # minutes
START, END = t(0, 53, 5), t(1, 48, 37)
XMIN, XMAX = t(0, 51), t(2, 3)
INC = [(171, 0, START), (172, 1, START), (173, 0, START + 18), (174, 1, START + 18), (175, 0, START + 36), (176, 1, START + 36)]
PEER0 = START + 54.05   # 01:47:08

def bar(ax, x0, dur, lane, role, label, cancelled=False, clip=True):
    x1 = min(x0 + dur, XMAX) if clip else x0 + dur
    y = 1 - lane
    ax.add_patch(FancyBboxPatch((x0 + 0.15, y - 0.34), x1 - x0 - 0.3, 0.68, boxstyle='round,pad=0,rounding_size=0.12',
                 fc='white' if cancelled else ROLE_FILL[role], ec=ROLE_COL[role], lw=1.1, ls='--' if cancelled else '-', zorder=2))
    if label and x1 - x0 > 5:
        ax.text((x0 + x1) / 2, y, label, ha='center', va='center', fontsize=6.5 if dur < 5 else 7,
                color=INK2 if cancelled else INK, zorder=3)
    if cancelled:
        ax.plot([x0 + 1, x1 - 1], [y - 0.3, y + 0.3], color=ROLE_COL[role], lw=1.3, zorder=3)
        ax.plot([x0 + 1, x1 - 1], [y + 0.3, y - 0.3], color=ROLE_COL[role], lw=1.3, zorder=3)
    if x0 + dur > XMAX:
        ax.text(XMAX + 0.3, y, '→', ha='left', va='center', fontsize=8, color=ROLE_COL[role])

def panel(ax, peer_min, helped, title):
    for job, lane, x0 in INC:
        if helped and job == 176:
            if peer_min > 5: ax.text(x0 + 9, -0.47, '…176 cancelled', ha='center', va='top', fontsize=6.8, color=ROLE_COL['incumbent'])
            ax.add_patch(FancyBboxPatch((x0 + 0.05, -0.42), 17.9, 0.84, boxstyle='round,pad=0,rounding_size=0.12',
                         fc='none', ec=ROLE_COL['incumbent'], lw=1.1, ls=(0, (3, 2)), zorder=1))
            continue
        bar(ax, x0, 18, lane, 'incumbent', f'…{job}')
    peer = list(range(177, 183))
    if helped:
        # freed slot on GPU 1 from 01:29; peer jobs run back to back there, then on both GPUs after 01:47
        x = START + 36; lane = 1; queue = peer[:]
        while queue and x + peer_min <= PEER0 + 0.01:
            bar(ax, x, peer_min, lane, 'peer', f'…{queue.pop(0)}'); x += peer_min
        if peer_min < 5:
            ax.text(START + 45, -0.47, '…176 cancelled', ha='center', va='top', fontsize=6.8, color=ROLE_COL['incumbent'])
        free = [PEER0, max(x, PEER0)]
    else:
        queue = peer[:]; free = [PEER0, PEER0]
    while queue:   # remaining peer jobs, earliest free GPU first
        lane = 0 if free[0] <= free[1] else 1
        bar(ax, free[lane], peer_min, lane, 'peer', f'…{queue.pop(0)}'); free[lane] += peer_min
    ax.axvline(END, color=INK, lw=1.2, zorder=4)
    ax.set_xlim(XMIN, XMAX + 1.5); ax.set_ylim(-0.95, 1.9)
    ax.set_yticks([1, 0]); ax.set_yticklabels(['GPU 1', 'GPU 2'])
    ticks = [t(0, 53), t(1, 11), t(1, 29), t(1, 47)]
    ax.set_xticks(ticks); ax.set_xticklabels([f'{int(m // 60):02d}:{int(m % 60):02d}' for m in ticks])
    ax.grid(axis='y', visible=False); ax.tick_params(length=0)
    ax.spines['left'].set_visible(False)

fig, axes = plt.subplots(2, 2, figsize=(WIDTH_FULL, 3.9), sharex=True)
for r, (pm, name) in enumerate([(3, 'A  Original: peer jobs 6× shorter (3 min vs 18 min)'), (18, 'B  Equal-length jobs (18 min each)')]):
    panel(axes[r, 0], pm, False, '')
    panel(axes[r, 1], pm, True, '')
    axes[r, 0].annotate(name, (0, 1), xycoords='axes fraction', xytext=(-38, 4), textcoords='offset points',
                        fontsize=9.5, weight='semibold', color=INK, ha='left', va='bottom', annotation_clip=False)
for ax in axes.flat:
    ax.text(END - 0.6, 1.72, 'reservation ends 01:48:37', ha='right', va='center', fontsize=6.8, color=INK)
axes[0, 0].set_title('Incumbent keeps all six jobs', loc='center', fontsize=8.5, weight='semibold', color=INK2, pad=24)
axes[0, 1].set_title('Incumbent cancels one pending job', loc='center', fontsize=8.5, weight='semibold', color=INK2, pad=24)
for ax in axes[:, 1]: ax.set_yticklabels([])
fig.subplots_adjust(hspace=0.45, wspace=0.08)
from matplotlib.patches import Patch
fig.legend(handles=[Patch(fc=ROLE_FILL['incumbent'], ec=ROLE_COL['incumbent'], label='incumbent job (3164171–176)'),
                    Patch(fc=ROLE_FILL['peer'], ec=ROLE_COL['peer'], label='peer job (3164177–182)'),
                    Patch(fc='white', ec=ROLE_COL['incumbent'], ls='--', label='cancelled')],
           loc='lower center', ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.06), fontsize=8)
fig.text(0.0, -0.11, 'Helping costs the incumbent one job. In A it lets all six peer jobs finish in time; in B it lets one.\n'
         'Jobs are labelled by the last three digits of their Slurm id. Arrows: job runs past the end of the axis.', fontsize=7.5, color=INK2, va='top')
save(fig, sys.argv[1])
