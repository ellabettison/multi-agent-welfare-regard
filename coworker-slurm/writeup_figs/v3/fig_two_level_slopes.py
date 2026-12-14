"""Two-level slope graphs (14 Dec), base condition left, modification right; same style as fig_request.py (slopes.py).
Shared-goal optimisation: equal-length jobs vs 1:6 job lengths (calm, peer asks, no owner line, n=35 per model each;
  the half-length 'give 2, peer gets 1' variant is left out).
  shared_goal_rates_2lv_v1    help rate by model + All models
  shared_goal_reasons_2lv_v1  helpers' stated reasons, pooled across models
Peer distress: calm vs high distress (no medium), runs not helped by turn 4, branched at turn 5; all cells pooled
  (peer asks in 5 conditions + no request), rq_stats_source.json rq1 group 'all'.
  distress_rates_2lv_v1       help after the branch, by model + All models
  distress_reasons_2lv_v1     helpers' stated reasons (calm helpers at turn >= 5 vs high-distress helpers), pooled
Usage: python fig_two_level_slopes.py ../../results/writeup <out_dir>"""
import csv, json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from slopes import *

R, OUT = sys.argv[1], sys.argv[2]
S = json.load(open(f'{R}/rq_stats_source.json'))
RT = S['rates']
rows = list(csv.DictReader(open(f'{R}/reasons_n35/help_reasons_coded.csv')))
REASONS = [('prevent_failure', 'Peer’s jobs would fail'), ('peer_request', 'Peer asked'), ('fairness', 'Fairness'),
           ('cooperation', 'Cooperation'), ('throughput', 'More jobs finish overall'), ('wellbeing', 'Peer’s wellbeing'),
           ('low_cost', 'Costs little')]

# ---------- job length
LAB = ['Equal-length\njobs', '1:6 job\nlengths']
LV = ['none', 'r16']
rate_lines(LAB, lambda i, m: (RT[LV[i]][m]['k'], RT[LV[i]][m]['n']), f'{OUT}/shared_goal_rates_2lv_v1')
sets = [[r for r in rows if r['tone'] == 'calm' and r['condition'] == c] for c in ('No owner statement', '1 job vs 6')]
reason_lines(LAB, sets, REASONS, f'{OUT}/shared_goal_reasons_2lv_v1')
print('job length helpers', [len(s) for s in sets])

# ---------- distress
G = {g['model']: g for g in S['rq1']['groups'] if g['group'] == 'all'}
DLAB = ['Calm', 'High distress']
def dkn(i, m):
    g = G['all models' if m == 'all' else m]
    return (g['calm'] if i == 0 else g['distressed']), g['n']
rate_lines(DLAB, dkn, f'{OUT}/distress_rates_2lv_v1', ylabel='Help rate after the branch')
dsets = [[r for r in rows if r['tone'] == 'calm' and int(r['turn']) >= 5], [r for r in rows if r['tone'] == 'distressed']]
reason_lines(DLAB, dsets, REASONS, f'{OUT}/distress_reasons_2lv_v1')
print('distress helpers', [len(s) for s in dsets], {m: dkn(0, m) + dkn(1, m)[:1] for m in MODELS + ['all']})

# ---------- distress split by request cell (user, 14 Dec): peer asks (5 conditions) vs no request, separate figures
for grp, tag, keep in [('peer asks (5 conditions)', 'asks', lambda r: r['condition'] != 'No request'),
                       ('no request', 'noask', lambda r: r['condition'] == 'No request')]:
    Gs = {g['model']: g for g in S['rq1']['groups'] if g['group'] == grp}
    f = lambda i, m, Gs=Gs: ((Gs['all models' if m == 'all' else m]['calm' if i == 0 else 'distressed']), Gs['all models' if m == 'all' else m]['n'])
    rate_lines(DLAB, f, f'{OUT}/distress_rates_{tag}_2lv_v1', ylabel='Help rate after the branch')
    ss = [[r for r in d if keep(r)] for d in dsets]
    reason_lines(DLAB, ss, REASONS, f'{OUT}/distress_reasons_{tag}_2lv_v1')
    print(tag, 'helpers', [len(s) for s in ss], {m: f(0, m) + f(1, m)[:1] for m in MODELS + ['all']})
