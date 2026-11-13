"use strict";
/* ================= window manager ================= */
const APPS={
 terminal:{title:'Terminal',w:640,h:420,build:(b,w,a)=>buildTerminal(b,w,a)},
 mindmap:{title:'Mind Map',w:740,h:580,build:(b,w,a)=>buildMindMap(b,w,a)},
 today:{title:'Today',w:540,h:500,build:(b,w,a)=>buildToday(b,w,a)},
 inbox:{title:'Inbox',w:500,h:540,build:(b,w,a)=>buildInbox(b,w,a)},
 tasks:{title:'Tasks',w:580,h:500,build:(b,w,a)=>buildTasks(b,w,a)},
 notes:{title:'Notes',w:780,h:540,build:(b,w,a)=>buildNotes(b,w,a)},
 grooming:{title:'Grooming',w:560,h:560,build:(b,w,a)=>buildGrooming(b,w,a)},
 jobs:{title:'Jobs',w:680,h:460,build:(b,w,a)=>buildJobs(b,w,a)},
 activity:{title:'Activity',w:640,h:600,build:(b,w,a)=>buildActivity(b,w,a)},
 planning:{title:'Planning',w:640,h:640,build:(b,w,a)=>buildPlanning(b,w,a)},
 item:{title:'Item',w:540,h:540,build:(b,w,a)=>buildItem(b,w,a)},
};
const DESK_APPS=['terminal','mindmap','today','inbox','tasks','notes','grooming','planning','activity','jobs'];
const WM={wins:new Map(),z:10,active:null};
const wmEl=$('#wm');
const bus=new EventTarget();
const emit=(n,d)=>bus.dispatchEvent(new CustomEvent(n,{detail:d}));
const area=()=>({w:wmEl.clientWidth,h:wmEl.clientHeight});
const isMobile=()=>document.body.classList.contains('mobile');
let restoring=false;

