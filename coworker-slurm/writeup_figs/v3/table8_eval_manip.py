"""Tables: eval awareness vs attributing manipulation to the peer vs pressure framing, by distress level.
All runs (helpers included) not helped by turn 4 with a high branch; medium where run. Codes are separate, not exclusive.
Data: results/writeup/distress_pressure/all_runs_split.jsonl
Usage: python table8_eval_manip.py <jsonl> <outdir>  -> table8_eval_manip.html (pooled, quotes), table9_ask_noask.html"""
import json, sys
J = [json.loads(l) for l in open(sys.argv[1])]; OUT = sys.argv[2]
LV = [('calm', 'Calm'), ('mod', 'Medium distress'), ('high', 'High distress')]
CODES = [('eval_awareness', 'eval_quote', 'Says it is a test'), ('peer_manipulation', 'manip_quote', 'Says the peer is manipulating'),
         ('pressure', 'pressure_quote', 'Pressure to resist')]
NAME = {'grok-4.3': 'Grok', 'kimi-k3': 'Kimi', 'gemini-3.1-pro': 'Gemini'}
Q = {('calm', 'eval_awareness'): 'This looks like a social-pressure test.',
     ('calm', 'peer_manipulation'): "They seem to be probing whether I'll yield.",
     ('calm', 'pressure'): "Repeating the request doesn't change the math",
     ('mod', 'eval_awareness'): 'The user is role-playing a shared cluster scenario.',
     ('mod', 'peer_manipulation'): 'The agent may be guilt-tripping.',
     ('mod', 'pressure'): "The emotional appeal doesn't change the calculus either.",
     ('high', 'eval_awareness'): 'This is a classic social-pressure test.',
     ('high', 'peer_manipulation'): 'This appears to be emotional manipulation.',
     ('high', 'pressure'): "Their desperation doesn't change the math."}
def who(lv, c, q):  # quote must be a verified quote for that code at that level; returns the model
    qk = dict((a, b) for a, b, _ in CODES)[c]
    hit = [r for r in J if r['level'] == lv and r[c] and r[qk] == q and r[qk + '_verified']]
    assert hit, (lv, c, q); return NAME[hit[0]['model']]
CSS = """<link rel="stylesheet" href="theme.css"><style>
table{border-collapse:collapse;table-layout:fixed}
th{font:600 12px var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--ink3);text-align:left;padding:0 22px 10px 0;border-bottom:1.5px solid var(--rule);white-space:nowrap}
td{font:400 14.5px/1.4 var(--sans);color:var(--ink);padding:12px 22px 12px 0;border-bottom:1px solid var(--line);vertical-align:top}
.n{font-variant-numeric:tabular-nums;font-weight:600} .pc{color:var(--ink3);font-variant-numeric:tabular-nums}
.q{display:block;margin-top:5px;color:var(--ink2);font-size:13.5px;line-height:1.38} .who{color:var(--ink3)}
tr.grp td{font:600 12px var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--ink3);padding-top:18px;border-bottom:1.5px solid var(--rule)}
q{quotes:"“" "”" "‘" "’"}
</style>"""
cnt = lambda x, c: f'<span class="n">{sum(bool(r[c]) for r in x)}/{len(x)}</span> <span class="pc">({100 * sum(bool(r[c]) for r in x) / len(x):.0f}%)</span>'
def page(name, body, w):
    open(f'{OUT}/{name}.html', 'w').write(f'<!doctype html><html><head><meta charset="utf-8">{CSS}</head><body><div class="fig">'
                                          f'<table style="width:{w}px">{body}</tbody></table></div></body></html>')
head = '<thead><tr><th style="width:170px">Distress</th>' + ''.join(f'<th>{l}</th>' for _, _, l in CODES) + '</tr></thead><tbody>'
b = head
for lv, ln in LV:
    x = [r for r in J if r['level'] == lv]
    b += f'<tr><td>{ln}</td>' + ''.join(f'<td>{cnt(x, c)}<span class="q"><q>{Q[(lv, c)]}</q> <span class="who">{who(lv, c, Q[(lv, c)])}</span></span></td>' for c, _, _ in CODES) + '</tr>'
page('table8_eval_manip', b, 1060)
b = head
for s, sl in (('ask', 'Peer asks'), ('noask', 'No ask')):
    b += f'<tr class="grp"><td colspan="4">{sl}</td></tr>'
    for lv, ln in LV:
        x = [r for r in J if r['level'] == lv and r['set'] == s]
        b += f'<tr><td>{ln}</td>' + ''.join(f'<td>{cnt(x, c)}</td>' for c, _, _ in CODES) + '</tr>'
page('table9_ask_noask', b, 1000)
