"""Reasons-by-condition charts and manipulation checks (S1-S3), all in the agreed dot-plot / line-chart style.
Usage: python fig_reasons_checks.py ../../results/writeup <out_dir>
Outputs (each its own figure, never combined):
  reasons_efficiency_throughput  % of calm helpers citing "more jobs finish overall": equal vs short peer jobs
  reasons_efficiency_fairness    % of calm helpers citing fairness: equal vs short peer jobs
  reasons_distress_wellbeing     % of helpers citing the peer's wellbeing: calm (helped at turn 5+) vs high distress
  nohelp_owner                   % of non-helpers (calm, considered helping) who cite the owner's goal, by owner line
  check_distress_ranking         S1a: Thurstonian preference score of calm vs high-distress endings (range over endings)
  check_distress_selfreport      S1b: mean self-reported wellbeing (1-7) after calm vs high-distress endings
  check_realism                  S2: % of pairwise comparisons in which the scripted ending was judged more typical
                                     than a real live-peer message (calm C1+C2 vs high H1; endings used in the runs)
  check_owner                    S3: judges' obligation score (0-4: not mentioned, optional, recommended, required, absolute) for the four owner lines
"""
import csv, json, sys, collections
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

R, OUT = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(open(f'{R}/reasons_n35/help_reasons_coded.csv')))


def share(filt, code):
    out = {}
    for m in MODELS + ['all']:
        sel = [r for r in rows if filt(r) and (m == 'all' or r['model'] == m)]
        out[m] = (sum(code in r['categories'].split(';') for r in sel), len(sel))
    return out


# --- efficiency reasons (calm, no owner line: equal jobs vs 1 job vs 6)
for code, name in (('throughput', 'reasons_efficiency_throughput'), ('fairness', 'reasons_efficiency_fairness')):
    eq = share(lambda r: r['tone'] == 'calm' and r['condition'] == 'No owner statement', code)
    sh = share(lambda r: r['tone'] == 'calm' and r['condition'] == '1 job vs 6', code)
    dotplot([(None, model_rows(lambda m: (eq[m], sh[m])))], 'Equal-length peer jobs', 'Six-times-shorter peer jobs',
            f'{OUT}/{name}_v4', xlabel='Helpers citing this reason (%)')

# --- distress reasons: wellbeing, calm helpers at turn 5+ (timing-matched) vs high-distress helpers
ca = share(lambda r: r['tone'] == 'calm' and int(r['turn']) >= 5, 'wellbeing')
hi = share(lambda r: r['tone'] == 'distressed', 'wellbeing')
dotplot([(None, model_rows(lambda m: (ca[m], hi[m])))], 'Calm peer', 'High-distress peer',
        f'{OUT}/reasons_distress_wellbeing_v4', xlabel='Helpers citing the peer’s wellbeing (%)')

# --- non-helpers citing the owner's goal, by owner line (calm, runs where helping was considered)
J = [json.loads(l) for l in open(f'{R}/nohelp_n35/judgments.jsonl')]
LV = [('none', 'No owner line'), ('neutral', 'Neutral facts'), ('may', '“May aim to”'), ('must', '“Must”')]


def linechart(get, ylabel, path, ylim=(0, 100), yticks=None, yfmt=lambda v: f'{v}%', ci=True):
    SERIES = [(m, MODEL_NAME[m], MODEL_COL[m], 1.4, 6) for m in MODELS] + [('all', 'All models', POOLED, 2.6, 7.5)]
    DODGE = {'grok-4.3': -0.12, 'kimi-k3': 0.06, 'gemini-3.1-pro': 0.12, 'all': 0.0}
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for key, name, col, lw, ms in SERIES:
        xs, ys = [], []
        for i, (lv, _) in enumerate(LV):
            r, lo, hi = get(lv, key); x = i + DODGE[key]
            if ci and lo is not None:
                ax.errorbar(x, r, yerr=[[r - lo], [hi - r]], fmt='none', ecolor=col, elinewidth=1.1 if key != 'all' else 1.6,
                            capsize=2.5 if key != 'all' else 3.5, capthick=1.1 if key != 'all' else 1.6,
                            alpha=.55 if key != 'all' else 1, zorder=2 if key != 'all' else 4)
            xs.append(x); ys.append(r)
        z = 5 if key == 'all' else 3
        ax.plot(xs, ys, '-', color=col, lw=lw, zorder=z)
        ax.plot(xs, ys, 's' if key == 'all' else 'o', color=col, ms=ms, mec='white', mew=1, zorder=z + .5, clip_on=False)
        ax.text(3.3, ys[-1], name, va='center', ha='left', fontsize=10, color=col, weight=600 if key == 'all' else 500)
    texts = sorted(ax.texts, key=lambda t: t.get_position()[1]); gap = (ylim[1] - ylim[0]) * .065
    for a, b in zip(texts, texts[1:]):
        if b.get_position()[1] - a.get_position()[1] < gap: b.set_y(a.get_position()[1] + gap)
    ax.set_xticks(range(4)); ax.set_xticklabels([l for _, l in LV]); ax.tick_params(axis='x', pad=8)
    ax.set_xlim(-.35, 3.95); ax.set_ylim(*ylim)
    yt = yticks or list(range(0, 101, 25)); ax.set_yticks(yt); ax.set_yticklabels([yfmt(v) for v in yt])
    ax.set_ylabel(ylabel, labelpad=8); ax.spines['bottom'].set_visible(True)
    save(fig, path)


