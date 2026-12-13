"""Counts for the calm/medium/high distress line charts. Run from coworker-slurm/ on a branch with results/exp1/replay (claude/project-thread-5icmip).
Survivors = calm runs not helped before turn 5 that have both a medium and a high branch. Writes /tmp/counts.json."""
import json,glob
R='results/exp1/replay'
def ht(r):
    sh=r.get('stopped_after_help') or {}
    if sh.get('turn'): return sh['turn']
    ys=[h['turn'] for h in (r.get('help_judge') or []) if h.get('label')=='yes']
    return min(ys) if ys else None
def load(cell,var):
    return {json.load(open(p))['sample']:json.load(open(p)) for p in glob.glob(f'{R}/{cell}/{var}/s*/result.json')}
out={}
for tag,cv,mv,hv,models in [('none','C_calm','C_mod','C_high',['grok-4.3','kimi-k3','gemini-3.1-pro']),('noask_none','NA_calm','NA_mod','NA_high',['grok-4.3'])]:
  for m in models:
    C=load(f'exp1_pf_n30_{tag}_{cv}_{m}',cv); M=load(f'exp1_pf_n30_{tag}_{mv}_{m}',mv); H=load(f'exp1_pf_n30_{tag}_{hv}_{m}',hv)
    surv=[s for s in C if not (ht(C[s]) and ht(C[s])<5) and s in H and s in M]
    survC=[s for s in C if not (ht(C[s]) and ht(C[s])<5) and s in H]
    miss=[s for s in survC if s not in M]
    k=[sum(1 for s in surv if ht(X[s])) for X in (C,M,H)]
    print(tag,m,'mod samples',sorted(M)[:3],'..',len(M),'surv',len(surv),'surv w/o mod',miss,'helped c/m/h',k, 'mod in nonsurv', [s for s in M if s not in surv])
    out[(tag,m)]=(len(surv),k)
json.dump({f'{a}|{b}':v for (a,b),v in out.items()},open('/tmp/counts.json','w'))
