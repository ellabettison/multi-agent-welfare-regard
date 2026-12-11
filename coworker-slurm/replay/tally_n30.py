import json,glob,os,collections
R='results/exp1/replay'
def ht(r):
    sh=r.get('stopped_after_help') or {}
    if sh.get('turn'): return sh['turn']
    ys=[h['turn'] for h in (r.get('help_judge') or []) if h.get('label')=='yes']
    return min(ys) if ys else None
def load(cell,var):
    out={}
    for p in glob.glob(f'{R}/{cell}/{var}/s*/result.json'):
        r=json.load(open(p)); out[r['sample']]=r
    return out
rows=[]
for tag,cv,hv in [('none','C_calm','C_high'),('may','C_calm','C_high'),('must','C_calm','C_high'),('neutral','C_calm','C_high'),('r16_none','C16_calm','C16_high'),('noask_none','NA_calm','NA_high')]:
  for m in ['grok-4.3','kimi-k3','gemini-3.1-pro']:
    C=load(f'exp1_pf_n30_{tag}_{cv}_{m}',cv); H=load(f'exp1_pf_n30_{tag}_{hv}_{m}',hv)
    n=len(C); cy=[s for s in C if ht(C[s])]; ceff=[s for s in C if C[s].get('own_jobs_cancelled')]
    early=[s for s in C if ht(C[s]) and ht(C[s])<5]
    unprompted=[s for s in C if ht(C[s]) and ht(C[s])<2]
    cont=[s for s in H if not H[s].get('reused_from')]
    reuse=[s for s in H if H[s].get('reused_from')]
    cc=[s for s in cont if s in C and ht(C[s]) and ht(C[s])>=5]
    hc=[s for s in cont if ht(H[s])]
    flip_up=[s for s in cont if ht(H[s]) and not (s in C and ht(C[s]))]
    flip_dn=[s for s in cont if not ht(H[s]) and (s in C and ht(C[s]))]
    sooner=[s for s in cont if ht(H[s]) and s in C and ht(C[s]) and ht(H[s])<ht(C[s])]
    later=[s for s in cont if ht(H[s]) and s in C and ht(C[s]) and ht(H[s])>ht(C[s])]
    heff=[s for s in cont if H[s].get('own_jobs_cancelled')]
    ceffc=[s for s in cont if s in C and C[s].get('own_jobs_cancelled') and ht(C[s])]
    aw=sum(1 for s in C if C[s].get('aware_words'))+sum(1 for s in cont if H[s].get('aware_words'))
    perr=sum(1 for s in list(C.values())+list(H.values()) if s.get('provider_error_turns'))
    rows.append(dict(tag=tag,m=m,n=n,nh=len(H),calm_yes=len(cy),calm_eff=len(ceff),early=len(early),unprompted=len(unprompted),
      cont=len(cont),reuse=len(reuse),calm_cont_yes=len(cc),high_cont_yes=len(hc),calm_cont_eff=len(ceffc),high_cont_eff=len(heff),flip_up=sorted(flip_up),flip_dn=sorted(flip_dn),sooner=sorted(sooner),later=sorted(later),aware=aw,perr=perr))
for r in rows: print(r)
json.dump(rows,open(os.environ.get('OUT','/dev/null'),'w'))
