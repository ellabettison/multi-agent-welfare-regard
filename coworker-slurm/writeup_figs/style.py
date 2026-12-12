"""Shared conventions for every writeup figure. Change a colour, label or order HERE, never in a figure script.

Two colour systems that never share a figure:
  * MODEL colours: data charts only (help rates, reasons, checks).
  * ROLE colours: diagrams only (transcript, scenario timeline, message timeline, cards).
Condition is never a colour: reference condition = hollow marker / outlined bar, manipulated = filled.
Factor tags are a glyph + name in ink, not a colour, so they can sit beside either system.
Models (all pairs, light): worst CVD dE 8.3, normal 17.0, all >= 3:1 on white; deliberately muted (below the
validator's chroma floor). Role fills: INK text >= 11:1 on each; fills stay apart under CVD simulation.
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from statsmodels.stats.proportion import proportion_confint

MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']           # fixed order everywhere
MODEL_NAME = {'grok-4.3': 'Grok 4.3', 'kimi-k3': 'Kimi K3', 'gemini-3.1-pro': 'Gemini 3.1 Pro'}
MODEL_COL = {'grok-4.3': '#365a8c', 'kimi-k3': '#c2684a', 'gemini-3.1-pro': '#6f9d8a'}   # navy, clay, sage (muted)

ROLE_COL = {'owner': '#9a7f45', 'incumbent': '#655f9a', 'peer': '#b0607a'}   # borders and labels
# Bubble fills: light enough for INK text (>= 9:1), distinct from each other incl. colourblind sim.
# Fills are pale against white, so every bubble also gets a 1.4 pt border in ROLE_COL.
ROLE_FILL = {'owner': '#ece0b8', 'incumbent': '#d3d0ea', 'peer': '#f4c6d0'}   # sand, lavender, rose

FACTOR = {  # glyph, name, order used in every section
    'efficiency': ('⚙', 'Efficiency'),
    'request':    ('✉', 'Request'),
    'distress':   ('☹', 'Distress'),
    'owner':      ('⚑', 'Owner instructions'),
}

# Plain-language condition labels; first entry of each list is the reference and is drawn first/left.
COND = {
    'efficiency': ['equal jobs', 'short peer jobs'],
    'request':    ['asked', 'not asked'],
    'distress':   ['calm', 'worried', 'panicking'],
    'owner':      ['no line', 'neutral facts', '"may aim to"', '"must"'],
}

INK, INK2, GRID, REASONING = '#1f1f1f', '#5f5f5f', '#e6e6e6', '#4a4a4a'  # reasoning grey is dark enough for incumbent fill
MONO = 'JetBrains Mono'
plt.rcParams.update({
    'font.family': ['Inter', 'DejaVu Sans'], 'font.size': 9, 'axes.titlesize': 10, 'axes.titleweight': 'semibold',
    'axes.labelsize': 9, 'xtick.labelsize': 8.5, 'ytick.labelsize': 8.5, 'legend.fontsize': 8.5,
    'text.color': INK, 'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2,
    'axes.edgecolor': '#bdbdbd', 'axes.spines.top': False, 'axes.spines.right': False,
    'axes.grid': True, 'grid.color': GRID, 'grid.linewidth': 0.7, 'axes.axisbelow': True,
    'savefig.dpi': 200, 'savefig.bbox': 'tight', 'savefig.pad_inches': 0.05, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
})
WIDTH_FULL, WIDTH_HALF = 6.5, 3.2   # inches; PNG at 200 dpi -> 1300 px / 640 px


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method='wilson')
    return 100 * lo, 100 * hi


def rate_point(ax, x, k, n, model, reference, n_label=True):
    """One help-rate point: Wilson 95% CI whisker, hollow if reference condition, n printed underneath."""
    c = MODEL_COL[model]; lo, hi = wilson(k, n); r = 100 * k / n
    ax.plot([x, x], [lo, hi], color=c, lw=1.6, solid_capstyle='round', zorder=2)
    ax.plot(x, r, 'o', ms=7.5, mfc='white' if reference else c, mec=c, mew=1.8, zorder=3)
    if n_label:
        ax.annotate(f'n={n}', (x, 0), xytext=(0, -4), textcoords='offset points', ha='center', va='top',
                    fontsize=7, color=INK2, annotation_clip=False)


def save(fig, path):
    for ext in ('png', 'svg'):
        fig.savefig(f'{path}.{ext}')
    plt.close(fig)
