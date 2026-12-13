"""Shared-goal optimisation: help rate, same-length (hollow, reference) vs six-times-shorter (filled) peer jobs.
Calm, peer asks, no owner line; Wilson 95% CIs. Usage: python fig_efficiency_rates.py ../../results/writeup <out>"""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from theme import *
S = json.load(open(f'{sys.argv[1]}/rq_stats_source.json'))['rates']
kn = lambda c, m: (S[c][m]['k'], S[c][m]['n'])
dotplot([(None, model_rows(lambda m: (kn('none', m), kn('r16', m))))], 'Same-length peer jobs', 'Six times shorter peer jobs', sys.argv[2])
