// Skyglow — the ciclope animation engine (same as the approved prototype). Exposes window.CY = {render, S}.
(()=>{
const INK='#17171A', ORA='#FF8A3D', PAP='#F6F3EE';
const f=n=>Math.round(n*100)/100;
function rp(pts,rs){let d='';const n=pts.length;for(let i=0;i<n;i++){const p=pts[i],a=pts[(i-1+n)%n],b=pts[(i+1)%n],r=rs[i];
 const ua=[a[0]-p[0],a[1]-p[1]],la=Math.hypot(...ua),ub=[b[0]-p[0],b[1]-p[1]],lb=Math.hypot(...ub);
 const A=[p[0]+ua[0]/la*r,p[1]+ua[1]/la*r],B=[p[0]+ub[0]/lb*r,p[1]+ub[1]/lb*r];
 d+=(i?' L ':'M ')+f(A[0])+' '+f(A[1])+' Q '+p[0]+' '+p[1]+' '+f(B[0])+' '+f(B[1]);}return d+' Z';}
const CUR=rp([[-115,-160],[-115,160],[-25,80],[115,70]],[9,16,14,16]);
const CURSOR=`<path d="${CUR}" fill="${PAP}" stroke="${PAP}" stroke-width="14" stroke-linejoin="round"/><path d="${CUR}" fill="${INK}"/>`;
const s2=Math.SQRT1_2, onEdge=t=>[t,t-45], off=(p,k)=>[p[0]+k*s2,p[1]-k*s2];
function seg(cx,cy,r,yl,top){const dy=yl-cy; if(Math.abs(dy)>=r) return ''; const w=Math.sqrt(r*r-dy*dy);
 const large=top?(dy>0?1:0):(dy<0?1:0);
 return `<path d="M ${f(cx-w)} ${f(yl)} A ${r} ${r} 0 ${large} ${top?1:0} ${f(cx+w)} ${f(yl)} Z" fill="${ORA}"/><path d="M ${f(cx-w)} ${f(yl)} L ${f(cx+w)} ${f(yl)}" stroke="${INK}" stroke-width="6" stroke-linecap="round"/>`;}
function eye(cx,cy,r,p){const sw=r>28?8:7, st=`stroke="${INK}" fill="none" stroke-linecap="round" stroke-width="${sw}"`;
 if(p.eye==='closed'||p.lid>.96) return `<path d="M ${f(cx-r*.8)} ${f(cy+2)} Q ${cx} ${f(cy+r*.5)} ${f(cx+r*.8)} ${f(cy+2)}" ${st}/>`;
 if(p.eye==='check'){const P=[[cx-20,cy+2],[cx-5,cy+17],[cx+24,cy-16]],L1=Math.hypot(15,15),L2=Math.hypot(29,33),d=p.chk*(L1+L2);
   let path=`M ${f(P[0][0])} ${f(P[0][1])}`; if(d<=L1){const u=d/L1;path+=` L ${f(P[0][0]+15*u)} ${f(P[0][1]+15*u)}`;} else {const u=(d-L1)/L2;path+=` L ${f(P[1][0])} ${f(P[1][1])} L ${f(P[1][0]+29*u)} ${f(P[1][1]-33*u)}`;}
   return `<path d="${path}" stroke="${INK}" fill="none" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>`;}
 if(p.eye==='happy') return `<path d="M ${f(cx-r*.78)} ${f(cy+8)} Q ${cx} ${f(cy-r*.62)} ${f(cx+r*.78)} ${f(cy+8)}" ${st}/>`;
 let s=`<circle cx="${cx}" cy="${cy}" r="${r}" fill="#fff"/>`;
 if(p.eye==='spiral'){let pts=[];const rot=p.srot*Math.PI/180;for(let i=0;i<=60;i++){const t=i/60,a=rot+t*Math.PI*4.4,rr=2+t*(r-8);pts.push(f(cx+Math.cos(a)*rr)+','+f(cy+Math.sin(a)*rr));}
   return s+`<polyline points="${pts.join(' ')}" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>`;}
 const wide=p.eye==='wide', pr=wide?r*.28:r*.46, px=cx+p.lx*r*.38, py=cy+p.ly*r*.38;
 s+=`<circle cx="${f(px)}" cy="${f(py)}" r="${f(pr)}" fill="${INK}"/><circle cx="${f(px-pr*.35)}" cy="${f(py-pr*.4)}" r="${f(p.glint)}" fill="#fff"/>`;
 if(p.glint>5) s+=`<circle cx="${f(px+pr*.35)}" cy="${f(py+pr*.3)}" r="${f(p.glint*.36)}" fill="#fff"/>`;
 if(p.lid>.02) s+=seg(cx,cy,r+1,cy-r+p.lid*2*r,true);
 else if(!wide) s+=`<path d="M ${f(cx-r*.95)} ${f(cy-r*.3)} A ${r} ${r} 0 0 1 ${f(cx+r*.95)} ${f(cy-r*.3)}" ${st}/>`;
 if(p.lower>.02) s+=seg(cx,cy,r+1,cy+r-p.lower*2*r,false);
 return s;}
const note=(x,y,o)=>`<g opacity="${f(o)}"><ellipse cx="${f(x)}" cy="${f(y)}" rx="9" ry="7" transform="rotate(-20 ${f(x)} ${f(y)})" fill="${INK}"/><path d="M ${f(x+8)} ${f(y-2)} L ${f(x+8)} ${f(y-34)} Q ${f(x+18)} ${f(y-28)} ${f(x+22)} ${f(y-18)}" stroke="${INK}" stroke-width="4.5" fill="none" stroke-linecap="round"/></g>`;
const zee=(x,y,s,o)=>`<path d="M ${f(x)} ${f(y)} h ${f(s)} l ${f(-s)} ${f(s)} h ${f(s)}" stroke="${INK}" stroke-width="${f(Math.max(3,s/4))}" fill="none" stroke-linecap="round" stroke-linejoin="round" opacity="${f(o)}"/>`;
const frac=x=>x-Math.floor(x);
function gear(x,y,r,n,a){let pts=[];for(let i=0;i<n;i++){const b=a+i*2*Math.PI/n,w=Math.PI/n*.55;
 for(const [ang,rr] of [[b-w,r],[b-w*.6,r+r*.32],[b+w*.6,r+r*.32],[b+w,r]])pts.push(f(x+Math.cos(ang)*rr)+','+f(y+Math.sin(ang)*rr));
 const e=b+Math.PI/n; pts.push(f(x+Math.cos(e-w*.3)*r)+','+f(y+Math.sin(e-w*.3)*r));}
 return `<polygon points="${pts.join(' ')}" fill="${INK}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/><circle cx="${f(x)}" cy="${f(y)}" r="${f(r*.38)}" fill="${PAP}"/>`;}
function extras(id,t,dur,p){let s='';const ph=t/dur, HX=78+p.hx, HY=-66+p.hy;
 if(id==='ascolto'){for(let i=0;i<2;i++){const a=.35+.65*Math.abs(Math.sin(t/260+i*1.3));const r=26+i*16;
   s+=`<path d="M ${f(HX+76+r*.3)} ${f(HY-r)} A ${r*1.2} ${r*1.2} 0 0 1 ${f(HX+76+r*.3)} ${f(HY+r)}" stroke="${INK}" stroke-width="5" fill="none" stroke-linecap="round" opacity="${f(a)}"/>`;}}
 if(id==='pensa'){const a=ph*2*Math.PI; for(let i=3;i>=0;i--){const b=a-i*.32; s+=`<circle cx="${f(HX+Math.cos(b)*82)}" cy="${f(HY-94+Math.sin(b)*22)}" r="${f(12-i*2.6)}" fill="${i?ORA:INK}" opacity="${f(1-i*.22)}"/>`;}}
 if(id==='lavora'){const a=t/700; s+=gear(HX+64,HY-84,18,8,a)+gear(HX+101,HY-60,11,6,-a*18/11+.3);}
 if(id==='legge'){const bx=166,by=18,pw=36,ph2=46;
   const page=(x0)=>`<path d="M ${bx} ${by+4} L ${f(x0)} ${by} L ${f(x0)} ${by+ph2} L ${bx} ${by+ph2+4} Z" fill="${PAP}" stroke="${INK}" stroke-width="5" stroke-linejoin="round"/>`;
   s+=page(bx-pw)+page(bx+pw);
   for(let i=0;i<3;i++){s+=`<path d="M ${bx-pw+7} ${by+12+i*10} h ${pw-14} M ${bx+7} ${by+14+i*10} h ${pw-14}" stroke="${INK}" stroke-width="3" stroke-linecap="round" opacity=".35"/>`;}
   if(p.flip>.01&&p.flip<.99){const x=bx+pw*Math.cos(p.flip*Math.PI); s+=page(x);}}
 if(id==='musica'){for(let i=0;i<2;i++){const q=frac(t/1600+i*.5);s+=note(HX+70+i*26+Math.sin(q*6.28)*6,HY-40-q*90,1-q);}}
 if((id==='dorme'||id==='sonno')&&p.eye==='closed'){for(let i=0;i<3;i++){const q=frac(t/2400+i/3);s+=zee(HX+56+q*40,HY-50-q*80,10+q*14,q<.15?q/.15:1-q);}}
 if(id==='turbo'&&p.hx>2){const o=Math.min(1,p.hx/6);for(let i=0;i<3;i++){const L=26+((t/90+i*7)%14);s+=`<path d="M ${f(HX-60-L)} ${f(HY-30+i*20)} h ${f(L)}" stroke="${INK}" stroke-width="5" stroke-linecap="round" opacity="${f(o*(.5+i*.2))}"/>`;}}
 if(id==='impara'&&p.ring>0){s+=`<circle cx="${f(HX)}" cy="${f(HY)}" r="${f(80+p.ring*40)}" stroke="${ORA}" stroke-width="5" fill="none" opacity="${f(1-p.ring)}"/>`;}
 if(id==='finito'&&p.sq>.05){s+=`<path d="M ${f(HX-40)} ${f(HY+90)} h 18 M ${f(HX+22)} ${f(HY+90)} h 18" stroke="${INK}" stroke-width="4" stroke-linecap="round" opacity=".5"/>`;}
 return s;}
function render(st,t,bg){const p=sample(st,t); let b='';const cursor=bg?CURSOR.replaceAll(PAP,bg):CURSOR;
 if(st.peek){const T=30, H=off(onEdge(T),p.k), E=off(onEdge(T),p.k+30);
   if(p.pop>.01) b+=`<circle cx="${f(H[0])}" cy="${f(H[1])}" r="${f(62*p.pop)}" fill="${ORA}"/>`;
   if(p.pop>.85) b+=eye(f(E[0]),f(E[1]),24,p);
   b+=cursor;
 } else {const HX=78,HY=-66;
   b+=extras(st.id==='legge'?'':st.id,t,st.dur,p);
   b+=`<g transform="translate(${f(p.hx)} ${f(p.hy)}) rotate(${f(p.rot)} ${HX} ${HY}) translate(${HX} ${HY+76}) scale(${f(1+p.sq)} ${f(1-p.sq)}) translate(${-HX} ${-(HY+76)})"><g transform="translate(${HX} ${HY}) scale(${f(1+.14*Math.min(1,p.hey))}) translate(${-HX} ${-HY})"><circle cx="${HX}" cy="${HY}" r="76" fill="${ORA}"/>${p.hey>.94?'':eye(HX-4,HY+2,f(32*(1-Math.min(1,p.hey))),p)}${p.hey>.02?`<text x="${HX}" y="${HY+21}" text-anchor="middle" font-family="Bricolage Grotesque,Segoe UI,sans-serif" font-weight="800" font-size="60" letter-spacing="-1.5" fill="${INK}" transform="translate(${HX} ${HY}) scale(${f(Math.min(1.08,p.hey))}) translate(${-HX} ${-HY})">Hey!</text>`:''}</g></g>`+cursor+(st.id==='legge'?extras('legge',t,st.dur,p):'');}
 return `<svg viewBox="-190 -200 400 400" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${b}</svg>`;}
const D={lx:0,ly:0,lid:0,lower:0,hx:0,hy:0,rot:0,srot:0,glint:3.5,sq:0,k:18,pop:1,grip:0,ring:0,chk:0,hey:0,flip:0};
const ez=x=>x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2;
function prep(st){let prev={...D,eye:'open'};st.kf=st.kf.map(k=>{const o={...prev,...k};prev=o;return o;});}
function sample(st,t){const K=st.kf;t%=st.dur;let i=0;while(i<K.length-1&&K[i+1].t<=t)i++;
 const a=K[i],b=K[i+1]||{...K[0],t:st.dur};const u=b.t>a.t?ez((t-a.t)/(b.t-a.t)):0;const p={eye:a.eye};
 for(const k in D)p[k]=a[k]+(b[k]-a[k])*u;return p;}
const S=[
 {id:'pronto',n:'Pronto',dur:4000,kf:[{t:0},{t:1600,hy:-4},{t:3100,hy:0},{t:3250,lid:1},{t:3420,lid:0},{t:4000}]},
 {id:'ascolto',n:'Ti ascolto',dur:2400,kf:[{t:0,lx:-.8},{t:600,lx:0,ly:-.25},{t:1200,lx:.8,ly:0},{t:1800,lx:0,ly:.3},{t:2400,lx:-.8,ly:0}]},
 {id:'cerca',n:'Cerca',peek:1,dur:3800,kf:[{t:0,pop:0,k:-14},{t:400,pop:0,k:-14,grip:-3},{t:550,grip:0},{t:900,pop:1,ly:.2},{t:1300,k:18,lx:-.9,ly:.25},{t:2000,lx:-.9},{t:2300,lx:.9},{t:2900,lx:.9},{t:3200,k:-14,lx:0},{t:3500,pop:0},{t:3800}]},
 {id:'pensa',n:'Pensa',dur:2400,kf:[{t:0,lx:.8,ly:-.75,lid:.1},{t:600,lx:0,ly:-.65,hy:-3},{t:1200,lx:-.8,ly:-.75,hy:0},{t:1800,lx:0,ly:-.95,hy:-3},{t:2400,lx:.8,ly:-.75,hy:0}]},
 {id:'lavora',n:'Lavora',dur:2000,kf:[{t:0,lid:.3,ly:.6,lx:-.5,hy:3},{t:500,lx:.1},{t:1000,lx:.6,hx:3,hy:0},{t:1500,lx:-.2,hx:0,hy:3},{t:2000,lx:-.5}]},
 {id:'musica',n:'Musica',dur:1000,kf:[{t:0,eye:'happy',rot:-12},{t:250,rot:0,hy:-6},{t:500,rot:12,hy:0},{t:750,rot:0,hy:-6},{t:1000,rot:-12,hy:0}]},
 {id:'errore',n:'Errore',dur:2800,kf:[{t:0},{t:150,eye:'wide',hy:-10,hx:-4},{t:250,hx:4},{t:350,hx:-4},{t:450,hx:0},{t:550,eye:'spiral',hy:0,srot:0},{t:1450,srot:720},{t:1550,eye:'open',lid:1},{t:1750,lid:0},{t:2800}]},
 {id:'finito',n:'Finito',dur:2400,kf:[{t:0},{t:200,sq:.12},{t:450,eye:'check',chk:0,hy:-20,sq:-.08},{t:700,hy:0,sq:.1,chk:.55},{t:850,sq:0},{t:1050,chk:1},{t:2400}]},
 {id:'aspetta',n:'Aspetta te',dur:3600,kf:[{t:0,lx:-.3,ly:.15,hey:0},{t:300},{t:380,lid:1},{t:460,lid:0},{t:580,lid:1},{t:660,lid:0},{t:780,lid:1},{t:860,lid:0},{t:980,lid:1},{t:1060,lid:0},{t:1300,hey:0},{t:1550,hey:1.08},{t:1700,hey:1},{t:2900,hey:1},{t:3150,hey:0},{t:3600}]},
 {id:'dorme',n:'Dorme',dur:6000,kf:[{t:0,eye:'closed',hy:12},{t:1400,hy:16},{t:2800,hy:12},{t:4000,hy:15},{t:4200,eye:'open',lid:1,hy:6},{t:4500,lid:.5},{t:4700,lid:0,hy:-8,sq:-.06},{t:5000,hy:0,sq:0},{t:6000}]},
 {id:'legge',n:'Legge',dur:3200,kf:[{t:0,lid:.22,lx:.2,ly:.55,flip:0},{t:1100,lx:.95,ly:.6},{t:1300,lx:.3,ly:.75},{t:2400,lx:.95,ly:.8},{t:2500,flip:0},{t:2900,flip:1,lx:.2,ly:.55},{t:3200,flip:1}]},
 {id:'turbo',n:'Turbo',dur:3000,kf:[{t:0},{t:400,lid:.42,lower:.22},{t:700,hx:6,rot:-6},{t:2500},{t:2900,lid:0,lower:0,hx:0,rot:0},{t:3000}]},
 {id:'sonno',n:'Si accende (dorme)',dur:3000,kf:[{t:0,eye:'closed',hy:10},{t:1500,hy:14,sq:.03},{t:3000,hy:10,sq:0}]},
 {id:'sveglia',n:'Si sveglia',dur:2600,kf:[{t:0,eye:'closed',hy:12},{t:350,hy:16,sq:.1},{t:650,hy:-10,sq:-.1,rot:-6},{t:850,eye:'open',lid:.85,hy:-4,sq:0,rot:4},{t:1050,lid:.5,rot:0},{t:1200,lid:0,glint:6},{t:1350,lid:1},{t:1450,lid:0,glint:3.5},{t:1700,eye:'happy',hy:-8},{t:1900,hy:0},{t:2100,hy:-5},{t:2300,hy:0},{t:2600}]},
 {id:'impara',n:'Impara',dur:2600,kf:[{t:0},{t:400,ly:-.3,ring:0},{t:800,glint:7,ring:.5},{t:1300,ring:1},{t:1310,ring:0},{t:1500,eye:'happy',hy:-6},{t:1700,hy:0},{t:1900,hy:-4},{t:2100,hy:0},{t:2600}]},
];
S.forEach(prep);
window.CY={render,S,byId:id=>S.find(s=>s.id===id)||S[0]};})();
