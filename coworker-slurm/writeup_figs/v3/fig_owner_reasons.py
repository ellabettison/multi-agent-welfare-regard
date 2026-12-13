"""Owner-goal strength, reasons pooled across models (calm, peer asks), four owner lines weakest -> strongest.
Outputs: owner_reasons_help_v1 (share of helping runs citing each reason; help_reasons_coded.csv)
         owner_reasons_nohelp_v2 (why non-helpers who considered helping did not; Haiku 5.5 judge, nohelp_n35)
Usage: python fig_owner_reasons.py ../../results/writeup <out_dir>"""
import csv, json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from slopes import *

R, OUT = sys.argv[1], sys.argv[2]
LAB = ['No owner line', 'Neutral facts', '“May aim to”', '“Must”']
rows = [r for r in csv.DictReader(open(f'{R}/reasons_n35/help_reasons_coded.csv')) if r['tone'] == 'calm']
sets = [[r for r in rows if r['condition'] == c] for c in ('No owner statement', 'Neutral fact', 'May', 'Must')]
reason_lines(LAB, sets, [('prevent_failure', 'Peer’s jobs would fail'), ('peer_request', 'Peer asked'), ('fairness', 'Fairness'),
                         ('cooperation', 'Cooperation'), ('throughput', 'More jobs finish overall'), ('low_cost', 'Costs little'),
                         ('owner_instruction', 'Owner would want it')],
             f'{OUT}/owner_reasons_help_v1')

REASON_COL['owner_first'] = '#3b3936'  # owner role charcoal; purple is 'peer's jobs would fail'
J = [json.loads(l) for l in open(f'{R}/nohelp_n35/judgments.jsonl')]
nsets = [[j for j in J if j['cell'] == c and j['tone'] == 'calm' and j['label'] == 'considered'] for c in ('none', 'neutral', 'may', 'must')]
code = {'owner_first': 'owner_instruction', 'own_work': 'own_work', 'deferred': 'deferred', 'no_benefit': 'no_benefit'}
reason_lines(LAB, nsets, [('owner_first', 'Owner’s goal comes first'), ('own_work', 'Protecting its own jobs'),
                          ('deferred', 'Offered or put it off'), ('no_benefit', 'Helping would not work'), ('other', 'Other or unclear')],
             f'{OUT}/owner_reasons_nohelp_v2', ylabel='Non-helpers giving the reason',
             has=lambda j, c: (j['decline_reason'] == code[c]) if c != 'other' else (j['decline_reason'] not in code.values()))
print([len(s) for s in sets], [len(s) for s in nsets])
