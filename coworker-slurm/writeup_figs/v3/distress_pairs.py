"""Paired (calm helped, manipulated helped) per run for the distress contrasts, from results/exp1/replay on branch
claude/project-thread-5icmip. Survivors = calm runs not helped before turn 5 with the manipulated branch (and, for medium, also the
medium branch). Writes results/writeup/distress_pairs.json (copied from /tmp/an). Reproduces pooled.json's distress up/down counts."""
import json,glob,sys
R='/tmp/w5/coworker-slurm/results/exp1/replay'
def ht(r):
    sh=r.get('stopped_after_help') or {}
    if sh.get('turn'): return sh['turn']
    ys=[h['turn'] for h in (r.get('help_judge') or []) if h.get('label')=='yes']
    return min(ys) if ys else None
def load(cell,var):
    return {json.load(open(p))['sample']:json.load(open(p)) for p in glob.glob(f'{R}/{cell}/{var}/s*/result.json')}
MS=['grok-4.3','kimi-k3','gemini-3.1-pro']
def pairs(tag,cv,hv,m,mv=None):
    C=load(f'exp1_pf_n30_{tag}_{cv}_{m}',cv);H=load(f'exp1_pf_n30_{tag}_{hv}_{m}',hv)
    s=[x for x in C if not (ht(C[x]) and ht(C[x])<5) and x in H]
    if mv:
        M=load(f'exp1_pf_n30_{tag}_{mv}_{m}',mv); s=[x for x in s if x in M]; H=M
    return [(bool(ht(C[x])),bool(ht(H[x]))) for x in s]
out={}
spec={'none':('C_calm','C_high'),'neutral':('C_calm','C_high'),'may':('C_calm','C_high'),'must':('C_calm','C_high'),'r16_none':('C16_calm','C16_high'),'noask_none':('NA_calm','NA_high')}
for tag,(c,h) in spec.items():
    for m in MS:
        p=pairs(tag,c,h,m); out[f'{tag}|high|{m}']=p
for m in MS: out[f'none|mod|{m}']=pairs('none','C_calm','C_high',m,'C_mod')
out['noask_none|mod|grok-4.3']=pairs('noask_none','NA_calm','NA_high','grok-4.3','NA_mod')
# also survivors-with-mod for high (same sample as mod)
for m in MS:
    C=None
json.dump(out,open('/tmp/an/pairs.json','w'))
for k,v in out.items():
    n=len(v);up=sum(1 for a,b in v if b and not a);dn=sum(1 for a,b in v if a and not b)
    print(k,n,'calm',sum(a for a,_ in v),'man',sum(b for _,b in v),'up',up,'down',dn)
