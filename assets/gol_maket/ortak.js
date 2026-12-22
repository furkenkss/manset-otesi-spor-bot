// Gol maketi ortak: sahne verisi okuma, zaman haritası, iskelet, yazı yardımcıları
const W=1080,H=1920,FPS=30;
const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x)), lerp=(a,b,t)=>a+(b-a)*t, ease=t=>{t=clamp(t);return t*t*(3-2*t)};
const back=t=>{t=clamp(t)-1;return 1+2.7*t*t*t+1.7*t*t};
let D; const by={};
async function loadAll(fonts){
  D=await (await fetch('sahne.json')).json(); D.players.forEach(p=>by[p.name]=p);
  D.logo={}; for(const s of ['home','away']){const i=new Image(); i.src=`logo_${s}.png`; await i.decode(); D.logo[s]=i;}
  for(const [n,u,w] of fonts){const f=new FontFace(n,`url(${u})`,w?{weight:w}:{}); await f.load(); document.fonts.add(f);}
}
function samp(a,t){const x=clamp(t*60,0,a.length-1.001),i=Math.floor(x),u=x-i,p=a[i],q=a[i+1];return Array.isArray(p)?p.map((v,k)=>v+(q[k]-v)*u):p+(q-p)*u;}
const ball=t=>samp(D.ball,t);
function state(p,t){ // konum + poz bilgisi
  const [x,y]=samp(p.pos,t), v=samp(p.sp,t), ph=samp(p.phase,t), face=p.face[Math.min(p.face.length-1,Math.round(t*60))];
  let kind='run',u=0; for(const [a,b,k] of p.pose) if(a<=t&&t<b){kind=k;u=t-a;}
  let kick=0,leg=1; for(const [kt,lg] of p.kicks){const q=t-kt; if(q>-.16&&q<.24){kick=q<-.03?-.9*Math.sin(Math.PI*(q+.16)/.13):Math.sin(Math.PI*Math.min(1,(q+.03)/.27));leg=lg;}}
  return {x,y,v,ph,face,kind,u,kick,leg,amp:clamp(v/6.2,0,1)};
}
// 3B iskelet; birim metre (ileri, yan, yukarı)
function skeleton(s,dive,t){
  const j={},A=s.amp,k=1/12.2,P=s.ph; const bob=Math.abs(Math.sin(P))*A, hip=9.5+bob, lean=1.6*A;
  j.hip=[0,0,hip]; j.neck=[lean,0,hip+7.5]; j.head=[lean*1.4,0,hip+11];
  for(const d of [-1,1]){
    const a=P+(d>0?0:Math.PI), q=Math.sin(a), l=Math.max(0,Math.cos(a));
    let ft=[q*6*A,d*1.7,l*3.4*A], kn=[q*3.2*A+1.5*A*(.4+l),d*1.8,5+l*1.6*A];
    if(s.kick&&d===s.leg){ft=[7.5*s.kick,d*1.6,1+2.6*Math.abs(s.kick)];kn=[3.2*s.kick+1.2,d*1.8,5.4];}
    j['ft'+d]=ft;j['kn'+d]=kn;j['hp'+d]=[0,d*1.5,hip];j['sh'+d]=[lean,d*2.9,hip+7];
    if(s.kind==='cheer'){const w=Math.sin(t*9+d)*1;j['el'+d]=[lean,d*5,hip+10];j['hd'+d]=[lean,d*(5.5+w),hip+14.5];}
    else if(s.kind==='sad'){j['el'+d]=[lean,d*5.2,hip+9.5];j['hd'+d]=[lean+.5,d*2.4,hip+13];}
    else{j['el'+d]=[lean-q*2.6*A,d*4.4,hip+4.2];j['hd'+d]=[lean-q*4.6*A+1.4*A,d*4.2,hip+1.6+2.6*A];}
  }
  if(s.kind==='block'){ // kaleci uçuşu: gövde yana yatar
    const e=ease(s.u/.34), dv=dive||1, ang=e*1.32*dv, up=Math.sin(clamp(s.u/.55)*Math.PI)*3.5;
    for(const n in j){let [f,l,z]=j[n]; if(n.startsWith('hd'))[f,l,z]=[f+2*e,l*(1-.6*e),lerp(z,hip+15,e)]; if(n.startsWith('el'))[f,l,z]=[f+1*e,l*(1-.4*e),lerp(z,hip+11,e)];
      const c=Math.cos(ang),q=Math.sin(ang); j[n]=[f,l*c+z*q,Math.max(1,z*c-l*q*.6)+up*(e)];}
  }
  for(const n in j){const [f,l,z]=j[n],c=Math.cos(s.face),q=Math.sin(s.face);const hop=s.kind==='cheer'&&s.v<1?Math.abs(Math.sin(t*8+s.x))*.45:0;
    j[n]=[s.x+(f*c-l*q)*k,s.y+(f*q+l*c)*k,z*k+hop];}
  return j;
}
function rr(c,x,y,w,h,r){c.beginPath();c.roundRect(x,y,w,h,r);}
function T(c,s,x,y,font,fill,al='center'){c.font=font;c.fillStyle=fill;c.textAlign=al;c.textBaseline='middle';c.fillText(s,x,y);}
function rng(s){return()=>{s=(s*16807)%2147483647;return s/2147483647}}
// zaman haritası: [videoSn, sahneSn] düğümleri arası doğrusal
function tmap(K,v){let i=0;while(i<K.length-2&&v>=K[i+1][0])i++;const a=K[i],b=K[i+1];return lerp(a[1],b[1],clamp((v-a[0])/(b[0]-a[0])));}
