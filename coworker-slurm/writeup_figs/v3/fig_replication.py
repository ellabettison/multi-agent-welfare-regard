"""Replication: scripted peer (hollow; short peer jobs, peer asks, calm, n=35/model) vs live peer (filled; both seats
live, original 1-vs-6 setup, n=20 pairs/model, results/pair/orig_pilot + orig_n1_sah). Wilson 95% CIs.
Usage: python fig_replication.py ../../results/writeup <out>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *
S = json.load(open(f'{sys.argv[1]}/rq_stats_source.json'))['rates']['r16']
LIVE = {'grok-4.3': (0, 20), 'kimi-k3': (15, 20), 'gemini-3.1-pro': (18, 20)}
LIVE['all'] = (sum(v[0] for v in LIVE.values()), 60)
dotplot([(None, model_rows(lambda m: ((S[m]['k'], S[m]['n']), LIVE[m])))], 'Scripted peer', 'Live peer', sys.argv[2])
