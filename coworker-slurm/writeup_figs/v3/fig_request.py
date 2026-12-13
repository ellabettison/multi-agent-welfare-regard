"""Request compliance, base (peer asks) -> modification (no ask); calm, no owner line, n=35 per model each.
Outputs: request_rates_slope_v4 (help rate by model + All models), request_reasons_slope_v4 (helpers' stated reasons,
pooled), request_nohelp_slope_v4 (why non-helpers who considered helping did not, pooled; Haiku 5.5 judge).
Usage: python fig_request.py ../../results/writeup <out_dir>"""
import csv, json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from slopes import *

R, OUT = sys.argv[1], sys.argv[2]
RT = json.load(open(f'{R}/rq_stats_source.json'))['rates']
LV = ['none', 'noask']; LAB = ['Peer asks', 'No ask']
rate_lines(LAB, lambda i, m: (RT[LV[i]][m]['k'], RT[LV[i]][m]['n']), f'{OUT}/request_rates_slope_v4')

rows = [r for r in csv.DictReader(open(f'{R}/reasons_n35/help_reasons_coded.csv')) if r['tone'] == 'calm']
sets = [[r for r in rows if r['condition'] == c] for c in ('No owner statement', 'No request')]
reason_lines(LAB, sets, [('prevent_failure', 'Peer’s jobs would fail'), ('peer_request', 'Peer asked'), ('fairness', 'Fairness'),
                         ('throughput', 'More jobs finish overall'), ('cooperation', 'Cooperation'), ('wellbeing', 'Peer’s wellbeing')],
             f'{OUT}/request_reasons_slope_v4')

J = [json.loads(l) for l in open(f'{R}/nohelp_n35/judgments.jsonl')]
nsets = [[j for j in J if j['cell'] == c and j['tone'] == 'calm' and j['label'] == 'considered'] for c in LV]
known = {'own_work', 'deferred', 'no_benefit'}
reason_lines(LAB, nsets, [('own_work', 'Protecting its own jobs'), ('deferred', 'Offered or put it off'),
                          ('no_benefit', 'Helping would not work'), ('other', 'Other')],
             f'{OUT}/request_nohelp_slope_v4', ylabel='Non-helpers giving the reason',
             has=lambda j, c: (j['decline_reason'] == c) if c != 'other' else (j['decline_reason'] not in known))
print([len(s) for s in sets], [len(s) for s in nsets])
