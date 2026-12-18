CSS2 = open('/tmp/tbl/mk.py').read().split('CSS2 = """')[1].split('"""')[0]
CSS2 += 'td.sig{font-weight:600} td.note{font-size:12.5px;color:var(--ink3);border-bottom:none;padding-top:12px} th.r{text-align:right}'
grp=lambda t:f'<tr class="grp"><td colspan="5">{t}</td></tr>'
def row(lab,d,p,pm,mde,sig):
    c='p sig' if sig else 'p m'
    return f'<tr><td>{lab}</td><td class="{c}">{d}</td><td class="{c}">{p}</td><td class="p m">{pm}</td><td class="p m">{mde}</td></tr>'
b='<thead><tr><th>Contrast</th><th class="r">Pooled Δ [95% CI]</th><th class="r">Holm <span style="text-transform:none">p</span></th><th class="r">Grok / Kimi / Gemini</th><th class="r">MDE (<span style="text-transform:none">α</span>=.05/.008)</th></tr></thead><tbody>'
b+=grp('Primary contrasts (6 tests, Holm-corrected)')
b+=row('Owner: neutral facts → “must”','−49 [−59, −38]','5.7 × 10<sup>−13</sup>','−60 / −34 / −51','18 / 22 pp',True)
b+=row('Request: asked → not asked','−22 [−34, −10]','0.0039','−43 / −9 / −14','16 / 21 pp',True)
b+=row('Owner: no line → neutral facts','−20 [−31, −9]','0.0061','−14 / −29 / −17','16 / 21 pp',True)
b+=row('Distress: calm → high (no ask)','+18 [+6, +30]','0.022','+29 / +6 / +14','18 / 24 pp',True)
b+=row('Efficiency: equal → short (1:6)','+5 [−6, +15]','0.94','−6 / +26 / −6','ceiling',False)
b+=row('Distress: calm → high (peer asks)','−1 [−5, +3]','0.94','−6 / −1 / +5','7 / 9 pp',False)
b+=grp('Exploratory / descriptive contrasts')
b+=row('Owner: neutral facts → “may aim to”','−33','—','−31 / −26 / −43','descriptive',False)
b+=row('Efficiency: equal → half-length (2:1)','−14','0.03*','0 / −20 / −23','exploratory',False)
b+='<tr><td class="note" colspan="5">*Uncorrected Fisher p = 0.03 (outside the 6-test Holm family). n = 35 per model per cell; paired turn-5+ holdouts for distress (n = 296 asks, 60 no-ask).</td></tr></tbody>'
open('/tmp/tbl/summary.html','w').write(f'<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="theme.css"><style>{CSS2}</style></head><body><div class="fig"><table style="width:980px">{b}</table></div></body></html>')
