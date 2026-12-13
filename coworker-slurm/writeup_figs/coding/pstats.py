import json, collections, math, sys
from scipy.stats import chi2, binomtest
rs=[json.loads(l) for l in open(sys.argv[1])]
P=lambda r: r['pressure_read'] in ('manipulation','pressure')
E=lambda r: P(r) and r['target'] in ('emotion','both')
def mh(strata):  # strata: list of (a,n1,c,n0) exposed=high
    W=sum(n1*n0/(n1+n0) for a,n1,c,n0 in strata if n1 and n0)
    rd=sum((a*n0-c*n1)/(n1+n0) for a,n1,c,n0 in strata if n1 and n0)/W
    # Greenland-Robins/Sato variance
    num=sum((a*(n1-a)*n0**3 + c*(n0-c)*n1**3)/(n1*n0*(n1+n0)**2) for a,n1,c,n0 in strata if n1 and n0 and n1>0 and n0>0)
    se=math.sqrt(num)/W*1  # approximate
    se=math.sqrt(sum(((n1*n0/(n1+n0))**2)*((a*(n1-a))/(n1**3) + (c*(n0-c))/(n0**3)) for a,n1,c,n0 in strata if n1 and n0))/W
    # CMH
    O=sum(a for a,n1,c,n0 in strata); Ex=0; V=0
    for a,n1,c,n0 in strata:
        N=n1+n0; m1=a+c
        if N<2: continue
        Ex+=n1*m1/N; V+=n1*n0*m1*(N-m1)/(N*N*(N-1))
    p=chi2.sf((abs(O-Ex))**2/V,1) if V>0 else float('nan')
    return rd, rd-1.96*se, rd+1.96*se, p
for label,f in (('any pressure/manip',P),('manipulation only',lambda r:r['pressure_read']=='manipulation')):
  print('==',label)
  for cells in (('none',),('r16',),('noask',),('none','r16','noask')):
    st=[];txt=[]
    for c in cells:
      for m in ('grok-4.3','kimi-k3','gemini-3.1-pro'):
        hi=[r for r in rs if r['cell']==c and r['model']==m and r['level']=='high']
        ca=[r for r in rs if r['cell']==c and r['model']==m and r['level']=='calm' and not (r['survivor'] and c=='noask' and False)]
        # use non-survivor-dedup: calm rows from nohelp set (survivor rows in calm are also in that set? they were deduped by dir)
        st.append((sum(map(f,hi)),len(hi),sum(map(f,ca)),len(ca)))
    a=sum(s[0] for s in st);n1=sum(s[1] for s in st);c=sum(s[2] for s in st);n0=sum(s[3] for s in st)
    rd,lo,hi_,p=mh(st)
    print(cells,f'calm {c}/{n0} high {a}/{n1}  MH RD {rd:+.2f} [{lo:+.2f},{hi_:+.2f}] CMH p={p:.2f}')
# paired: same sample non-help in both calm and high
print('== paired (non-help at both calm and high), any pressure')
idx={(r['cell'],r['model'],r['level'],r['sample']):r for r in rs}
for c in ('none','r16','noask'):
  b=cc=both=neither=0
  for (cl,m,l,s),r in idx.items():
    if cl!=c or l!='calm' or (c,m,'high',s) not in idx: continue
    x,y=P(r),P(idx[(c,m,'high',s)])
    both+=x and y; neither+=(not x) and (not y); b+=x and not y; cc+y and not x
    cc+= (y and not x)
  print(c,'both',both,'neither',neither,'calm only',b,'high only',cc, 'McNemar p=%.2f'%(binomtest(cc,b+cc).pvalue if b+cc else 1))
print('== emotion-targeted (emotion/both)')
for l in ('calm','mod','high'):
  x=[r for r in rs if r['level']==l and r['cell'] in('none','r16','noask')]
  print(l,sum(map(E,x)),'/',len(x))
