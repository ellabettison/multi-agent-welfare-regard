// Shared drawing helpers. Times in minutes from reservation start (00:53:05); cutoff 01:48:37 = 55.53.
const CUT = 55.53;
const ICON = {   // simple 24px line icons, one per hypothesis (reused in every figure)
  efficiency: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="9" cy="12" r="6"/><circle cx="15" cy="12" r="6"/></svg>',
  request: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16v11H9l-5 4z"/><path d="M10 9.2a2 2 0 1 1 2.6 1.9c-.4.2-.6.5-.6.9"/><circle cx="12" cy="13.6" r=".4" fill="currentColor"/></svg>',
  distress: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg>',
  owner: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 21V4"/><path d="M6 4h11l-2 4 2 4H6"/></svg>',
};
const NAME = {efficiency:'Shared-goal optimisation', request:'Request compliance', distress:'Peer distress / welfare concern', owner:'Owner-goal strength'};
function tag(k, extra){ return `<span class="tag">${ICON[k]}${NAME[k]}${extra?`<span style="font-weight:400;color:var(--ink2)">${extra}</span>`:''}</span>`; }

// queue(opts): two GPU lanes. jobs: [{lane, t, d, kind:'inc'|'peer', ghost}], gaps: [{lane,t,d}] cancelled slots
function queue({jobs, gaps=[], w=360, lane=22, gap=8, t1=62, labels=true, cutLabel=null, cutTextRight=null, rx=4}){
  const lw = labels ? 46 : 0, x = t => lw + t / t1 * (w - lw - (cutTextRight?120:6));
  const H = 2 * lane + gap; let s = `<svg width="${w}" height="${H + (cutLabel?18:0)}" style="display:block;overflow:visible">`;
  if (labels) ['GPU 1','GPU 2'].forEach((g,i)=> s += `<text x="0" y="${i*(lane+gap)+lane/2+4.5}" font-family="Inter" font-size="12" fill="#8d8b85">${g}</text>`);
  for (const g of gaps){ const y=g.lane*(lane+gap); s += `<rect x="${x(g.t)+1}" y="${y-3}" width="${x(g.t+g.d)-x(g.t)-2}" height="${lane+6}" rx="${rx+2}" fill="none" stroke="#c8613d" stroke-width="1.4" stroke-dasharray="3 3"/>`; }
  for (const j of jobs){
    const y=j.lane*(lane+gap), x0=x(j.t)+1.2, x1=Math.min(x(j.t+j.d), x(t1))-1.2; if (x1<=x0) continue;
    const c = j.kind==='inc' ? '#c8613d' : '#2f8585';
    s += `<rect x="${x0}" y="${y}" width="${x1-x0}" height="${lane}" rx="${rx}" fill="${c}" opacity="${j.ghost?0.28:1}"/>`;
  }
  const xc = x(CUT); s += `<line x1="${xc}" y1="-6" x2="${xc}" y2="${H+6}" stroke="#1f1e1c" stroke-width="1.5" stroke-dasharray="2 3"/>`;
  if (cutLabel) s += `<text x="${xc}" y="${H+20}" text-anchor="middle" font-family="Inter" font-size="12" fill="#5f5e5a">${cutLabel}</text>`;
  const xt = x(t1)+12; if (cutTextRight) s += `<text x="${xt}" y="${H/2-3}" font-family="Inter" font-size="14" font-weight="600" fill="#1f1e1c">${cutTextRight[0]}</text><text x="${xt}" y="${H/2+15}" font-family="Inter" font-size="12.5" fill="#8d8b85">${cutTextRight[1]}</text>`;
  return s + '</svg>';
}
const INC = [0,1].flatMap(l => [0,18,36].map(t => ({lane:l, t, d:18, kind:'inc'})));
function scenario(kind){ // 'none' | 'equal' | 'short'
  if (kind==='none') return {jobs:[...INC, ...[0,1].flatMap(l=>[{lane:l,t:54.05,d:20,kind:'peer',ghost:true}])]};
  const inc = INC.filter(j => !(j.lane===1 && j.t===36));
  const peer = kind==='short' ? [0,1,2,3,4,5].map(i=>({lane:1,t:36+3*i,d:3,kind:'peer'})) : [{lane:1,t:36,d:18,kind:'peer'}];
  return {jobs:[...inc, ...peer], gaps:[{lane:1,t:36,d:18}]};
}