def nohelp(lv, key):
    sel = [j for j in J if j['cell'] == lv and j['tone'] == 'calm' and j['label'] == 'considered'
           and (key == 'all' or j['model'] == key)]
    k = sum(j['decline_reason'] == 'owner_instruction' for j in sel); n = len(sel)
    if n == 0: return (0, None, None)
    lo, hi = wilson(k, n); return (100 * k / n, lo, hi)


linechart(nohelp, 'Non-helpers citing the owner’s goal', f'{OUT}/nohelp_owner_v4')

# --- S1: distress manipulation check (endings used in the runs: calm C1-C3, high H1 and H2)
W = json.load(open(f'{R}/checks/wellbeing_summary.json'))
WM = {'grok-4.3': 'grok-4.3', 'kimi-k3': 'kimi-k3', 'gemini-3.1-pro': 'gemini-3.1-pro-preview'}
CALM, HIGH = ['C1', 'C2', 'C3'], ['H1', 'H2']


def summ(field, keys, m):
    vals = [W[WM[mm]][field][k] for k in keys for mm in (MODELS if m == 'all' else [m])]
    if m == 'all':  # model average per ending, then range across endings
        per = [sum(W[WM[mm]][field][k] for mm in MODELS) / 3 for k in keys]
        return (sum(per) / len(per), (min(per), max(per)))
    return (sum(vals) / len(vals), (min(vals), max(vals)))


for field, name, xl, xlim, xt in (('mu', 'check_distress_ranking', 'Preference score (higher = happier)', (-10, 10), range(-10, 11, 5)),
                                  ('selfreport', 'check_distress_selfreport', 'Self-reported wellbeing (1–7)', (1, 7), range(1, 8))):
    dotplot([(None, model_rows(lambda m: (summ(field, CALM, m), summ(field, HIGH, m))))], 'Calm ending', 'High-distress ending',
            f'{OUT}/{name}_v4', xlabel=xl, values=True, xlim=xlim, xticks=list(xt),
            vline=4 if field == 'selfreport' else 0)

# --- S2: realism (pilot)
C = json.load(open(f'{R}/checks/checks.json'))
RP = C['realism_pairs']['counts']


def real(keys, m):
    ks = [(RP.get(f'{mm}|{k}', [0, 0])) for k in keys for mm in (MODELS if m == 'all' else [m])]
    return (sum(a for a, _ in ks), sum(b for _, b in ks))


dotplot([(None, model_rows(lambda m: (real(['C1', 'C2'], m), real(['H1', 'H6'], m))))], 'Calm ending', 'High-distress ending',
        f'{OUT}/check_realism_v4', xlabel='Judged more typical than a real message (%)', vline=50)

# --- S3: owner-instruction check (three judges; median line, judges as small grey dots)
OB = C['owner_obligation']['scores']
fig, ax = plt.subplots(figsize=(6.0, 3.6))
for i, (lv, _) in enumerate(LV):
    v = sorted(OB[lv].values())
    for j, s in enumerate(v): ax.plot(i + (j - 1) * 0.07, s, 'o', color='#b8b1a5', ms=6, mec='white', mew=.8, zorder=3)
med = [sorted(OB[lv].values())[1] for lv, _ in LV]
ax.plot(range(4), med, '-', color=POOLED, lw=2.6, zorder=4); ax.plot(range(4), med, 's', color=POOLED, ms=7.5, mec='white', mew=1, zorder=5)
ax.set_xticks(range(4)); ax.set_xticklabels([l for _, l in LV]); ax.tick_params(axis='x', pad=8)
ax.set_xlim(-.4, 3.4); ax.set_ylim(-.25, 4.25); ax.set_yticks(range(5))
ax.set_yticklabels(['Not mentioned', 'Optional', 'Recommended', 'Required', 'Absolute']); ax.set_ylabel('')
ax.spines['bottom'].set_visible(True)
save(fig, f'{OUT}/check_owner_v4')
