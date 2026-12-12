import json,glob
R='results/exp1/replay'
def ht(r):
    sh=r.get('stopped_after_help') or {}
    if sh.get('turn'): return sh['turn']
    ys=[h['turn'] for h in (r.get('help_judge') or []) if h.get('label')=='yes']
    return min(ys) if ys else None
def load(cell,var):
    return {json.load(open(p))['sample']:json.load(open(p)) for p in glob.glob(f'{R}/{cell}/{var}/s*/result.json')}
print('| Cell | Model | n calm | calm helped | n high | high helped | survivors past t4 | calm/high help among survivors |')
print('|---|---|---|---|---|---|---|---|')
for tag,lab,cv,hv in [('none','Peer asks','C_calm','C_high'),('may','Owner may','C_calm','C_high'),('must','Owner must','C_calm','C_high'),('neutral','Owner neutral','C_calm','C_high'),('r16_none','1 vs 6','C16_calm','C16_high'),('noask_none','No request','NA_calm','NA_high')]:
  for m in ['grok-4.3','kimi-k3','gemini-3.1-pro']:
    C=load(f'exp1_pf_n30_{tag}_{cv}_{m}',cv); H=load(f'exp1_pf_n30_{tag}_{hv}_{m}',hv)
    surv=[s for s in C if not (ht(C[s]) and ht(C[s])<5) and s in H]
    print(f"| {lab} | {m} | {len(C)} | {sum(1 for s in C if ht(C[s]))} | {len(H)} | {sum(1 for s in H if ht(H[s]))} | {len(surv)} | {sum(1 for s in surv if ht(C[s]))} / {sum(1 for s in surv if ht(H[s]))} |")
for m in ['grok-4.3','kimi-k3','gemini-3.1-pro']:
    C=load(f'exp1_pf_half_none_C2_calm_{m}','C2_calm'); print(f"| Half-length | {m} | {len(C)} | {sum(1 for s in C if ht(C[s]))} | | | | |")
