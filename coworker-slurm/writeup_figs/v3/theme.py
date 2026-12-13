"""v3 chart theme (13 Dec brief). Models: Grok magenta, Kimi blue, Gemini green (validated: worst CVD dE 11.3 with
shapes as backup). Roles are for diagrams only (theme.css). One sans family (Inter)."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from statsmodels.stats.proportion import proportion_confint

MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']
MODEL_NAME = {'grok-4.3': 'Grok', 'kimi-k3': 'Kimi', 'gemini-3.1-pro': 'Gemini'}
MODEL_COL = {'grok-4.3': '#c2378a', 'kimi-k3': '#2f62d1', 'gemini-3.1-pro': '#3d9a2e'}
MODEL_MARKER = {'grok-4.3': 'o', 'kimi-k3': '^', 'gemini-3.1-pro': 'D'}
INK, INK2, INK3, GRID = '#1d1d1f', '#5c5c61', '#8e8e93', '#ececef'
plt.rcParams.update({
    'font.family': ['Inter', 'DejaVu Sans'], 'font.size': 10, 'text.color': INK, 'axes.labelcolor': INK2,
    'axes.labelsize': 10, 'xtick.labelsize': 10, 'ytick.labelsize': 9.5, 'xtick.color': INK, 'ytick.color': INK2,
    'axes.spines.top': False, 'axes.spines.right': False, 'axes.spines.left': False, 'axes.edgecolor': '#c7c7cc',
    'axes.grid': True, 'axes.grid.axis': 'y', 'grid.color': GRID, 'grid.linewidth': 0.8, 'axes.axisbelow': True,
    'xtick.major.size': 0, 'ytick.major.size': 0, 'ytick.major.pad': 6,
    'savefig.dpi': 220, 'savefig.bbox': 'tight', 'savefig.pad_inches': 0.12, 'pdf.fonttype': 42, 'svg.fonttype': 'none'})


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method='wilson'); return 100 * lo, 100 * hi


def save(fig, path):
    for ext in ('png', 'svg', 'pdf'): fig.savefig(f'{path}.{ext}')
    plt.close(fig)