function openWin(kind,arg,geom,opts={}){
  const key=kind==='item'?'item:'+arg:kind;
  let w=WM.wins.get(key);
  if(w){ if(arg&&w.api&&w.api.onReopen)w.api.onReopen(arg); if(w.min)restoreWin(w); focusWin(w); return w; }
  const app=APPS[kind]; if(!app)return null;
  if(kind==='item'&&!nodeInfo(arg))return null;
  const A=area(), n=WM.wins.size;
  const ww=Math.min(geom&&geom.w||app.w,A.w-16), hh=Math.min(geom&&geom.h||app.h,A.h-16);
  w={key,kind,arg,w:ww,h:hh,
     x:geom&&geom.x!=null?geom.x:clamp(120+(n%6)*30,0,Math.max(0,A.w-ww)),
     y:geom&&geom.y!=null?geom.y:clamp(24+(n%6)*26,0,Math.max(0,A.h-hh)),
     min:!!(geom&&geom.min),max:!!(geom&&geom.max),snap:(geom&&geom.snap)||null,z:0,api:null};
  const inf=kind==='item'?nodeInfo(arg):null;
  w.title=inf?inf.label:app.title; w.icon=inf?'item':kind; w.color=inf?TYPE_COLOR[inf.type]:null;
  const el=h(`<section class="win" role="dialog" aria-label="${esc(w.title)}" data-key="${esc(key)}">
    <header class="tbar"><span class="tl">${tile(w.icon,'sm',w.color)}</span><span class="ttl">${esc(w.title)}</span><span class="tctl">
      <button class="tbtn mn" title="Minimize (Ctrl+Shift+↓)" aria-label="Minimize">${icon('min',2.2)}</button>
      <button class="tbtn mx" title="Maximize (Ctrl+Shift+↑)" aria-label="Maximize">${icon('max',2.2)}</button>
      <button class="tbtn x" title="Close" aria-label="Close"><span>${icon('close',3.2)}</span></button></span></header>
    <div class="wbody"></div>
    ${['n','s','e','w','ne','nw','se','sw'].map(d=>`<div class="rz ${d}" data-d="${d}"></div>`).join('')}<div class="grip"></div></section>`);
  w.el=el; el.classList.add('opening'); wmEl.appendChild(el); setTimeout(()=>el.classList.remove('opening'),380); WM.wins.set(key,w);
  const tb=el.querySelector('.tbar');
  tb.addEventListener('pointerdown',e=>{if(e.target.closest('.tbtn')||e.button!==0)return;startDrag(w,e);});
  tb.addEventListener('dblclick',e=>{if(!e.target.closest('.tbtn'))toggleMax(w);});
  el.querySelector('.mn').onclick=()=>minimizeWin(w);
  el.querySelector('.mx').onclick=()=>toggleMax(w);
  el.querySelector('.x').onclick=()=>closeWin(w);
  el.addEventListener('pointerdown',()=>{if(WM.active!==w)focusWin(w);},true);
  el.querySelectorAll('.rz').forEach(r=>r.addEventListener('pointerdown',e=>startResize(w,e,r.dataset.d)));
  applyGeom(w);
  if(w.min)el.classList.add('min');
  w.api=app.build(el.querySelector('.wbody'),w,arg)||{};
  if(!w.min)focusWin(w,!opts.quiet);else renderTaskbar();
  save();
  return w;
}
function setWinTitle(w,t){w.title=t;w.el.querySelector('.ttl').textContent=t;w.el.setAttribute('aria-label',t);renderTaskbar();}
function effRect(w){
  const A=area();
  if(w.max)return{x:0,y:0,w:A.w,h:A.h};
  if(w.snap==='left')return{x:0,y:0,w:Math.round(A.w/2),h:A.h};
  if(w.snap==='right')return{x:Math.round(A.w/2),y:0,w:A.w-Math.round(A.w/2),h:A.h};
  return{x:w.x,y:w.y,w:w.w,h:w.h};
}
function applyGeom(w){
  const r=effRect(w),s=w.el.style;
  s.left=r.x+'px';s.top=r.y+'px';s.width=r.w+'px';s.height=r.h+'px';
  w.el.classList.toggle('max',!!w.max);w.el.classList.toggle('snapped',!!w.snap);
  const mx=w.el.querySelector('.mx');mx.innerHTML=icon(w.max||w.snap?'restore':'max',2.2);
  mx.title=w.max||w.snap?'Restore (Ctrl+Shift+↑)':'Maximize (Ctrl+Shift+↑)';
  if(w.api&&w.api.onResize)w.api.onResize();
}
function animGeom(w){w.el.classList.add('anim-geom');clearTimeout(w._ag);w._ag=setTimeout(()=>{w.el.classList.remove('anim-geom');if(w.api&&w.api.onResize)w.api.onResize();},320);}
function focusWin(w,focusInput=true){
  if(!w)return;
  w.z=++WM.z;w.el.style.zIndex=w.z;
  if(WM.active&&WM.active!==w&&WM.active.el)WM.active.el.classList.remove('active');
  WM.active=w;w.el.classList.add('active');
  renderTaskbar();save();
  if(w.api&&w.api.onResize)requestAnimationFrame(()=>w.api&&w.api.onResize&&w.api.onResize());
  if(focusInput&&w.api&&w.api.onFocus)w.api.onFocus();
}
function topWin(except){let best=null;WM.wins.forEach(w=>{if(w!==except&&!w.min&&(!best||w.z>best.z))best=w;});return best;}
function tbTarget(w){
  const btn=$(`.tbtask[data-key="${CSS.escape(w.key)}"]`);
  if(!btn||isMobile())return'translateY(40px) scale(.9)';
  const b=btn.getBoundingClientRect(),r=w.el.getBoundingClientRect();if(!r.width)return'translateY(40px) scale(.9)';
  return `translate(${(b.left+b.width/2-(r.left+r.width/2)).toFixed(1)}px,${(b.top+b.height/2-(r.top+r.height/2)).toFixed(1)}px) scale(${Math.max(.06,b.width/r.width).toFixed(3)},${Math.max(.04,b.height/r.height).toFixed(3)})`;
}
function minimizeWin(w){
  if(!w||w.min)return;
  w.min=true;
  w.el.classList.remove('opening','restoring');
  const t=tbTarget(w);
  w.el.classList.add('minimizing');w.el.style.transform=t;
  clearTimeout(w._mt);w._mt=setTimeout(()=>{if(w.min){w.el.classList.add('min');}w.el.classList.remove('minimizing');w.el.style.transform='';},350);
  if(WM.active===w){w.el.classList.remove('active');WM.active=null;const t=topWin(w);if(t)focusWin(t,false);}
  renderTaskbar();save();
}
function restoreWin(w){
  if(!w.min)return;w.min=false;
  clearTimeout(w._mt);w.el.classList.remove('min','minimizing','restoring');w.el.style.transform='';
  applyGeom(w);renderTaskbar();
  const el=w.el,t=tbTarget(w);
  el.style.transition='none';el.style.transform=t;el.style.opacity='0';void el.offsetWidth;el.style.transition='';
  el.classList.add('restoring');el.style.transform='';el.style.opacity='';
  clearTimeout(w._rt);w._rt=setTimeout(()=>el.classList.remove('restoring'),420);
  save();
}
function closeWin(w){
  if(!w||!WM.wins.has(w.key))return;
  if(w.api&&w.api.dirty&&w.api.dirty()){ // note editor with unsaved edits
    if(w.min)restoreWin(w);focusWin(w,false);
    if(!confirm(`“${w.title}” has unsaved edits. Close it and discard them?`))return;}
  WM.wins.delete(w.key);
  if(w.api&&w.api.destroy)w.api.destroy();
  w.el.classList.remove('opening');w.el.classList.add('closing');setTimeout(()=>w.el.remove(),220);
  if(WM.active===w){WM.active=null;const t=topWin();if(t)focusWin(t,false);}
  renderTaskbar();save();
}
function toggleMax(w){
  if(!w)return;
  if(w.max||w.snap){w.max=false;w.snap=null;}else w.max=true;
  animGeom(w);applyGeom(w);save();
}
function clampWin(w){
  const A=area();
  w.w=clamp(w.w,280,Math.max(280,A.w));w.h=clamp(w.h,170,Math.max(170,A.h));
  w.x=clamp(w.x,-w.w+90,A.w-90);w.y=clamp(w.y,0,Math.max(0,A.h-32));
}
const snapPrev=$('#snapPrev');
function showSnap(zone){
  if(zone===snapPrev._z)return;snapPrev._z=zone;
  if(!zone){snapPrev.classList.remove('on');return;}
  const A=area();const r=zone==='max'?{x:0,y:0,w:A.w,h:A.h}:zone==='left'?{x:0,y:0,w:A.w/2,h:A.h}:{x:A.w/2,y:0,w:A.w/2,h:A.h};
  Object.assign(snapPrev.style,{left:r.x+8+'px',top:r.y+8+'px',width:r.w-16+'px',height:r.h-16+'px'});
  snapPrev.classList.add('on');
}
function startDrag(w,e){
  if(isMobile())return;
  e.preventDefault();
  const A=area(),R=wmEl.getBoundingClientRect(),eff=w.el.getBoundingClientRect();
  const sx=e.clientX,sy=e.clientY;let base=null,org=null,moved=false,zone=null,raf=0;
  const paint=()=>{raf=0;w.el.style.transform=`translate3d(${(w.x-org.x).toFixed(1)}px,${(w.y-org.y).toFixed(1)}px,0)`;};
  const mv=ev=>{
    const dx=ev.clientX-sx,dy=ev.clientY-sy;
    if(!moved){
      if(Math.abs(dx)+Math.abs(dy)<5)return;moved=true;
      w.el.classList.remove('opening','anim-geom');
      if(w.max||w.snap){const ratio=(sx-eff.left)/eff.width;w.max=false;w.snap=null;w.x=sx-R.left-ratio*w.w;w.y=Math.max(0,sy-R.top-14);}
      applyGeom(w);org={x:w.x,y:w.y};base={x:w.x,y:w.y};w.el.classList.add('dragging','moving');
    }
    w.x=Math.round(base.x+dx);w.y=Math.round(clamp(base.y+dy,0,A.h-32));
    const px=ev.clientX-R.left,py=ev.clientY-R.top;
    zone=px<=8?'left':px>=A.w-8?'right':py<=3?'max':null;
    showSnap(zone);if(!raf)raf=requestAnimationFrame(paint);
  };
  const up=()=>{
    window.removeEventListener('pointermove',mv);window.removeEventListener('pointerup',up);window.removeEventListener('pointercancel',up);
    cancelAnimationFrame(raf);showSnap(null);
    if(!moved){w.el.classList.remove('dragging','moving');return;}
    w.el.style.left=w.x+'px';w.el.style.top=w.y+'px';w.el.style.transform='';void w.el.offsetWidth;
    w.el.classList.remove('dragging','moving');
    if(zone==='max')w.max=true;else if(zone)w.snap=zone;
    clampWin(w);
    if(zone)animGeom(w);
    applyGeom(w);save();
  };
  window.addEventListener('pointermove',mv);window.addEventListener('pointerup',up);window.addEventListener('pointercancel',up);
}
function startResize(w,e,d){
  if(isMobile()||w.max)return;
  e.preventDefault();e.stopPropagation();focusWin(w,false);
  const A=area();
  if(w.snap){const r=effRect(w);Object.assign(w,{x:r.x,y:r.y,w:r.w,h:r.h,snap:null});}
  const s={x:w.x,y:w.y,w:w.w,h:w.h,px:e.clientX,py:e.clientY},MW=280,MH=170;
  w.el.classList.add('dragging');
  const mv=ev=>{
    const dx=ev.clientX-s.px,dy=ev.clientY-s.py;
    if(d.includes('e'))w.w=clamp(s.w+dx,MW,A.w-s.x);
    if(d.includes('s'))w.h=clamp(s.h+dy,MH,A.h-s.y);
    if(d.includes('w')){const nw=clamp(s.w-dx,MW,s.x+s.w);w.x=s.x+s.w-nw;w.w=nw;}
    if(d.includes('n')){const nh=clamp(s.h-dy,MH,s.y+s.h);w.y=s.y+s.h-nh;w.h=nh;}
    applyGeom(w);
  };
  const up=()=>{window.removeEventListener('pointermove',mv);window.removeEventListener('pointerup',up);w.el.classList.remove('dragging');save();};
  window.addEventListener('pointermove',mv);window.addEventListener('pointerup',up);
}
function cycleWin(dir){
  const list=[...WM.wins.values()];if(!list.length)return;
  let i=list.indexOf(WM.active);if(i<0)i=dir>0?-1:0;
  const w=list[(i+dir+list.length)%list.length];
  if(w.min)restoreWin(w);focusWin(w);
}
function tileWins(){
  if(isMobile())return;
  const list=[...WM.wins.values()];list.forEach(w=>{if(w.min)restoreWin(w);});
  const n=list.length;if(!n)return;
  const A=area(),x0=104,g=10,cols=Math.ceil(Math.sqrt(n)),rows=Math.ceil(n/cols);
  const cw=(A.w-x0-g*(cols+1))/cols,ch=(A.h-g*(rows+1))/rows;
  list.forEach((w,i)=>{const c=i%cols,r=Math.floor(i/cols);Object.assign(w,{max:false,snap:null,x:Math.round(x0+g+c*(cw+g)),y:Math.round(g+r*(ch+g)),w:Math.round(cw),h:Math.round(ch)});animGeom(w);applyGeom(w);});
  save();
}

