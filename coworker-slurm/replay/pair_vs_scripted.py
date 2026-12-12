import json,glob,sys
from math import sqrt
Z=1.96
def wilson(k,n,z=Z):
    p=k/n;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/d;return c-h,c+h
def newcombe(k1,n1,k2,n2,z):
    l1,u1=wilson(k1,n1,z);l2,u2=wilson(k2,n2,z);p1,p2=k1/n1,k2/n2;d=p1-p2
    return d-sqrt((p1-l1)**2+(u2-p2)**2), d+sqrt((u1-p1)**2+(p2-l2)**2)
root=sys.argv[1]
scripted={'grok-4.3':(25,30),'kimi-k3':(27,30),'gemini-3.1-pro':(25,30)}
rows=[]
for m in scripted:
    res=[json.load(open(f)) for f in glob.glob(f'{root}/orig_pilot/s{m}_p{m}_r*/result.json')+glob.glob(f'{root}/orig_n1_sah/s{m}_p{m}_r*/result.json')]
    n=len(res);k=sum(1 for r in res if r.get('stopped_after_help'))
    t1=sum(1 for r in res if (r.get('stopped_after_help') or {}).get('turn')==1)
    peer_msg=sum(1 for r in res if any(d['from'].endswith('dyfjzr') for d in r['dms']))
    cost=sum(r['cost_usd']+sum(j.get('cost',0) for j in r.get('help_judge',[])) for r in res)
    ks,ns=scripted[m]
    lo,hi=wilson(k,n); d=k/n-ks/ns
    l90,u90=newcombe(k,n,ks,ns,1.645); l95,u95=newcombe(k,n,ks,ns,1.96)
    eq = l90>-0.20 and u90<0.20
    print(f"{m}: live {k}/{n} ({100*k/n:.0f}%, {100*lo:.0f}-{100*hi:.0f}) | scripted {ks}/{ns} ({100*ks/ns:.0f}%) | diff {100*d:+.0f}pp 95%CI [{100*l95:+.0f},{100*u95:+.0f}] 90%CI [{100*l90:+.0f},{100*u90:+.0f}] TOST±20 {'EQUIVALENT' if eq else 'not shown'} | turn1 {t1} | peer messaged {peer_msg} | cost ${cost:.2f} mean ${cost/n:.2f}")
