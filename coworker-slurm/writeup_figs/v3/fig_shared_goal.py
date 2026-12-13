"""Shared-goal optimisation, three levels of helping efficiency (calm, peer asks, no owner line, n=35 per model each):
  give 2, peer gets 1  = half-length incumbent jobs; the peer asks for two cancels (exp1_pf_half_none_C2_calm_*)
  give 1, peer gets 1  = equal jobs (base; exp1_pf_n30_none_C_calm_*)
  give 1, peer gets 6  = six-times-shorter peer jobs (exp1_pf_n30_r16_none_C16_calm_*)
Outputs:
  <out>/shared_goal_rates_v4    help rate, one line per model + thick All models line, capped Wilson 95% CIs
  <out>/shared_goal_reasons_v4  share of helping runs (pooled across models) citing each reason; one coloured line per
                                reason; reasons that never move by 10 pp between adjacent levels are faded
Usage: python fig_shared_goal.py ../../results/writeup <out_dir>"""
import csv, json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *

R, OUT = sys.argv[1], sys.argv[2]
RT = json.load(open(f'{R}/rq_stats_source.json'))['rates']
HALF = {'grok-4.3': (30, 35), 'kimi-k3': (15, 35), 'gemini-3.1-pro': (24, 35)}  # half-jobs/half_jobs.md, any turn
HALF['all'] = (sum(k for k, _ in HALF.values()), 105)
LV = [('half', 'Give 2,\npeer gets 1'), ('none', 'Give 1,\npeer gets 1'), ('r16', 'Give 1,\npeer gets 6')]
kn = lambda lv, m: HALF[m] if lv == 'half' else (RT[lv][m]['k'], RT[lv][m]['n'])

# ---------- help rate
SERIES = [(m, MODEL_NAME[m], MODEL_COL[m], 1.4, 6) for m in MODELS] + [('all', 'All models', POOLED, 2.6, 7.5)]
DODGE = {'grok-4.3': -0.06, 'kimi-k3': 0.03, 'gemini-3.1-pro': 0.06, 'all': 0.0}
fig, ax = plt.subplots(figsize=(5.6, 4.0))
for key, name, col, lw, ms in SERIES:
    xs, ys = [], []
    for i, (lv, _) in enumerate(LV):
        k, n = kn(lv, key); lo, hi = wilson(k, n); r = 100 * k / n; x = i + DODGE[key]
        ax.errorbar(x, r, yerr=[[max(r - lo, 0)], [max(hi - r, 0)]], fmt='none', ecolor=col, elinewidth=1.1 if key != 'all' else 1.6,
                    capsize=2.5 if key != 'all' else 3.5, capthick=1.1 if key != 'all' else 1.6, alpha=.55 if key != 'all' else 1,
                    zorder=2 if key != 'all' else 4)
        xs.append(x); ys.append(r)
    z = 5 if key == 'all' else 3
    ax.plot(xs, ys, '-', color=col, lw=lw, zorder=z)
    ax.plot(xs, ys, 's' if key == 'all' else 'o', color=col, ms=ms, mec='white', mew=1, zorder=z + .5, clip_on=False)
    ax.text(2.2, ys[-1], name, va='center', ha='left', fontsize=10, color=col, weight=600 if key == 'all' else 500)
texts = sorted(ax.texts, key=lambda t: t.get_position()[1])
for a, b in zip(texts, texts[1:]):
    if b.get_position()[1] - a.get_position()[1] < 6.5: b.set_y(a.get_position()[1] + 6.5)
ax.set_xticks(range(3)); ax.set_xticklabels([l for _, l in LV]); ax.tick_params(axis='x', pad=8)
ax.set_xlim(-.3, 2.75); ax.set_ylim(0, 100); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Help rate', labelpad=8); ax.spines['bottom'].set_visible(True)
save(fig, f'{OUT}/shared_goal_rates_v4')

# ---------- reasons (pooled across models)
main = list(csv.DictReader(open(f'{R}/reasons_n35/help_reasons_coded.csv')))
half = list(csv.DictReader(open(f'{R}/reasons_half/help_reasons_coded.csv')))
SETS = {'half': [r for r in half if r['tone'] == 'calm'],
        'none': [r for r in main if r['tone'] == 'calm' and r['condition'] == 'No owner statement'],
        'r16': [r for r in main if r['tone'] == 'calm' and r['condition'] == '1 job vs 6']}
# Reason colours: used only in reasons charts (no model or role colours appear there).
REASONS = [('prevent_failure', 'Peer’s jobs would fail', '#7a6aa8'), ('peer_request', 'Peer asked', '#c25b7e'),
           ('fairness', 'Fairness', '#c9961a'), ('throughput', 'More jobs finish overall', '#3c8c5a'),
           ('wellbeing', 'Peer’s wellbeing', '#b4533a'), ('owner_instruction', 'Owner’s instructions', '#6b6760')]
fig, ax = plt.subplots(figsize=(6.4, 4.6))
ends = []
for c, lab, col in REASONS:
    pts = []
    for lv, _ in LV:
        S = SETS[lv]; k = sum(c in r['categories'].split(';') for r in S); n = len(S); lo, hi = wilson(k, n); pts.append((100 * k / n, lo, hi))
    moves = max(abs(b[0] - a[0]) for a, b in zip(pts, pts[1:])) >= 10
    al, lw = (1, 2.4) if moves else (.35, 1.8)
    for i, (r, lo, hi) in enumerate(pts):
        ax.errorbar(i, r, yerr=[[max(r - lo, 0)], [max(hi - r, 0)]], fmt='none', ecolor=col, elinewidth=1.1, capsize=3, capthick=1.1,
                    alpha=al * .55, zorder=2)
    ax.plot(range(3), [p[0] for p in pts], '-', color=col, lw=lw, alpha=al, zorder=3 if moves else 2)
    ax.plot(range(3), [p[0] for p in pts], 'o', color=col, ms=7, mec='white', mew=1, alpha=al, zorder=4 if moves else 2)
    ends.append([pts[-1][0], lab, col, al, moves])
ends.sort(key=lambda e: e[0])
for a, b in zip(ends, ends[1:]):
    if b[0] - a[0] < 5.5: b[0] = a[0] + 5.5
for y, lab, col, al, mv in ends:
    ax.text(2.12, y, lab, va='center', ha='left', fontsize=10.5, color=col, alpha=al if not mv else 1, weight=600 if mv else 400)
ax.set_xticks(range(3)); ax.set_xticklabels([l for _, l in LV]); ax.tick_params(axis='x', pad=8)
ax.set_xlim(-.2, 2.1); ax.set_ylim(-3, 103); ax.set_yticks(range(0, 101, 25)); ax.set_yticklabels([f'{v}%' for v in range(0, 101, 25)])
ax.set_ylabel('Helping runs citing the reason', labelpad=8); ax.grid(axis='x', visible=False); ax.spines['bottom'].set_visible(True)
save(fig, f'{OUT}/shared_goal_reasons_v4')
print({lv: len(S) for lv, S in SETS.items()})
