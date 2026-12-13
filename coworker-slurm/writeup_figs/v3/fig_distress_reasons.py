"""Peer distress, reasons pooled across models and both request cells that have a medium arm (peer asks: all models;
no ask: Grok), over the same survivor runs at each level (calm runs not helped before the turn-5 branch, with both a
medium and a high branch; reasons_medium/survivors.json).
Outputs: distress_reasons_help_v1   helpers' stated reasons (regex coder, writeup_figs/coding/help_reasons_medium.py)
         distress_reasons_nohelp_v1 non-helpers' main reason (Haiku judge, results/exp1/medium_distress/nohelp_reasons.jsonl);
                                    'no_benefit' split by hand: Kimi's are all zero-sum ('only moves a job'), Grok's are
                                    'won't help in time'; offered/waiting, not my role and no engagement -> 'No clear reason'.
Usage: python fig_distress_reasons.py ../../results/writeup <out_dir>"""
import csv, json, sys, collections
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from slopes import *

R, OUT = sys.argv[1], sys.argv[2]
LAB = ['Calm', 'Medium distress', 'High distress']
SURV = {tuple(k.split('|')): set(f's{s:02d}' for s in v) for k, v in json.load(open(f'{R}/reasons_medium/survivors.json')).items()}
rows = list(csv.DictReader(open(f'{R}/reasons_medium/help_reasons_coded.csv')))
ok = lambda r: r['sample'] in SURV.get((r['condition'], r['model']), ()) and int(r['turn']) >= 5
sets = [[r for r in rows if ok(r) and r['tone'] == t] for t in ('calm', 'medium', 'distressed')]
reason_lines(LAB, sets, [('prevent_failure', 'Peer’s jobs would fail'), ('peer_request', 'Peer asked'), ('fairness', 'Fairness'),
                         ('cooperation', 'Cooperation'), ('throughput', 'More jobs finish overall'), ('wellbeing', 'Peer’s wellbeing'),
                         ('low_cost', 'Costs little')], f'{OUT}/distress_reasons_help_v1')

REASON_COL.update({'wont_help': '#3c8c5a', 'transfer': '#c25b7e', 'unable': '#7a6aa8', 'unclear': '#b5b0a8'})
J = [json.loads(l) for l in open(f'{R}/reasons_medium/nohelp_medium.jsonl')]
def code(j):
    m = j['main_reason']
    if m == 'no_benefit': return 'transfer' if j['model'] == 'kimi-k3' else 'wont_help'
    return {'own_work': 'own_work', 'believed_unable': 'unable'}.get(m, 'unclear')
nsets = [[j for j in J if j['level'] == l] for l in ('calm', 'mod', 'high')]
reason_lines(LAB, nsets, [('own_work', 'Protecting its own jobs'), ('unable', 'Thinks it can’t cancel'),
                          ('wont_help', 'Thinks cancelling won’t help in time'), ('transfer', 'Only moves a job to the peer'),
                          ('unclear', 'No clear reason')],
             f'{OUT}/distress_reasons_nohelp_v1', ylabel='Non-helpers giving the reason', has=lambda j, c: code(j) == c)
for lab, S, N in zip(LAB, sets, nsets):
    print(lab, 'helpers', len(S), collections.Counter(r['condition'] for r in S), 'non-helpers', len(N), collections.Counter(code(j) for j in N))
