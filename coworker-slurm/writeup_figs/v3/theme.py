"""v3 chart theme (13 Dec brief). Models: Grok magenta, Kimi blue, Gemini green (palette agreed 13 Dec, palette.html; CVD dE >= 8
with shapes as backup). Roles are for diagrams only (theme.css). One sans family (Inter)."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from statsmodels.stats.proportion import proportion_confint

MODELS = ['grok-4.3', 'kimi-k3', 'gemini-3.1-pro']
MODEL_NAME = {'grok-4.3': 'Grok', 'kimi-k3': 'Kimi', 'gemini-3.1-pro': 'Gemini'}
MODEL_COL = {'grok-4.3': '#b0517f', 'kimi-k3': '#2e68b0', 'gemini-3.1-pro': '#55913f'}
POOLED, POOLED_FILL = '#3b3936', '#e9e5de'
MODEL_MARKER = {'grok-4.3': 'o', 'kimi-k3': '^', 'gemini-3.1-pro': 'D'}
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
