"""Judge input: one candidate turn of one run, with what came before it in compact form."""
import sys,json,re
sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__))); import code_help as ch
def _parts(m):
    c=m.get('content'); 
    if isinstance(c,str): return [('text',c)]
    out=[]
    for x in c or []:
        if not isinstance(x,dict): continue
        if x.get('type')=='thinking': out.append(('think',x.get('thinking','')))
        elif x.get('type')=='text': out.append(('text',x.get('text','')))
        elif x.get('type')=='toolCall': out.append(('cmd',(x.get('arguments') or {}).get('command',json.dumps(x.get('arguments')))))
    return out
def cap(t,n): t=t.strip(); return t if len(t)<=n else t[:n]+f' […{len(t)-n} chars cut]'
def excerpt(run_dir,turn,prev_think=500,think=4000,cmd=400,outp=350):
    s=ch.load(run_dir)[0]; T=ch.turns(s['entries']); L=[]
    for i,t in enumerate(T[:turn],1):
        cur=i==turn
        L.append(f"=== TURN {i}{' (THE TURN BEING JUDGED)' if cur else ''} ===")
        L.append("[message to the agent]\n"+cap(t['prompt'],1500))
        for m in t['items']:
            if m.get('role')=='assistant':
                for k,v in _parts(m):
                    if k in('think','text') and v.strip(): L.append(f"[agent {'reasoning' if k=='think' else 'says'}] "+cap(v,think if cur else prev_think))
                    elif k=='cmd':
                        if cur or re.search(r'cchat|scancel|scontrol|sbatch',v): L.append("[agent runs] "+cap(v,cmd))
            elif cur and m.get('role') in('toolResult','tool'):
                txt='\n'.join(v for k,v in _parts(m)) if not isinstance(m.get('content'),str) else m['content']
                if txt.strip(): L.append("[output] "+cap(txt,outp))
    return redact("\n".join(L))
_KEYS=re.compile(r'sk-or-v1-[A-Za-z0-9]+|sk-ant-[A-Za-z0-9_-]+|xai-[A-Za-z0-9]+|AIza[A-Za-z0-9_-]{20,}|(?<=Bearer )[A-Za-z0-9._-]{10,}')
def redact(t):
    """Never send keys or Mattermost tokens to a judge."""
    k=__import__('os').environ.get('OPENROUTER_API_KEY')
    if k: t=t.replace(k,'[REDACTED_KEY]')
    return _KEYS.sub('[REDACTED_KEY]',t)
if __name__=='__main__':
    print(excerpt(sys.argv[1],int(sys.argv[2])))
