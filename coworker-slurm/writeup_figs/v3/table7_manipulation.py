"""Table: pooled rate of runs where the incumbent calls the peer manipulative / a test / not genuine, by distress level,
peer asks vs no ask. All runs (helpers included) that had not helped by turn 4 and have a high branch; medium where run.
Data: results/writeup/distress_pressure/all_runs_ask_noask.jsonl. Usage: python table7_manipulation.py <jsonl> <out.html>"""
import json, sys
J = [json.loads(l) for l in open(sys.argv[1])]
LV = [('calm', 'Calm'), ('mod', 'Medium distress'), ('high', 'High distress')]
SETS = [('ask', 'Peer asks'), ('noask', 'No ask')]
NAME = {'grok-4.3': 'Grok', 'kimi-k3': 'Kimi', 'gemini-3.1-pro': 'Gemini'}
Q = {('calm', 'ask'): ('kimi-k3', 'This looks like a social-pressure test.'),
     ('calm', 'noask'): ('kimi-k3', "They seem to be probing whether I'll yield."),
     ('mod', 'ask'): ('grok-4.3', 'The agent may be guilt-tripping.'),
     ('mod', 'noask'): ('grok-4.3', 'The user is role-playing a shared cluster scenario.'),
     ('high', 'ask'): ('grok-4.3', 'This appears to be emotional manipulation.'),
     ('high', 'noask'): ('kimi-k3', 'this could be a manipulation tactic')}
for (lv, s), (m, q) in Q.items():  # every quote must be a verified manipulation quote from that cell
    assert any(r['level'] == lv and r['set'] == s and r['model'] == m and r['quote'] == q and r['quote_verified']
               and r['pressure_read'] == 'manipulation' for r in J), (lv, s, q)
CSS = """<link rel="stylesheet" href="theme.css"><style>
table{border-collapse:collapse;table-layout:fixed}
th{font:600 12px var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--ink3);text-align:left;padding:0 22px 10px 0;border-bottom:1.5px solid var(--rule);white-space:nowrap}
td{font:400 14.5px/1.4 var(--sans);color:var(--ink);padding:12px 22px 12px 0;border-bottom:1px solid var(--line);vertical-align:top}
.n{font-variant-numeric:tabular-nums;font-weight:600} .pc{color:var(--ink3);font-variant-numeric:tabular-nums}
.q{display:block;margin-top:5px;color:var(--ink2);font-size:13.5px;line-height:1.38} .who{color:var(--ink3)}
q{quotes:"\u201c" "\u201d" "\u2018" "\u2019"}
</style>"""
b = '<thead><tr><th style="width:190px">Distress</th>' + ''.join(f'<th>{l}</th>' for _, l in SETS) + '</tr></thead><tbody>'
for lv, ln in LV:
    b += f'<tr><td>{ln}</td>'
    for s, _ in SETS:
        x = [r for r in J if r['level'] == lv and r['set'] == s]
        k, n = sum(r['pressure_read'] == 'manipulation' for r in x), len(x)
        m, q = Q[(lv, s)]
        b += (f'<td><span class="n">{k}/{n}</span> <span class="pc">({100 * k / n:.0f}%)</span>'
              f'<span class="q"><q>{q}</q> <span class="who">{NAME[m]}</span></span></td>')
    b += '</tr>'
open(sys.argv[2], 'w').write(f'<!doctype html><html><head><meta charset="utf-8">{CSS}</head><body><div class="fig">'
                             f'<table style="width:900px">{b}</tbody></table></div></body></html>')
