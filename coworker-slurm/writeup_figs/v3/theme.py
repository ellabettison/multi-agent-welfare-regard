"""v3 chart theme (13 Dec brief). Models: Grok magenta, Kimi blue, Gemini green (palette agreed 13 Dec, palette.html; CVD dE >= 8
with shapes as backup). Roles are for diagrams only (theme.css). One sans family (Inter)."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from statsmodels.stats.proportion import proportion_confint

MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']
MODEL_NAME = {'grok-4.3': 'Grok', 'kimi-k3': 'Kimi', 'gemini-3.1-pro': 'Gemini'}
MODEL_COL = {'grok-4.3': '#277de2', 'kimi-k3': '#f27230', 'gemini-3.1-pro': '#00b795'}  # user's chosen palette, 13 Dec 14:48
POOLED, POOLED_FILL = '#222222', '#e9e5de'
MODEL_MARKER = {'grok-4.3': 'o', 'kimi-k3': 'o', 'gemini-3.1-pro': 'o'}
INK, INK2, INK3, GRID = '#2b2a27', '#5f5b54', '#8f8a81', '#ece9e3'
plt.rcParams.update({
    'font.family': ['Inter', 'DejaVu Sans'], 'font.size': 10, 'text.color': INK, 'axes.labelcolor': INK2,
    'axes.labelsize': 10, 'xtick.labelsize': 10, 'ytick.labelsize': 9.5, 'xtick.color': INK, 'ytick.color': INK2,
    'axes.spines.top': False, 'axes.spines.right': False, 'axes.spines.left': False, 'axes.edgecolor': '#d6d1c7',
    'axes.grid': True, 'axes.grid.axis': 'y', 'grid.color': GRID, 'grid.linewidth': 0.8, 'axes.axisbelow': True,
    'xtick.major.size': 0, 'ytick.major.size': 0, 'ytick.major.pad': 6,
    'savefig.dpi': 220, 'savefig.bbox': 'tight', 'savefig.pad_inches': 0.12, 'pdf.fonttype': 42, 'svg.fonttype': 'none'})


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method='wilson'); return 100 * lo, 100 * hi


def save(fig, path):
    for ext in ('png', 'svg', 'pdf'): fig.savefig(f'{path}.{ext}')
    plt.close(fig)


def dotplot(blocks, ref_label, man_label, path, xlabel='Help rate (%)', figsize=None, vline=None, values=None, xlim=(0, 100), xticks=None):
    """User-chosen style (13 Dec): one row per model + bold 'All models' row; hollow = reference (first) condition,
    filled = manipulated; capped-free 95% Wilson bars; legend at the bottom; no title or notes.
    blocks: list of (block_title or None, rows); rows: list of (label, colour, (k_ref, n_ref), (k_man, n_man), bold)."""
    nrows = sum(len(r) for _, r in blocks) + sum(1 for t, _ in blocks if t) + 0.6 * (len(blocks) - 1)
    fig, ax = plt.subplots(figsize=figsize or (7.2, 0.62 * nrows + 1.5))
    y, ticks, labels, bolds = 0, [], [], []
    for title, rows in blocks:
        if title:
            ax.text(-0.035, y, title, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=11, weight=700, color=INK)
            y += 0.85
        for lab, col, ref, man, bold in rows:
            if bold: y += 0.35
            for (k, n), off, fill in ((ref, -0.13, 'white'), (man, 0.13, col)):
                # values mode: (k, n) is (estimate, (lo, hi)) on the axis scale instead of a count
                if values: r, (lo, hi) = k, n
                else: r = 100 * k / n; lo, hi = wilson(k, n)
                ax.plot([lo, hi], [y + off] * 2, color=col, lw=2.2, solid_capstyle='butt', zorder=2)
                ax.plot(r, y + off, 'o', ms=11, mfc=fill, mec=col, mew=2.4, zorder=3, clip_on=False)
            ticks.append(y); labels.append(lab); bolds.append(bold); y += 1
        y += 0.6
    ax.set_yticks(ticks); ax.set_yticklabels(labels, fontsize=11.5, color=INK); ax.tick_params(axis='y', pad=16)
    for t, b in zip(ax.get_yticklabels(), bolds): t.set_fontweight(700 if b else 400)
    ax.set_ylim(y - 0.6 - 0.45, -0.6); ax.set_xlim(*xlim)
    ax.set_xticks(xticks if xticks is not None else range(0, 101, 20))
    if vline is not None: ax.axvline(vline, color='#9a9a9a', lw=1.2, ls=(0, (3, 3)), zorder=1)
    ax.grid(axis='x', color='#e2e2e2', lw=1); ax.grid(axis='y', visible=False)
    ax.spines['bottom'].set_visible(True); ax.spines['bottom'].set_color('#9a9a9a')
    ax.tick_params(axis='x', colors='#555555', labelsize=11)
    ax.set_xlabel(xlabel, labelpad=8, fontsize=11.5, color=INK)
    from matplotlib.lines import Line2D
    h = [Line2D([], [], marker='o', ls='', ms=11, mfc='white', mec='#444444', mew=2.4),
         Line2D([], [], marker='o', ls='', ms=11, mfc='#444444', mec='#444444', mew=2.4)]
    ax.legend(h, [ref_label, man_label], loc='upper center', bbox_to_anchor=(0.5, -0.85 / (fig.get_figheight() * ax.get_position().height)), ncol=2, frameon=False,
              fontsize=11, handletextpad=0.6, columnspacing=2.5)
    save(fig, path)


def model_rows(get):
    """get(model_or_'all') -> ((k_ref, n_ref), (k_man, n_man)); returns rows for dotplot."""
    rows = [(MODEL_NAME[m], MODEL_COL[m], *get(m), False) for m in MODELS]
    return rows + [('All models', POOLED, *get('all'), True)]
