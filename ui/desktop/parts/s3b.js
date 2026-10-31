const _mc=document.createElement('canvas').getContext('2d'),_twc=new Map();
function textW(s,size,weight){const k=size+'|'+weight+'|'+s;if(_twc.has(k))return _twc.get(k);_mc.font=`${weight} ${size}px ${getComputedStyle(document.body).getPropertyValue('--ui')||'sans-serif'}`;const w=_mc.measureText(s).width;_twc.set(k,w);return w;}
/* ================= mind map (lazy expansion over real tags / entities / links) ================= */
let MMSEQ=0;const MM_CAP=150,MM_PER_ROOT=6,MM_PER=5,MM_LABEL=28;
const isGrp=id=>String(id).startsWith('more:grp|');
const NB=new Map(); // node id -> {ids:[...], total, truncated} (shared cache across mind maps)
async function loadNb(id){
  if(NB.has(id))return NB.get(id);
  if(id.startsWith('more:'))return{ids:[],total:0};
  const enc=encodeURIComponent;let ids=[],total=0,truncated=false;
  if(/^(c|p):/.test(id)){
    const [m,g]=await Promise.all([get('/map/node?id='+enc(id)+'&depth=1').catch(()=>null),get('/desktop/graph?id='+enc(id)+'&limit=16').catch(()=>null)]);
    if(!m&&!g)throw new Error('could not load links');
    if(m){if(m.center)remember(m.center.id,null,m.center.name);(m.neighbours||[]).filter(n=>n.level===1||n.level==null).slice(0,16).forEach(n=>{remember(n.id,n.id.startsWith('p:')?'person':'concept',n.name);ids.push(n.id);});total+=(m.neighbours||[]).length;}
    if(g){g.neighbours.forEach(n=>{const r=rememberServer(n);if(!ids.includes(r.id))ids.push(r.id);});total+=g.total;truncated=g.truncated;}
    if(m&&(m.neighbours||[]).length>16)truncated=true;
  }else{
    const g=await get('/desktop/graph?id='+enc(id)+'&limit=24');
    if(g.center)remember(g.center.id,SERVER_TYPE[g.center.type],g.center.type==='tag'?'#'+g.center.label:g.center.label);
    ids=g.neighbours.map(n=>rememberServer(n).id);total=g.total;truncated=g.truncated;
  }
  ids=ids.filter(x=>x!==id&&validNode(x));
  const r={ids,total:Math.max(total,ids.length),truncated};NB.set(id,r);return r;
}
function buildMindMap(body,w,arg){
  MMSEQ++;
  const root=h(`<div class="mm">
    <div class="bar"><input placeholder="Center on a topic, #tag or id…" aria-label="Center mind map on" list="mm-topics-${MMSEQ}">
      <button class="btn pri go" data-a="go">Go</button>
      <span class="grp"><button class="btn" data-a="back" title="Previous center">← Back</button><button class="btn" data-a="fit" title="Fit to view">Fit</button><button class="btn" data-a="zout" title="Zoom out" aria-label="Zoom out">−</button><button class="btn" data-a="zin" title="Zoom in" aria-label="Zoom in">+</button></span>
      <span class="grp"><button class="btn" data-a="open" title="Open selected node in a window">Open ↗</button></span>
      <datalist id="mm-topics-${MMSEQ}"></datalist></div>
    <svg role="img" aria-label="Radial mind map"><g class="vp"><g class="edges"></g><g class="nodes"></g></g></svg>
    <div class="legend">${TYPE_ORDER.map(t=>`<span><i class="tdot" style="background:${TYPE_COLOR[t]}"></i>${TYPE_PLURAL[t]}</span>`).join('')}</div>
    <div class="hint">click to expand · double-click to recenter · right-click for more<br>drag to pan · scroll to zoom<span class="sel-info"></span></div></div>`);
  body.appendChild(root);
  const svg=$('svg',root),vp=$('.vp',root),gE=$('.edges',root),gN=$('.nodes',root),inp=$('input',root),selInfo=$('.sel-info',root);
  let center=null,sel=null,hist=[],nodes=new Map(),view={x:0,y:0,k:1},raf=0,vraf=0;
  const size=()=>({W:svg.clientWidth,H:svg.clientHeight});let needCenter=false,userMoved=false;
  const centerView=(smooth)=>{const {W}=size();if(!W){needCenter=true;return;}needCenter=false;userMoved=false;fit(1.2,smooth);};
  const applyView=()=>vp.setAttribute('transform',`translate(${view.x.toFixed(1)},${view.y.toFixed(1)}) scale(${view.k.toFixed(3)})`);
  // smooth view transitions (fit / zoom buttons)
  function tweenView(to,D=420){
    cancelAnimationFrame(vraf);const from={...view},t0=performance.now();
    const st=now=>{const t=Math.min(1,(now-t0)/D),e=1-Math.pow(1-t,3);view.x=from.x+(to.x-from.x)*e;view.y=from.y+(to.y-from.y)*e;view.k=from.k+(to.k-from.k)*e;applyView();if(t<1)vraf=requestAnimationFrame(st);};
    vraf=requestAnimationFrame(st);
  }
  const GRP=new Map(); // 'more:grp|<parent>|<type>' -> hidden ids of that type (dense branches)
  const neighbors=id=>{if(isGrp(id))return GRP.get(id)||[];const r=NB.get(id);if(!r)return[];const l=r.ids.slice();if(r.truncated)l.push('more:'+id);return l;};
  const hasMore=id=>isGrp(id)?(GRP.get(id)||[]).some(n=>!nodes.has(n)):id.startsWith('more:')?false:!NB.has(id)||neighbors(id).some(n=>!nodes.has(n));
  let loading=null,capWarned=false;
  async function ensure(id){
    if(NB.has(id)||id.startsWith('more:'))return true;
    loading=id;render();
    try{const r=await loadNb(id);if(r.truncated)remember('more:'+id,'more',`+${Math.max(1,r.total-r.ids.length)} more…`);return true;}
    catch(e){toast('mind map: '+e.message,'err');NB.set(id,{ids:[],total:0});return false;}
    finally{loading=null;}
  }
  const label=id=>{let l=String(nodeInfo(id).label||'');return l.length>MM_LABEL?l.slice(0,MM_LABEL-1).trimEnd()+'…':l;};
  function dims(id,depth){const l=label(id);return depth===0?{w:Math.round(textW(l,15,650)+44),h:44}:{w:Math.round(textW(l,12.5,500)+40),h:28};}
  function mk(id,p,a,tx,ty){const d=dims(id,p.depth+1);nodes.set(id,{id,x:p.x,y:p.y,tx,ty,parent:p.id,depth:p.depth+1,angle:a,expanded:false,w:d.w,h:d.h,fresh:true});}
  // push overlapping pills apart (axis of least penetration); center stays put, fresh nodes move more
  function relax(){
    const L=[...nodes.values()].filter(n=>!n.dying),GX=14,GY=8;
    for(let it=0;it<90;it++){
      let moved=false;
      for(let i=0;i<L.length;i++)for(let j=i+1;j<L.length;j++){
        const a=L[i],b=L[j];
        const ox=(a.w+b.w)/2+GX-Math.abs(a.tx-b.tx),oy=(a.h+b.h)/2+GY-Math.abs(a.ty-b.ty);
        if(ox<=0||oy<=0)continue;moved=true;
        let wa=a.depth===0?0:a.fresh?1:.35,wb=b.depth===0?0:b.fresh?1:.35;const s=wa+wb;if(!s)continue;wa/=s;wb/=s;
        if(oy*1.6<ox){const d=(b.ty>=a.ty?1:-1)*(oy+.5);a.ty-=d*wa;b.ty+=d*wb;}
        else{const d=(b.tx>=a.tx?1:-1)*(ox+.5);a.tx-=d*wa;b.tx+=d*wb;}
      }
      if(!moved)break;
    }
    nodes.forEach(n=>n.fresh=false);
  }
  function expand(pid){
    const p=nodes.get(pid);if(!p)return 0;
    let kids=neighbors(pid).filter(n=>!nodes.has(n));
    const room=MM_CAP-nodes.size;
    if(kids.length>room){kids=kids.slice(0,Math.max(0,room));if(!capWarned){capWarned=true;toast(`mind map is capped at ${MM_CAP} nodes — collapse a branch or recenter`);}}
    if(!kids.length){p.expanded=true;return 0;}
    kids.sort((a,b)=>(a.startsWith('more:')-b.startsWith('more:'))||TYPE_ORDER.indexOf(nodeInfo(a).type)-TYPE_ORDER.indexOf(nodeInfo(b).type)||nodeInfo(a).label.localeCompare(nodeInfo(b).label));
    if(!isGrp(pid)){ // dense branch: show the first few of each type, fold the rest into a "+N more <type>" node
      const per=p.depth===0?MM_PER_ROOT:MM_PER,byType=new Map(),out=[];
      kids.forEach(k=>{if(k.startsWith('more:')){out.push(k);return;}const t=nodeInfo(k).type;if(!byType.has(t))byType.set(t,[]);byType.get(t).push(k);});
      const grouped=[];
      byType.forEach((list,t)=>{if(list.length<=per+1){grouped.push(...list);return;}
        const gid='more:grp|'+pid+'|'+t;GRP.set(gid,list.slice(per));
        remember(gid,'more',`+${list.length-per} more ${TYPE_PLURAL[t]||t}`,{grpType:t});grouped.push(...list.slice(0,per),gid);});
      kids=grouped.concat(out);
    }
    if(p.depth===0){
      const types=[...new Set(kids.map(k=>nodeInfo(k).type))];
      const slots=kids.length+types.length*.6,step=Math.PI*2/slots,R=clamp(kids.length*17,180,300);
      let a=-Math.PI/2+step*.3,prev=null;
      kids.forEach((k,i)=>{const t=nodeInfo(k).type;if(prev&&t!==prev)a+=step*.6;prev=t;const r=R*(kids.length>12?(i%2?1.12:.94):1);mk(k,p,a,Math.cos(a)*r*1.45,Math.sin(a)*r*.82);a+=step;});
    }else{
      const n=kids.length,spread=Math.min(Math.PI*1.1,Math.max(.5,n*.32)),r=150+n*6;
      kids.forEach((k,i)=>{const a=p.angle+(n===1?0:-spread/2+spread*i/(n-1));mk(k,p,a,p.tx+Math.cos(a)*r*1.3,p.ty+Math.sin(a)*r*.8);});
    }
    p.expanded=true;relax();return kids.length;
  }
  function collapse(pid){
    const p=nodes.get(pid);p.expanded=false;
    const dead=[];const isDesc=n=>{let c=n;while(c&&c.parent){if(c.parent===pid)return true;c=nodes.get(c.parent);}return false;};
    nodes.forEach(n=>{if(isDesc(n)){n.tx=p.tx;n.ty=p.ty;n.dying=true;dead.push(n.id);}});
    animate(()=>dead.forEach(id=>nodes.delete(id)));
  }
  function animate(done){
    nodes.forEach(n=>{n.sx=n.x;n.sy=n.y;n.so=n.op==null?(n.born?0:1):n.op;});
    const t0=performance.now(),D=560;cancelAnimationFrame(raf);
    const step=now=>{
      const t=Math.min(1,(now-t0)/D),e=t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;
      nodes.forEach(n=>{n.x=n.sx+(n.tx-n.sx)*e;n.y=n.sy+(n.ty-n.sy)*e;n.op=n.dying?Math.max(0,1-e*1.4):Math.min(1,n.so+(1-n.so)*Math.min(1,t*1.6));});
      render();
      if(t<1)raf=requestAnimationFrame(step);else{if(done)done();render();}
    };
    raf=requestAnimationFrame(step);
  }
  function render(){
    let es='',ns='';
    nodes.forEach(n=>{
      if(!n.parent)return;const p=nodes.get(n.parent);if(!p)return;
      const mx=(p.x+n.x)/2,col=TYPE_COLOR[nodeInfo(n.id).type];
      // smooth S-curve with horizontal tangents (classic mind-map edge)
      es+=`<path class="edge" d="M${p.x.toFixed(1)},${p.y.toFixed(1)} C${mx.toFixed(1)},${p.y.toFixed(1)} ${mx.toFixed(1)},${n.y.toFixed(1)} ${n.x.toFixed(1)},${n.y.toFixed(1)}" stroke="${col}" style="opacity:${(.5*(n.op==null?1:n.op)).toFixed(2)}"/>`;
    });
    const order=[...nodes.values()].sort((a,b)=>b.depth-a.depth);
    order.forEach(n=>{
      const inf=nodeInfo(n.id),col=TYPE_COLOR[inf.type],W=n.w,H=n.h,x0=-W/2,y0=-H/2,rx=H/2;
      const more=!n.expanded&&hasMore(n.id),c0=n.depth===0;
      const full=String(inf.label||''),tip=full.length>MM_LABEL||isGrp(n.id)?`<title>${esc(isGrp(n.id)?full+' — click to show them':full)}</title>`:'';
      ns+=`<g class="node${c0?' center':''}${loading===n.id?' loading':''}${inf.type==='more'?' morenode':''}${isGrp(n.id)?' grpnode':''}${sel===n.id?' sel':''}" data-id="${esc(n.id)}" transform="translate(${n.x.toFixed(1)},${n.y.toFixed(1)})" style="opacity:${(n.op==null?1:n.op).toFixed(2)}">${tip}<g class="pill">`
        +(c0?`<rect class="halo" x="${x0-9}" y="${y0-9}" width="${W+18}" height="${H+18}" rx="${rx+9}" fill="${col}" fill-opacity=".08" stroke="${col}" stroke-opacity=".22"/>`:'')

        +`<rect x="${x0}" y="${y0}" width="${W}" height="${H}" rx="${rx}" fill="var(--win-solid)"/>`
        +`<rect class="main bg" x="${x0}" y="${y0}" width="${W}" height="${H}" rx="${rx}" fill="${col}" fill-opacity="${c0?.24:.15}" stroke="${col}" stroke-opacity="${sel===n.id?1:.5}" stroke-width="${sel===n.id?2.2:1.2}"/>`
        +(c0?`<text class="ty" y="${y0-17}" text-anchor="middle" fill="${col}">${inf.type.toUpperCase()}</text><text class="lab" y="5.5" text-anchor="middle">${esc(label(n.id))}</text>`
            :`<circle cx="${x0+15}" cy="0" r="4" fill="${col}"/><text class="lab" x="${x0+26}" y="4.4">${esc(label(n.id))}</text>`)
        +(more?`<g class="knob"><circle cx="${-x0}" r="7.5" fill="var(--win-solid)" stroke="${col}" stroke-opacity=".7"/><path d="M${-x0-3.2},0h6.4M${-x0},-3.2v6.4" stroke="${col}" stroke-width="1.5" stroke-linecap="round"/></g>`:'')
        +`</g></g>`;
    });
    gE.innerHTML=es;gN.innerHTML=ns;
  }
  async function recenter(id,push=true){
    if(!nodeInfo(id))return;
    if(isGrp(id)){toggle(id);return;}
    if(id.startsWith('more:')){openWin('item',id.slice(5));return;}
    if(center&&push&&center!==id)hist.push(center);
    center=id;sel=id;w.arg=id;save();
    const d=dims(id,0);
    nodes.clear();nodes.set(id,{id,x:0,y:0,tx:0,ty:0,depth:0,angle:0,parent:null,expanded:false,w:d.w,h:d.h,born:1,op:0});
    capWarned=false;centerView();updSel();render();
    await ensure(id);if(center!==id)return;
    expand(id);
    centerView();
    setWinTitle(w,'Mind Map — '+nodeInfo(id).label);
    updSel();animate();
  }
  function fit(cap=1.6,smooth){
    const {W,H}=size();let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;
    nodes.forEach(n=>{if(n.dying)return;x0=Math.min(x0,n.tx-n.w/2-24);x1=Math.max(x1,n.tx+n.w/2+24);y0=Math.min(y0,n.ty-n.h/2-(n.depth?18:40));y1=Math.max(y1,n.ty+n.h/2+18);});
    if(!W)return;const top=W<620?96:52,bot=46;const k=clamp(Math.min(W/(x1-x0),(H-top-bot)/(y1-y0)),.25,cap);
    const to={k,x:W/2-(x0+x1)/2*k,y:top+(H-top-bot)/2-(y0+y1)/2*k};
    if(smooth)tweenView(to);else{cancelAnimationFrame(vraf);Object.assign(view,to);applyView();}
  }
  function zoomAt(f,mx,my,smooth){const {W,H}=size();if(!W)return;if(mx==null){mx=W/2;my=H/2;}userMoved=true;const k2=clamp(view.k*f,.25,3.5);const to={x:mx-(mx-view.x)*k2/view.k,y:my-(my-view.y)*k2/view.k,k:k2};if(smooth)tweenView(to,260);else{Object.assign(view,to);applyView();}}
  function updSel(){const inf=sel&&nodeInfo(sel);selInfo.innerHTML=inf?`<br><span style="color:${TYPE_COLOR[inf.type]}">●</span> ${esc(inf.label)}${NB.has(sel)?' · '+NB.get(sel).total+' links':''}`:'';}
  async function toggle(id){
    const n=nodes.get(id);if(!n)return;sel=id;updSel();
    if(isGrp(id)){if(n.expanded&&[...nodes.values()].some(c=>c.parent===id)){collapse(id);return;}const c=expand(id);if(!c)render();else animate();return;}
    if(id.startsWith('more:')){openWin('item',id.slice(5));return;}
    if(n.expanded&&[...nodes.values()].some(c=>c.parent===id)){collapse(id);return;}
    await ensure(id);if(!nodes.has(id))return;updSel();
    const c=expand(id);if(!c){render();}else animate();
  }
  // interactions
  let down=null,lastClick={id:null,t:0};
  svg.addEventListener('pointerdown',e=>{
    if(e.button!==0)return;
    const g=e.target.closest('.node');cancelAnimationFrame(vraf);
    down={id:g?g.dataset.id:null,x:e.clientX,y:e.clientY,vx:view.x,vy:view.y,moved:false};
    svg.setPointerCapture(e.pointerId);
  });
  let praf=0;
  svg.addEventListener('pointermove',e=>{
    if(!down)return;const dx=e.clientX-down.x,dy=e.clientY-down.y;
    if(!down.moved&&Math.abs(dx)+Math.abs(dy)>4){down.moved=true;svg.classList.add('panning');}
    if(down.moved){userMoved=true;view.x=down.vx+dx;view.y=down.vy+dy;if(!praf)praf=requestAnimationFrame(()=>{praf=0;applyView();});}
  });
  svg.addEventListener('pointerup',e=>{
    if(!down)return;const d=down;down=null;svg.classList.remove('panning');
    if(d.moved||!d.id)return;
    const now=performance.now();
    if(lastClick.id===d.id&&now-lastClick.t<350){lastClick={id:null,t:0};recenter(d.id);return;}
    lastClick={id:d.id,t:now};toggle(d.id);
  });
  svg.addEventListener('pointercancel',()=>{down=null;svg.classList.remove('panning');});
  svg.addEventListener('wheel',e=>{e.preventDefault();cancelAnimationFrame(vraf);const r=svg.getBoundingClientRect();zoomAt(Math.exp(-e.deltaY*.0015),e.clientX-r.left,e.clientY-r.top);},{passive:false});
  svg.addEventListener('contextmenu',e=>{
    const g=e.target.closest('.node');if(!g)return;e.preventDefault();
    const id=g.dataset.id,n=nodes.get(id);sel=id;updSel();render();
    if(isGrp(id)){toggle(id);return;}
    if(id.startsWith('more:')){openWin('item',id.slice(5));return;}
    showCtx(e.clientX,e.clientY,nodeInfo(id).label,[['↗  Open in window',()=>openWin('item',id)],['◎  Recenter here',()=>recenter(id)],[n&&n.expanded?'−  Collapse':'+  Expand',()=>toggle(id)],['›_ Search in terminal',()=>{const t=openWin('terminal');t.api.run&&t.api.run('search '+(id.startsWith('tag:')?id.slice(4):nodeInfo(id).label.split(' ')[0]));}]]);
  });
  const go=async()=>{const q=inp.value.trim();if(!q)return;const id=await resolveTopic(q);if(id){recenter(id);inp.value='';}else{inp.style.borderColor='var(--danger)';toast('no topic matching '+q,'err');setTimeout(()=>inp.style.borderColor='',600);}};
  let dlT=0;inp.addEventListener('input',()=>{clearTimeout(dlT);dlT=setTimeout(async()=>{const q=inp.value.trim().replace(/^#/,'').toLowerCase();if(q.length<2)return;
    const ms=await get('/map/search?q='+encodeURIComponent(q)).catch(()=>({results:[]}));
    const tg=TAGLIST.filter(t=>t.toLowerCase().includes(q)).slice(0,12).map(t=>'#'+t);
    $('datalist',root).innerHTML=[...tg,...(ms.results||[]).slice(0,12).map(r=>r.name)].map(v=>`<option value="${esc(v)}">`).join('');},250);});
  inp.addEventListener('keydown',e=>{if(e.key==='Enter')go();});
  root.querySelector('.bar').addEventListener('click',e=>{
    const a=e.target.closest('[data-a]');if(!a)return;const k=a.dataset.a;
    if(k==='go')go();else if(k==='fit'){userMoved=false;fit(1.6,true);}else if(k==='zin')zoomAt(1.25,null,null,true);else if(k==='zout')zoomAt(.8,null,null,true);
    else if(k==='open'&&sel&&!isGrp(sel))openWin('item',sel.startsWith('more:')?sel.slice(5):sel);else if(k==='back'&&hist.length)recenter(hist.pop(),false);
  });
  requestAnimationFrame(async()=>{
    let id=arg&&validNode(arg)?arg:null;
    if(!id)id=await resolveTopic('metis').catch(()=>null);
    if(!id){await loadTags().catch(()=>{});if(TAGLIST.length)id='tag:'+TAGLIST[0];}
    if(id)recenter(id,false);else selInfo.innerHTML='<br>nothing to show yet';
  });
  let lastSize=null;
  return{
    onReopen:async id=>{const r=validNode(id)?id:await resolveTopic(id);if(r&&nodeInfo(r))recenter(r);},
    onResize:()=>{const s=size();if(!s.W)return;if(needCenter||(!userMoved&&(!lastSize||lastSize.W!==s.W||lastSize.H!==s.H))){centerView();lastSize=s;return;}if(lastSize&&lastSize.W){view.x+=(s.W-lastSize.W)/2;view.y+=(s.H-lastSize.H)/2;applyView();}lastSize=s;},
    destroy:()=>{cancelAnimationFrame(raf);cancelAnimationFrame(vraf);},
    _state:()=>({center,sel,count:nodes.size,view:{...view},ids:[...nodes.keys()]}),
    _overlaps:()=>{const L=[...nodes.values()];let c=0;for(let i=0;i<L.length;i++)for(let j=i+1;j<L.length;j++){const a=L[i],b=L[j];if(Math.abs(a.tx-b.tx)<(a.w+b.w)/2&&Math.abs(a.ty-b.ty)<(a.h+b.h)/2)c++;}return c;},
    _click:id=>toggle(id),
    _groups:()=>[...nodes.keys()].filter(isGrp),
    _loaded:id=>NB.has(id),
  };
}


