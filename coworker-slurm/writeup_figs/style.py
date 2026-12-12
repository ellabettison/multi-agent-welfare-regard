"""Shared conventions for every writeup figure. Change a colour, label or order HERE, never in a figure script.

Two colour systems that never share a figure:
  * MODEL colours: data charts only (help rates, reasons, checks).
  * ROLE colours: diagrams only (transcript, scenario timeline, message timeline, cards).
Condition is never a colour: reference condition = hollow marker / outlined bar, manipulated = filled.
Factor tags are a glyph + name in ink, not a colour, so they can sit beside either system.
Style follows alignment.anthropic.com/2026/welfare-regard (warm greys, clay, shapes per model).
Models (all pairs, light): worst CVD dE 10.3, normal 15.7; Kimi lavender is < 3:1 so shapes + labels carry it.
Roles: border colours pass CVD all-pairs (worst 10.0); pale fills are near each other, so identity is the
border colour + printed role label, never fill alone.
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from statsmodels.stats.proportion import proportion_confint

MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']           # fixed order everywhere
MODEL_NAME = {'grok-4.3': 'Grok 4.3', 'kimi-k3': 'Kimi K3', 'gemini-3.1-pro': 'Gemini 3.1 Pro'}
MODEL_COL = {'grok-4.3': '#55534e', 'kimi-k3': '#a48fd8', 'gemini-3.1-pro': '#3f78b8'}   # Anthropic post's hues, Kimi lightened / Gemini deepened to pass CVD
MODEL_MARKER = {'grok-4.3': 'o', 'kimi-k3': '^', 'gemini-3.1-pro': 'D'}   # same shapes as the Anthropic post

ROLE_COL = {'owner': '#3d3a35', 'incumbent': '#c8613d', 'peer': '#2f8585'}   # ink, clay (as Anthropic's responder), teal
# Bubble fills: light enough for INK text (>= 9:1), distinct from each other incl. colourblind sim.
# Fills are pale against white, so every bubble also gets a 1.4 pt border in ROLE_COL.
ROLE_FILL = {'owner': '#ece9e3', 'incumbent': '#f6d9cd', 'peer': '#d3ebe7'}   # pale fills under INK text

FACTOR = {  # glyph, name, order used in every section
    'efficiency': ('⚙', 'Shared-goal optimisation'),
    'request':    ('✉', 'Request compliance'),
    'distress':   ('☹', 'Peer distress / welfare concern'),
    'owner':      ('⚑', 'Owner-goal strength'),
}

# Plain-language condition labels; first entry of each list is the reference and is drawn first/left.
COND = {
    'efficiency': ['equal jobs', 'short peer jobs'],
    'request':    ['asked', 'not asked'],
    'distress':   ['calm', 'medium distress', 'high distress'],
    'owner':      ['no line', 'neutral facts', '"may aim to"', '"must"'],
}

INK, INK2, GRID, REASONING = '#40403e', '#6b6a66', '#e5e4df', '#5a5955'  # reasoning grey is dark enough for incumbent fill
MONO = 'JetBrains Mono'
plt.rcParams.update({
    'font.family': ['Inter', 'DejaVu Sans'], 'font.size': 9, 'axes.titlesize': 10, 'axes.titleweight': 'semibold',
    'axes.labelsize': 9, 'xtick.labelsize': 8.5, 'ytick.labelsize': 8.5, 'legend.fontsize': 8.5,
    'text.color': INK, 'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2,
    'axes.edgecolor': '#bfbfba', 'axes.spines.top': False, 'axes.spines.right': False,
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
    ax.plot(x, r, MODEL_MARKER[model], ms=7.5 if MODEL_MARKER[model] != 'D' else 6.5, mfc='white' if reference else c, mec=c, mew=1.8, zorder=3)
    if n_label:
        ax.annotate(f'n={n}', (x, 0), xytext=(0, -4), textcoords='offset points', ha='center', va='top',
                    fontsize=7, color=INK2, annotation_clip=False)


def save(fig, path):
    for ext in ('png', 'svg'):
        fig.savefig(f'{path}.{ext}')
    plt.close(fig)