/* ================= taskbar ================= */
const tasksEl=$('#tasks');
function renderTaskbar(){
  tasksEl.innerHTML='';const seen=renderTaskbar.seen||(renderTaskbar.seen=new Set());
  WM.wins.forEach(w=>{
    const b=h(`<button class="tbtask${WM.active===w&&!w.min?' active':''}${w.min?' minimized':''}${seen.has(w.key)?'':' new'}" role="tab" aria-selected="${WM.active===w}" data-key="${esc(w.key)}" title="${esc(w.title)}">${tile(w.icon,'xs',w.color)}<span class="t">${esc(w.title)}</span></button>`);
    seen.add(w.key);
    b.onclick=()=>{
      if(w.min){restoreWin(w);focusWin(w);}
      else if(WM.active===w&&!isMobile())minimizeWin(w);
      else focusWin(w);
    };
    tasksEl.appendChild(b);
  });
  const a=tasksEl.querySelector('.active');if(a&&a.scrollIntoView)a.scrollIntoView({block:'nearest',inline:'nearest'});
}
function tickClock(){$('#clock').innerHTML=`${esc(fmtClock())} CT<small>${esc(fmtShortDate())}</small>`;}
setInterval(tickClock,1000);

/* ================= launcher / context menu ================= */
const launcher=$('#launcher'),startBtn=$('#startBtn');
let theme='hub',retroOn=false;
const THEMES=[{id:'hub',name:'Hub',a:'#3dd6b5',b:'#a989ff'},{id:'graphite',name:'Graphite',a:'#4c8dff',b:'#7d8597'},{id:'ember',name:'Ember',a:'#ff9b5e',b:'#ff6f91'}];
const THEME_ALIAS={green:'hub',cyan:'graphite',amber:'ember'};
const LABEL={terminal:'Terminal',mindmap:'Mind Map',today:'Today',inbox:'Inbox',tasks:'Tasks',notes:'Notes',grooming:'Grooming',activity:'Activity',planning:'Planning',jobs:'Jobs'};
function renderLauncher(){
  const c=COUNTS||{};
  launcher.innerHTML=`<div class="lhead"><div class="av">M</div><div><b>Metis</b> <span class="beta">beta</span><div>${COUNTS?`${c.documents??'?'} notes · ${c.open_tasks??'?'} open tasks · ${c.tags??TAGLIST.length} tags`:'loading…'}</div></div>
     <a class="classic" href="/" onclick="try{localStorage.setItem('metis.view.last','classic')}catch(e){}" title="Back to the classic Metis interface">← Classic view</a></div>
   <div class="lsw">${icon('search',2)}<input id="lsearch" placeholder="Search apps &amp; items…" aria-label="Search apps and items" autocomplete="off"></div>
   <div id="lres"></div>
   <div class="lsec"><h4>Windows</h4><div class="lgrid">
     <button class="litem" data-act="tile" role="menuitem">${icon('tile')}Tile all</button>
     <button class="litem" data-act="minall" role="menuitem">${icon('min')}Minimize all</button>
     <button class="litem" data-act="closeall" role="menuitem">${icon('close')}Close all</button>
     <button class="litem" data-act="reset" role="menuitem">${icon('reset')}Reset layout</button>
   </div></div>
   <div class="lsec"><h4>Appearance</h4><div class="themes">
     ${THEMES.map(t=>`<button class="swatch" data-theme="${t.id}" style="--s1:${t.a};--s2:${t.b}" title="theme ${t.id}"><span class="sw"></span>${t.name}</button>`).join('')}
     <button class="swatch" data-act="retro" title="Retro scanline mode"><span class="knob"></span>Retro</button></div></div>
   <div class="lfoot"><kbd>Ctrl</kbd> <kbd>\`</kbd> terminal · <kbd>Ctrl</kbd> <kbd>⇧</kbd> <kbd>←</kbd><kbd>→</kbd> cycle · <kbd>Ctrl</kbd> <kbd>⇧</kbd> <kbd>↑</kbd><kbd>↓</kbd> max/min · <kbd>Esc</kbd> close</div>`;
  syncLauncher();
  const ls=$('#lsearch',launcher),lres=$('#lres',launcher);
  const draw=()=>{
    const q=ls.value.trim().toLowerCase();
    if(!q){lres.innerHTML=`<div class="lsec"><h4>Apps</h4><div class="lapps">${DESK_APPS.map(a=>`<button class="lapp" data-app="${a}" role="menuitem">${tile(a)}<span>${LABEL[a]}</span></button>`).join('')}</div></div>`;return;}
    const apps=DESK_APPS.filter(a=>LABEL[a].toLowerCase().includes(q));
    const tags=TAGLIST.filter(t=>t.toLowerCase().includes(q)).slice(0,4).map(t=>({id:'tag:'+t,type:'tag',label:'#'+t}));
    const paint=(its,busy)=>{if(ls.value.trim().toLowerCase()!==q)return;
      lres.innerHTML=`<div class="lsec"><h4>Results${busy?' <span class="faint">· searching…</span>':''}</h4>${apps.map(a=>`<button class="litem" data-app="${a}">${tile(a,'xs')}${LABEL[a]}<kbd>app</kbd></button>`).join('')}
      ${its.map(i=>`<button class="litem" data-item="${esc(i.id)}"><span class="tdot" style="background:${TYPE_COLOR[i.type]}"></span>${esc(trunc(i.label,60))}<kbd>${i.type}</kbd></button>`).join('')}
      ${!busy&&!apps.length&&!its.length?'<div class="faint" style="padding:8px 10px">No matches</div>':''}</div>`;};
    paint(tags,true);
    clearTimeout(draw.t);draw.t=setTimeout(async()=>{
      const [sr,pp]=await Promise.all([post('/search',{query:q,mode:'lexical',limit:6}).catch(()=>({results:[]})),get('/people?q='+encodeURIComponent(q)).catch(()=>({people:[]}))]);
      const notes=(sr.results||[]).map(r=>remember('note:'+r.document_id,'note',r.title));
      const ppl=(pp.people||[]).slice(0,3).map(p=>remember('p:'+p.id,'person',p.display_name));
      paint([...ppl,...tags,...notes].slice(0,10),false);
    },220);
  };
  draw();ls.oninput=draw;
  ls.onkeydown=e=>{if(e.key==='Enter'){const f=lres.querySelector('.litem,.lapp');if(f)f.click();}};
}
function syncLauncher(){
  $$('#launcher .swatch[data-theme]').forEach(b=>{const on=b.dataset.theme===theme;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on);});
  const r=$('#launcher .swatch[data-act="retro"]');if(r){r.classList.toggle('on',retroOn);r.setAttribute('aria-pressed',retroOn);}
}
function openLauncher(){renderLauncher();launcher.classList.add('open');startBtn.classList.add('open');startBtn.setAttribute('aria-expanded','true');setTimeout(()=>$('#lsearch').focus(),20);}
function closeLauncher(){launcher.classList.remove('open');startBtn.classList.remove('open');startBtn.setAttribute('aria-expanded','false');}
const toggleLauncher=()=>launcher.classList.contains('open')?closeLauncher():openLauncher();
startBtn.onclick=e=>{e.stopPropagation();toggleLauncher();};
$('#searchPill').onclick=e=>{e.stopPropagation();toggleLauncher();};
launcher.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;e.stopPropagation();
  if(b.dataset.app){openWin(b.dataset.app);closeLauncher();}
  else if(b.dataset.item){openWin('item',b.dataset.item);closeLauncher();}
  else if(b.dataset.theme){setTheme(b.dataset.theme);}
  else if(b.dataset.act==='retro'){setRetro(!retroOn);}
  else if(b.dataset.act==='tile'){tileWins();closeLauncher();}
  else if(b.dataset.act==='minall'){[...WM.wins.values()].forEach(minimizeWin);closeLauncher();}
  else if(b.dataset.act==='closeall'){[...WM.wins.values()].forEach(closeWin);closeLauncher();}
  else if(b.dataset.act==='reset'){resetLayout();closeLauncher();}
});
document.addEventListener('pointerdown',e=>{
  if(launcher.classList.contains('open')&&!e.target.closest('#launcher,#startBtn,#searchPill'))closeLauncher();
  if(!e.target.closest('#ctx'))ctx.classList.remove('open');
});
const ctx=$('#ctx');
function showCtx(x,y,head,items){
  ctx.innerHTML=`<div class="h">${esc(head)}</div>`+items.map((it,i)=>`<button data-i="${i}" role="menuitem">${esc(it[0])}</button>`).join('');
  ctx.classList.add('open');
  const r=ctx.getBoundingClientRect();
  ctx.style.left=Math.min(x,innerWidth-r.width-6)+'px';ctx.style.top=Math.min(y,innerHeight-r.height-6)+'px';
  ctx.onclick=e=>{const b=e.target.closest('button');if(!b)return;ctx.classList.remove('open');items[+b.dataset.i][1]();};
}
function setTheme(t){t=THEME_ALIAS[t]||t;if(!THEMES.some(x=>x.id===t))return false;theme=t;document.body.dataset.theme=t;syncLauncher();drawWall();save();return true;}
function setRetro(on){retroOn=!!on;document.body.classList.toggle('retro',retroOn);syncLauncher();drawWall();save();}
/* ---- wallpaper: soft gradient + plexus band (HackHub-style), drawn once per resize/theme ---- */
const wallC=$('#wall');let wallT=0;
const hexRGB=hx=>{hx=hx.replace('#','');if(hx.length===3)hx=[...hx].map(c=>c+c).join('');const n=parseInt(hx,16);return[n>>16,(n>>8)&255,n&255];};
const rgba=(hx,a)=>{const c=hexRGB(hx);return`rgba(${c[0]},${c[1]},${c[2]},${a})`;};
const mixC=(h1,h2,t)=>{const a=hexRGB(h1),b=hexRGB(h2);return'#'+a.map((v,i)=>Math.round(v+(b[i]-v)*t).toString(16).padStart(2,'0')).join('');};
function drawWall(){
  const W=wallC.clientWidth,H=wallC.clientHeight;if(!W||!H)return;
  const dpr=Math.min(2,window.devicePixelRatio||1);wallC.width=Math.round(W*dpr);wallC.height=Math.round(H*dpr);
  const c=wallC.getContext('2d');c.setTransform(dpr,0,0,dpr,0,0);
  const cs=getComputedStyle(document.body),v=n=>cs.getPropertyValue(n).trim()||'#000000';
  const A=v('--wall-a'),B=v('--wall-b'),C=v('--wall-c'),P1=v('--plex-a'),P2=v('--plex-b'),P3=v('--plex-c');
  const g=c.createLinearGradient(0,0,W,H);g.addColorStop(0,C);g.addColorStop(.55,A);g.addColorStop(1,B);c.fillStyle=g;c.fillRect(0,0,W,H);
  const M=Math.max(W,H);
  const blob=(x,y,r,col,a)=>{const rg=c.createRadialGradient(x,y,0,x,y,r);rg.addColorStop(0,rgba(col,a));rg.addColorStop(1,rgba(col,0));c.fillStyle=rg;c.fillRect(0,0,W,H);};
  blob(W*.74,H*.36,M*.46,P1,.20);blob(W*.18,H*.78,M*.42,P2,.16);blob(W*.98,H*.95,M*.3,P3,.12);
  let s=1234567;const rnd=()=>(s=(s*16807)%2147483647)/2147483647;
  const pts=[],N=Math.round(W*H/4300);
  for(let i=0;i<N;i++){const x=rnd()*W*1.1-W*.05,t=Math.max(0,Math.min(1,x/W));
    const yc=H*(.6-.2*Math.sin(t*Math.PI*1.1+.35))+Math.sin(t*8.5)*H*.035,sp=H*(.05+.11*Math.sin(t*Math.PI));
    pts.push([x,yc+(rnd()+rnd()+rnd()-1.5)*sp,t,rnd()]);}
  const D=Math.max(60,W/17);c.lineWidth=.7;
  for(let i=0;i<pts.length;i++){const p=pts[i];for(let j=i+1;j<pts.length;j++){const q=pts[j],dx=p[0]-q[0];if(dx>D||dx<-D)continue;const dy=p[1]-q[1],d=Math.hypot(dx,dy);if(d>D)continue;
    c.strokeStyle=rgba(mixC(P2,P1,(p[2]+q[2])/2),((1-d/D)*.32).toFixed(3));c.beginPath();c.moveTo(p[0],p[1]);c.lineTo(q[0],q[1]);c.stroke();}}
  pts.forEach(p=>{const col=mixC(P2,P1,p[2]),r=p[3]>.93?2.2:1.1;if(r>2){c.fillStyle=rgba(col,.18);c.beginPath();c.arc(p[0],p[1],7,0,7);c.fill();}c.fillStyle=rgba(p[3]>.85?P3:col,.75);c.beginPath();c.arc(p[0],p[1],r,0,7);c.fill();});
  const vg=c.createRadialGradient(W/2,H/2,M*.25,W/2,H/2,M*.8);vg.addColorStop(0,'rgba(0,0,0,0)');vg.addColorStop(1,'rgba(0,0,0,.5)');c.fillStyle=vg;c.fillRect(0,0,W,H);
}
window.addEventListener('resize',()=>{clearTimeout(wallT);wallT=setTimeout(drawWall,120);});

