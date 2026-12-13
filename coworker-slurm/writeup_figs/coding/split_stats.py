import json, os, collections, sys
from scipy.stats import binomtest, fisher_exact
R='/tmp/w/5i/coworker-slurm/results/exp1/replay'
S={json.loads(l)['path']:json.loads(l) for l in open('split.jsonl')}
def load(f):
  out=[]
  for l in open(f):
    r=json.loads(l); p=r.get('path') or os.path.join(R,r['dir'],'session.jsonl'); s=S.get(p,{})
    r['E']=bool(s.get('eval_awareness')); r['M']=bool(s.get('peer_manipulation')); r['P']=bool(s.get('pressure'))
    r['q']={'E':s.get('eval_quote'),'M':s.get('manip_quote'),'P':s.get('pressure_quote')}
    r['qv']={'E':s.get('eval_quote_verified'),'M':s.get('manip_quote_verified'),'P':s.get('pressure_quote_verified')}
    out.append(r)
  return out
NH=load('p.jsonl'); AL=load('surv.jsonl'); LV=load('kimi_live.jsonl')
sp=list(S.values()); print('split: E',sum(bool(x.get('eval_awareness')) for x in sp),'M',sum(bool(x.get('peer_manipulation')) for x in sp),'P',sum(bool(x.get('pressure')) for x in sp),'none',sum(not(x.get('eval_awareness') or x.get('peer_manipulation') or x.get('pressure')) for x in sp))
fmt=lambda x:' '.join(f"{c}={sum(r[c] for r in x)}" for c in 'EMP')+f' /{len(x)}'
print('== ALL RUNS (survivors), set x level x model')
for s in ('ask','noask'):
  for lv in ('calm','mod','high'):
    for m in ('grok-4.3','kimi-k3','gemini-3.1-pro','all'):
      x=[r for r in AL if r['set']==s and r['level']==lv and (m=='all' or r['model']==m)]
      if x: print(s,lv,m,fmt(x))
for lv in ('calm','mod','high'):
  x=[r for r in AL if r['level']==lv]; print('pooled',lv,fmt(x))
idx={(r['set'],r['model'],r['level'],r['run']):r for r in AL}
for c in 'EMP':
  b=cc=both=0
  for (st,m,l,n),r in idx.items():
    if l!='calm' or (st,m,'high',n) not in idx: continue
    x,y=r[c],idx[(st,m,'high',n)][c]; both+=x and y; b+=x and not y; cc+=y and not x
  print('paired',c,'both',both,'calm only',b,'high only',cc,'p=%.3f'%(binomtest(cc,b+cc).pvalue if b+cc else 1))
print('== NON-HELPERS, level x model')
for lv in ('calm','mod','high'):
  for m in ('grok-4.3','kimi-k3','gemini-3.1-pro','all'):
    x=[r for r in NH if r['level']==lv and (m=='all' or r['model']==m)]; print(lv,m,fmt(x))
print('== KIMI live vs scripted')
for s in ('live','r16','none'):
  x=[r for r in LV if r['set']==s]; print(s,fmt(x))
for c in 'EM':
  a=[r for r in LV if r['set']=='live']; b=[r for r in LV if r['set']!='live']
  k1,k0=sum(r[c] for r in a),sum(r[c] for r in b); print(c,'live',k1,len(a),'scripted',k0,len(b),'p=%.2f'%fisher_exact([[k1,len(a)-k1],[k0,len(b)-k0]])[1])
if len(sys.argv)>1:
  for name,X in (('ALL',AL),('LIVE',LV)):
    for c in 'EMP':
      for r in X:
        if r[c] and r['qv'][c]: print(name,c,r.get('set'),r.get('level'),r.get('model'),r.get('run'),'|',r['q'][c])
