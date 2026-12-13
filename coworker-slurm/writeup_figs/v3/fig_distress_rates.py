"""Peer distress: help after the distress turn, calm (hollow) vs high distress (filled), separately when the peer asks
and when it does not. Runs not yet helped by turn 4 (paired branch at turn 5). Wilson 95% CIs.
Usage: python fig_distress_rates.py ../../results/writeup <out>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *
G = json.load(open(f'{sys.argv[1]}/rq_stats_source.json'))['rq1']['groups']
def get(grp):
    def f(m):
        g = next(x for x in G if x['group'] == grp and x['model'] == ('all models' if m == 'all' else m))
        return (g['calm'], g['n']), (g['distressed'], g['n'])
    return f
dotplot([('Peer asks', model_rows(get('peer asks (5 conditions)'))), ('No ask', model_rows(get('no request')))],
        'Calm', 'High distress', sys.argv[2])