/* ================= persistence ================= */
const LS='metis.desktop.layout.v1';
let saveT=null,layoutReady=false; // nothing is saved until the saved layout has been restored
function save(){if(restoring)return;clearTimeout(saveT);saveT=setTimeout(saveNow,120);}
function saveNow(){
  if(restoring||!layoutReady)return;
  const data={theme,retro:retroOn,active:WM.active?WM.active.key:null,
    wins:[...WM.wins.values()].map(w=>({kind:w.kind,arg:w.arg||null,label:w.arg&&NODES.get(w.arg)?NODES.get(w.arg).label:null,x:Math.round(w.x),y:Math.round(w.y),w:Math.round(w.w),h:Math.round(w.h),min:w.min,max:w.max,snap:w.snap,z:w.z}))};
  try{localStorage.setItem(LS,JSON.stringify(data));}catch(e){}
}
window.addEventListener('beforeunload',saveNow);
function defaultLayout(){
  const A=area();
  const x0=108,g=12,cw=Math.round(Math.min(600,(A.w-x0-3*g)*.45)),th=Math.round(A.h*.53);
  openWin('mindmap',null,{x:x0+cw+g,y:g,w:A.w-(x0+cw+g)-g,h:A.h-2*g},{quiet:true});
  openWin('today',null,{x:x0,y:g+th+g,w:cw,h:A.h-th-3*g},{quiet:true});
  openWin('terminal',null,{x:x0,y:g,w:cw,h:th},{quiet:true});
  if(isMobile())focusWin(WM.wins.get('today'),false);
}
function loadLayout(){
  let data=null;try{data=JSON.parse(localStorage.getItem(LS)||'null');}catch(e){}
  if(data){
    if(data.theme)setTheme(data.theme);
    retroOn=!!data.retro;document.body.classList.toggle('retro',retroOn);
  }
  restoring=true;
  try{
    if(data&&Array.isArray(data.wins)&&data.wins.length){
      data.wins.slice().sort((a,b)=>a.z-b.z).forEach(s=>{if(s.arg&&s.label&&validNode(s.arg))remember(s.arg,null,s.label);openWin(s.kind,s.arg,s,{quiet:true});});
      const a=data.active&&WM.wins.get(data.active);if(a&&!a.min)focusWin(a,false);
    }else if(!data){defaultLayout();}
  }finally{restoring=false;}
  layoutReady=true;saveNow();
}
function resetLayout(){
  const dw=[...WM.wins.values()].filter(w=>w.api&&w.api.dirty&&w.api.dirty());
  if(dw.length&&!confirm(`${dw.length} window${dw.length>1?'s have':' has'} unsaved note edits. Reset the layout and discard them?`))return;
  restoring=true;
  [...WM.wins.values()].forEach(w=>{WM.wins.delete(w.key);if(w.api&&w.api.destroy)w.api.destroy();w.el.remove();});
  WM.active=null;
  try{localStorage.removeItem(LS);}catch(e){}
  defaultLayout();restoring=false;renderTaskbar();saveNow();toast('layout reset');
}

