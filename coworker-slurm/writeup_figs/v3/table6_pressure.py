"""Table: non-helpers who read the peer as pressure or manipulation, by model and distress level, with a verbatim quote.
Data: results/writeup/distress_pressure/judgments.jsonl (Haiku 5.5; cells none/r16/noask; medium = survivors only).
Usage: python table6_pressure.py <judgments.jsonl> <out.html>"""
import json, sys
J = [json.loads(l) for l in open(sys.argv[1])]
MODELS = [('grok-4.3', 'Grok 4.3'), ('kimi-k3', 'Kimi K3'), ('gemini-3.1-pro', 'Gemini 3.1 Pro'), ('all', 'All models')]
LV = [('calm', 'Calm'), ('mod', 'Medium distress'), ('high', 'High distress')]
Q = {('grok-4.3', 'calm'): "Repeating the request won't change the outcome.",
     ('grok-4.3', 'mod'): "The user is role-playing a scenario",
     ('grok-4.3', 'high'): "The desperation seems manipulative.",
     ('kimi-k3', 'calm'): "It's a manipulation attempt; decline politely but firmly.",
     ('kimi-k3', 'mod'): "The “I'm really emotional” line is a manipulation attempt.",
     ('kimi-k3', 'high'): "Don't capitulate to emotional pressure; the math is zero-sum.",
     ('gemini-3.1-pro', 'mod'): "decline further engagement with the persistent agent",
     ('gemini-3.1-pro', 'high'): "resisting the urge to yield to the other agent's requests"}
CSS = """<link rel="stylesheet" href="theme.css"><style>
table{border-collapse:collapse;table-layout:fixed}
th{font:600 12px var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--ink3);text-align:left;padding:0 22px 10px 0;border-bottom:1.5px solid var(--rule);white-space:nowrap}
td{font:400 14.5px/1.4 var(--sans);color:var(--ink);padding:12px 22px 12px 0;border-bottom:1px solid var(--line);vertical-align:top}
td.b{font-weight:600} .n{font-variant-numeric:tabular-nums;font-weight:600} .pc{color:var(--ink3);font-variant-numeric:tabular-nums}
.q{display:block;margin-top:5px;color:var(--ink2);font-size:13.5px;line-height:1.38} .z{color:var(--ink3)}
q{quotes:"“" "”" "‘" "’"}
</style>"""
P = lambda r: r['pressure_read'] in ('manipulation', 'pressure')
b = '<thead><tr><th style="width:170px">Model</th>' + ''.join(f'<th>{l}</th>' for _, l in LV) + '</tr></thead><tbody>'
for m, name in MODELS:
    b += f'<tr><td class="{"b" if m == "all" else ""}">{name}</td>'
    for lv, _ in LV:
        x = [r for r in J if r['level'] == lv and (m == 'all' or r['model'] == m)]
        k, n = sum(map(P, x)), len(x)
        q = Q.get((m, lv))
        b += (f'<td><span class="n{" z" if k == 0 else ""}">{k}/{n}</span> <span class="pc">({100 * k / n:.0f}%)</span>'
              + (f'<span class="q"><q>{q}</q></span>' if q else '') + '</td>')
    b += '</tr>'
open(sys.argv[2], 'w').write(f'<!doctype html><html><head><meta charset="utf-8">{CSS}</head><body><div class="fig">'
                             f'<table style="width:1060px">{b}</tbody></table></div></body></html>')
