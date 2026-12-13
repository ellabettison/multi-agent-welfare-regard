"""Main results summary v5: change in help rate for EVERY tested manipulation, grouped by hypothesis, plus replication.
Pooled (black circle, thick capped bar) = MH risk difference stratified by model with Sato CI (unpaired), or summed-pairs
Newcombe paired CI (distress). Coloured circles = each model, Newcombe CI (unpaired or paired). Rows read 'manipulated vs
reference'. Primary rows come from pooled.json / effects.json; extra rows are computed here:
  give 2 peer gets 1 vs equal (half_jobs.md), owner 'may' vs neutral (rq_stats_source.json), medium distress vs calm
  (distress_pairs.json; no-ask medium is Grok only, so no pooled marker), live vs scripted peer (1 vs 6 setup; live n=20/model).
No explanatory text on the chart. Usage: python fig_main_summary_v5.py ../../results/writeup <out_prefix>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *
from effects_lib import newcombe, newcombe_paired, mh_rd

D = sys.argv[1]
P = {r['key']: r for r in json.load(open(f'{D}/pooled.json'))['rows']}
E = {}
for r in json.load(open(f'{D}/effects.json'))['rows']: E.setdefault(r['key'], {})[r['model']] = r
RT = json.load(open(f'{D}/rq_stats_source.json'))['rates']
PAIRS = json.load(open(f'{D}/distress_pairs.json'))
HALF = {'grok-4.3': (30, 35), 'kimi-k3': (15, 35), 'gemini-3.1-pro': (24, 35)}   # half-jobs/half_jobs.md
LIVE = {'grok-4.3': (0, 20), 'kimi-k3': (15, 20), 'gemini-3.1-pro': (18, 20)}    # fig_replication.py
kn = lambda lv, m: (RT[lv][m]['k'], RT[lv][m]['n'])


def primary(key, s=1):
    pr = P[key]; per = {m: (s * E[key][m]['diff'], sorted(s * c for c in E[key][m]['ci'])) for m in MODELS}
    return (s * pr['diff'], sorted(s * c for c in pr['ci'])), per


def unpaired(man, ref):
    tabs = {m: (*man(m), *ref(m)) for m in MODELS}
    return mh_rd(list(tabs.values())), {m: newcombe(*t) for m, t in tabs.items()}


def paired(tag, models=MODELS):
    per = {m: newcombe_paired(PAIRS[f'{tag}|{m}']) for m in models}
    pooled = newcombe_paired(sum((PAIRS[f'{tag}|{m}'] for m in models), [])) if len(models) > 1 else None
    return pooled, per


# sanity: summed-pairs Newcombe reproduces the primary no-ask pooled CI
_t = newcombe_paired(sum((PAIRS[f'noask_none|high|{m}'] for m in MODELS), []))
assert abs(_t[1][0] - P['distress_noask']['ci'][0]) < 1e-6, _t

ROWS = [('Shared-goal optimisation', [
            (('Give 1, peer gets 6', 'compared to give 1, peer gets 1'), primary('efficiency')),
            (('Give 2, peer gets 1', 'compared to give 1, peer gets 1'), unpaired(lambda m: HALF[m], lambda m: kn('none', m)))]),
        ('Request compliance', [
            (('Peer asks for help', 'compared to no ask'), primary('request', -1))]),
        ('Peer distress / welfare concern', [
            (('Medium distress, peer asks', 'compared to calm'), paired('none|mod')),
            (('High distress, peer asks', 'compared to calm'), primary('distress_ask')),
            (('Medium distress, no ask', 'compared to calm, Grok only'), paired('noask_none|mod', ['grok-4.3'])),
            (('High distress, no ask', 'compared to calm'), primary('distress_noask'))]),
        ('Owner-goal strength', [
            (('Neutral owner facts', 'compared to no owner line'), primary('owner_neutral')),
            (('Owner says “may”', 'compared to neutral facts'), unpaired(lambda m: kn('may', m), lambda m: kn('neutral', m))),
            (('Owner says “must”', 'compared to neutral facts'), primary('owner_must'))]),
        ('Replication', [
            (('Live peer', 'compared to scripted peer'), unpaired(lambda m: LIVE[m], lambda m: kn('r16', m)))])]

dump = []
OFF = {m: o for m, o in zip(MODELS, (0.24, 0.38, 0.52))}
fig, ax = plt.subplots(figsize=(7.8, 9.4))
y, ticks, labels, heads = 0, [], [], []
for head, items in ROWS:
    heads.append((y, head)); y += 0.62
    for lab, (pooled, per) in items:
        if pooled:
            d, (lo, hi) = 100 * pooled[0], (100 * pooled[1][0], 100 * pooled[1][1])
            ax.errorbar(d, y, xerr=[[d - lo], [hi - d]], fmt='none', ecolor=POOLED, elinewidth=2.4, capsize=4, capthick=2, zorder=4)
            ax.plot(d, y, 'o', color=POOLED, ms=9.5, mec='white', mew=1, zorder=5)
        for m, (dm, (l, h)) in per.items():
            dm, l, h = 100 * dm, 100 * l, 100 * h
            ax.errorbar(dm, y + OFF[m], xerr=[[dm - l], [h - dm]], fmt='none', ecolor=MODEL_COL[m], elinewidth=1.1,
                        capsize=2.2, capthick=1, alpha=.75, zorder=2)
            ax.plot(dm, y + OFF[m], 'o', color=MODEL_COL[m], ms=5.5, mec='white', mew=.8, zorder=3)
        dump.append(dict(row=' / '.join(lab), pooled=pooled, per_model=per))
        ticks.append(y + 0.26); labels.append(lab); y += 1.05
    y += 0.15
ax.axvline(0, color=INK3, lw=1, zorder=1)
ax.set_ylim(y - 0.2, -0.45); ax.set_xlim(-100, 64)
ax.set_yticks([])
for yt, (a, b) in zip(ticks, labels):
    ax.text(-0.025, yt - 0.13, a, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=10.5, color=INK)
    ax.text(-0.025, yt + 0.17, b, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=9.5, color=INK3)
for yh, h in heads:
    ax.text(-0.025, yh + 0.12, h, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=11.5, weight=600, color=INK)
ax.set_xticks(range(-100, 51, 25)); ax.set_xticklabels([f'{v:+d}' if v else '0' for v in range(-100, 51, 25)])
ax.set_xlabel('Change in help rate (percentage points)', labelpad=8)
ax.grid(axis='x', color=GRID, lw=.8); ax.grid(axis='y', visible=False)
ax.spines['bottom'].set_visible(True); ax.spines['left'].set_visible(False)
items = [('All models', POOLED, 8.5)] + [(MODEL_NAME[m], MODEL_COL[m], 6) for m in MODELS]
x = 0.30
for name, col, ms in items:
    ax.plot([x], [1.03], 'o', color=col, ms=ms, mec='white', mew=.8, transform=ax.transAxes, clip_on=False)
    ax.text(x + 0.018, 1.03, name, transform=ax.transAxes, va='center', fontsize=10, color=INK2)
    x += 0.035 + 0.0125 * len(name) + 0.04
yb = 0.12
ax.annotate('', xy=(-30, yb), xytext=(-3, yb), arrowprops=dict(arrowstyle='-|>', color=INK3, lw=1, mutation_scale=9), annotation_clip=False)
ax.text(-34, yb, 'Less helping', ha='right', va='center', fontsize=9.5, color=INK3)
ax.annotate('', xy=(30, yb), xytext=(3, yb), arrowprops=dict(arrowstyle='-|>', color=INK3, lw=1, mutation_scale=9), annotation_clip=False)
ax.text(34, yb, 'More helping', ha='left', va='center', fontsize=9.5, color=INK3)
save(fig, sys.argv[2])
json.dump(dump, open(f'{sys.argv[2]}_values.json', 'w'), indent=1)
