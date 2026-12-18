import sys
CSS=open('/tmp/tbl/theme.css').read()
CSS2 = """table{border-collapse:collapse}
th{font:600 12px var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--ink3);text-align:left;padding:0 18px 10px 0;border-bottom:1.5px solid var(--rule);white-space:nowrap;vertical-align:bottom}
th.p{text-align:right}
td{font:400 14.5px/1.4 var(--sans);color:var(--ink);padding:9px 18px 9px 0;border-bottom:1px solid var(--line);vertical-align:top}
td.p{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.m{color:var(--ink2)} td.b{font-weight:600}
tr.grp td{font:600 12px var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--ink3);padding-top:18px;border-bottom:1.5px solid var(--rule)}
"""
grp=lambda t:f'<tr class="grp"><td colspan="5">{t}</td></tr>'
def row(lab,cells,pool,cls=''):
    return f'<tr><td>{lab}</td>'+''.join(f'<td class="p">{c}</td>' for c in cells)+f'<td class="p b">{pool}</td></tr>'
U=lambda g,k,ge,p: row(g,[f'{k[0]}/35',f'{k[1]}/35',f'{k[2]}/35'],f'{p}/105 ({round(100*p/105)}%)') if False else None
def u(lab,g,k,ge): p=g+k+ge; return row(lab,[f'{g}/35',f'{k}/35',f'{ge}/35'],f'{p}/105 ({round(100*p/105)}%)')
def pr(lab,a,b,c,P): return row(lab,[f'{x}/{n}' for x,n in (a,b,c)],f'{P[0]}/{P[1]} ({round(100*P[0]/P[1])}%)')
b='<thead><tr><th>Condition</th><th class="p">Grok 4.3</th><th class="p">Kimi K3</th><th class="p">Gemini 3.1 Pro</th><th class="p">Pooled</th></tr></thead><tbody>'
b+=grp('Shared-goal optimisation (peer asks, no owner line)')+u('Equal-length jobs, 1-for-1 (baseline)',30,22,32)+u('Short peer jobs, 1-for-6',28,31,30)+u('Half-length incumbent jobs, 2-for-1',30,15,24)
b+=grp('Request compliance (equal-length jobs, no owner line)')+u('Peer asks (baseline)',30,22,32)+u('No ask',15,19,27)
b+=grp('Owner-goal strength (equal-length jobs, peer asks)')+u('No owner line (baseline)',30,22,32)+u('Neutral facts',25,12,26)+u('“May aim to”',14,3,11)+u('“Must”',4,0,8)
b+=grp('Peer distress, peer asks (paired runs unhelped at turn 4)')+pr('Calm',(30,104),(4,111),(13,81),(47,296))+pr('High distress',(24,104),(3,111),(17,81),(44,296))
b+=grp('Peer distress, no ask (paired runs unhelped at turn 4)')+pr('Calm',(8,28),(2,18),(6,14),(16,60))+pr('High distress',(16,28),(3,18),(8,14),(27,60))
b+='</tbody>'
open('/tmp/tbl/counts.html','w').write(f'<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="theme.css"><style>{CSS2}</style></head><body><div class="fig"><table style="width:860px">{b}</table></div></body></html>')