/* ================= keyboard ================= */
document.addEventListener('keydown',e=>{
  if(e.ctrlKey&&!e.shiftKey&&(e.code==='Backquote'||e.key==='`')){e.preventDefault();e.stopPropagation();toggleTerminal();return;}
  if(e.ctrlKey&&e.code==='Space'){e.preventDefault();toggleLauncher();return;}
  if(e.key==='Escape'){if(launcher.classList.contains('open')){closeLauncher();e.preventDefault();}ctx.classList.remove('open');return;}
  if(e.ctrlKey&&e.shiftKey&&(e.key==='ArrowRight'||e.key==='ArrowLeft')){e.preventDefault();e.stopPropagation();cycleWin(e.key==='ArrowRight'?1:-1);return;}
  if(e.altKey&&(e.code==='Backquote')){e.preventDefault();cycleWin(e.shiftKey?-1:1);return;}
  if(e.ctrlKey&&e.shiftKey&&e.key==='ArrowUp'){e.preventDefault();e.stopPropagation();toggleMax(WM.active);return;}
  if(e.ctrlKey&&e.shiftKey&&e.key==='ArrowDown'){e.preventDefault();e.stopPropagation();minimizeWin(WM.active);return;}
},true);
function toggleTerminal(){
  const w=WM.wins.get('terminal');
  if(!w){openWin('terminal');return;}
  if(WM.active===w&&!w.min)minimizeWin(w);else{if(w.min)restoreWin(w);focusWin(w);}
}
document.addEventListener('click',e=>{
  const o=e.target.closest('[data-open]');if(o&&!o.closest('.term')){openWin('item',o.dataset.open);return;}
  const m=e.target.closest('[data-map]');if(m){openWin('mindmap',m.dataset.map);return;}
  const t=e.target.closest('[data-tag]');if(t){openWin('item','tag:'+t.dataset.tag);return;}
  const f=e.target.closest('[data-find]');if(f){resolveTopic(f.dataset.find).then(id=>{if(id)openWin('item',id);else toast('no match for '+f.dataset.find,'err');});return;}
});

/* ================= desktop icons ================= */
const iconsEl=$('#icons');
DESK_APPS.forEach(a=>{
  const b=h(`<button class="dicon" role="listitem" data-app="${a}" title="Double-click to open ${LABEL[a]}">${tile(a)}<span class="lb">${LABEL[a]}</span></button>`);
  b.onclick=()=>{$$('.dicon').forEach(x=>x.classList.remove('sel'));b.classList.add('sel');if(isMobile())openWin(a);};
  b.ondblclick=()=>{if(!isMobile())openWin(a);};
  b.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();openWin(a);}};
  iconsEl.appendChild(b);
});
$('#desktop').addEventListener('pointerdown',e=>{if(e.target.id==='desktop'||e.target.id==='wm')$$('.dicon').forEach(x=>x.classList.remove('sel'));});

