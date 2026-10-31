"use strict";
/* =====================================================================
   METIS desktop view (beta) — an alternate interface to the same Metis data.
   Reads and writes go only through the classic UI's endpoints under
   /api/plugins/personal-assistant (same session cookie, same validation), plus a few
   read-only /desktop/* routes. Nothing here talks to the database directly.
   ===================================================================== */
const API='/api/plugins/personal-assistant';
const TYPE_ORDER=['project','task','note','person','concept','memory','fact','area','tag','more'];
const TYPE_COLOR={note:'#6ea8fe',task:'#f6a35b',person:'#f27fb2',project:'#a98bff',tag:'#3dd6b5',memory:'#f0cf63',concept:'#7fd4ff',fact:'#aab4c8',area:'#c49bff',more:'#8a90a6'};
const TYPE_PLURAL={note:'notes',task:'tasks',person:'people',project:'projects',tag:'tags',memory:'memories',concept:'concepts',fact:'facts',area:'areas',more:'more'};
const SERVER_TYPE={KNOWLEDGE_DOCUMENT:'note',TASK:'task',PERSON:'person',PROJECT:'project',MEMORY:'memory',KNOWLEDGE_ITEM:'fact',CONCEPT:'concept',AREA:'area',tag:'tag'};
const PREFIX_TYPE={note:'note',task:'task',p:'person',proj:'project',mem:'memory',ki:'fact',c:'concept',area:'area',tag:'tag',more:'more'};
const UUIDRE=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/* ---------------- utils ---------------- */
const $ = (s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc = s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const h = (html)=>{const t=document.createElement('template');t.innerHTML=html.trim();return t.content.firstElementChild;};
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const TZ='America/Chicago';
const fmtTime=(d=new Date(),sec=true)=>d.toLocaleTimeString('en-US',{timeZone:TZ,hour:'2-digit',minute:'2-digit',second:sec?'2-digit':undefined,hour12:false});
const fmtClock=(d=new Date())=>d.toLocaleTimeString('en-US',{timeZone:TZ,hour:'numeric',minute:'2-digit'});
const fmtDate=(d=new Date())=>d.toLocaleDateString('en-US',{timeZone:TZ,weekday:'long',month:'long',day:'numeric',year:'numeric'});
const fmtShortDate=(d=new Date())=>d.toLocaleDateString('en-US',{timeZone:TZ,weekday:'short',month:'short',day:'numeric'});
const todayISO=()=>new Date().toLocaleDateString('en-CA',{timeZone:TZ});
function fmtWhen(iso){
  if(!iso)return'';const d=new Date(iso);if(isNaN(d))return String(iso);
  const day=d.toLocaleDateString('en-CA',{timeZone:TZ}),t=todayISO();
  const tm=d.toLocaleTimeString('en-US',{timeZone:TZ,hour:'numeric',minute:'2-digit'});
  if(day===t)return'today '+tm;
  const y=new Date(Date.now()-864e5).toLocaleDateString('en-CA',{timeZone:TZ});if(day===y)return'yesterday '+tm;
  return d.toLocaleDateString('en-US',{timeZone:TZ,month:'short',day:'numeric'})+' '+tm;
}
function fmtDue(iso){
  if(!iso)return'';const d=new Date(iso);if(isNaN(d))return String(iso);
  const day=d.toLocaleDateString('en-CA',{timeZone:TZ}),t=todayISO();
  if(day===t)return'today';if(day<t)return d.toLocaleDateString('en-US',{timeZone:TZ,month:'short',day:'numeric'})+' (overdue)';
  return d.toLocaleDateString('en-US',{timeZone:TZ,weekday:'short',month:'short',day:'numeric'});
}
function ago(iso){if(!iso)return'never';const s=(Date.now()-new Date(iso))/1000;if(s<90)return Math.max(0,Math.round(s))+'s ago';if(s<5400)return Math.round(s/60)+'m ago';if(s<172800)return Math.round(s/3600)+'h ago';return Math.round(s/86400)+'d ago';}
const trunc=(s,n)=>{s=String(s==null?'':s).replace(/\s+/g,' ').trim();return s.length>n?s.slice(0,n-1)+'…':s;};
function toast(msg,kind){const t=h(`<div class="toast${kind==='err'?' terr':''}" role="status">${esc(msg)}</div>`);document.body.appendChild(t);setTimeout(()=>t.remove(),kind==='err'?4200:2000);}

/* ---------------- API (same endpoints + session as the classic UI) ---------------- */
let authLost=false;
function onAuthLost(){
  if(authLost)return;authLost=true;
  const o=h(`<div id="authGone" role="alertdialog"><div><b>Signed out</b><p>Your Metis session has ended.</p><a class="btn pri" href="/login?next=/desktop">Sign in again</a></div></div>`);
  document.body.appendChild(o);
}
async function api(path,opts={}){
  const o=Object.assign({credentials:'same-origin',headers:{}},opts);
  const isRead=!o.method||o.method==='GET';
  let r,lastErr;
  for(const delay of isRead?[0,800,2000]:[0]){        // reads retry on network errors; writes never
    if(delay)await new Promise(res=>setTimeout(res,delay));
    try{r=await fetch(API+path,o);lastErr=null;break;}catch(e){lastErr=e;}
  }
  if(lastErr)throw new Error('network error: '+lastErr.message);
  if(r.status===401){onAuthLost();throw new Error('not signed in');}
  let body={};try{body=await r.json();}catch(e){}
  if(!r.ok)throw new Error(body.detail&&typeof body.detail==='string'?body.detail:body.error||('request failed: '+r.status));
  return body;
}
const get=p=>api(p);
const send=(method,p,b)=>api(p,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})});
const post=(p,b)=>send('POST',p,b), patch=(p,b)=>send('PATCH',p,b);
const _cache=new Map();
function cached(key,ttl,fn){const c=_cache.get(key);if(c&&Date.now()-c.t<ttl)return c.p;const p=fn();_cache.set(key,{t:Date.now(),p});p.catch(()=>_cache.delete(key));return p;}
const invalidate=(...pre)=>{[..._cache.keys()].forEach(k=>{if(pre.some(p=>k.startsWith(p)))_cache.delete(k);});};

/* ---------------- node registry (labels for ids seen anywhere) ---------------- */
const NODES=new Map();
function remember(id,type,label,extra){if(!id)return;const o=NODES.get(id)||{};NODES.set(id,Object.assign(o,{id,type:type||o.type||typeOf(id),label:label||o.label||shortId(id)},extra||{}));return NODES.get(id);}
function typeOf(id){const p=String(id).split(':')[0];return PREFIX_TYPE[p]||'note';}
function shortId(id){const [p,v]=String(id).split(/:(.*)/);if(p==='tag')return'#'+v;return v&&UUIDRE.test(v)?p+':'+v.slice(0,8):String(id);}
function validNode(id){const m=String(id||'').match(/^([a-z]+):(.+)$/);if(!m||!PREFIX_TYPE[m[1]])return false;return m[1]==='tag'||m[1]==='more'||UUIDRE.test(m[2]);}
function nodeInfo(id){
  if(!validNode(id))return null;
  if(id.startsWith('tag:')){const t=id.slice(4);return{id,type:'tag',label:'#'+t,tag:t};}
  const n=NODES.get(id);return n?{...n}:{id,type:typeOf(id),label:shortId(id)};
}
function rememberTask(t){return remember('task:'+t.id,'task',t.title,{status:t.status,due:t.due_at});}
function rememberServer(n){const type=SERVER_TYPE[n.type]||typeOf(n.id);return remember(n.id,type,n.type==='tag'?'#'+n.label:n.label);}
function resolveShort(s){ // "note:1a2b3c4d" (as printed by the terminal) -> full id
  if(validNode(s))return s;
  const m=String(s).match(/^([a-z]+):([0-9a-f]{4,})$/i);if(!m)return null;
  const hit=[...NODES.keys()].filter(k=>k.startsWith(m[1]+':'+m[2].toLowerCase()));return hit.length===1?hit[0]:null;
}

/* ---------------- shared data loaders ---------------- */
let TAGLIST=[],TAGUSE={},TAGALIAS={},COUNTS=null,REVIEW=null;
const loadTags=()=>cached('tags',300000,()=>get('/tags').then(d=>{
  const list=(d.tags||[]).map(t=>typeof t==='string'?{n:t,u:0}:t);
  TAGUSE={};list.forEach(t=>TAGUSE[t.n]=t.u||0);
  TAGLIST=list.map(t=>t.n).sort((a,b)=>(TAGUSE[b]-TAGUSE[a])||a.localeCompare(b));
  TAGALIAS={};(d.aliases||[]).forEach(a=>{if(a&&a.a)TAGALIAS[String(a.a).toLowerCase()]=a.c;});
  return TAGLIST;}));
const loadCounts=()=>cached('counts',20000,()=>Promise.all([get('/today'),get('/review').catch(()=>({counts:{}}))]).then(([t,r])=>{COUNTS=t.counts||{};REVIEW=r.counts||{};emit('counts');return{counts:COUNTS,review:REVIEW};}));
const loadTasks=(q)=>cached('tasks:'+q,15000,()=>get('/tasks?'+q).then(d=>{(d.tasks||[]).forEach(rememberTask);return d.tasks||[];}));
async function canonicalTag(name){
  await loadTags().catch(()=>{});
  const t=String(name||'').trim().replace(/^#/,'');if(!t)return null;
  const lo=t.toLowerCase();
  const exact=TAGLIST.find(x=>x.toLowerCase()===lo);if(exact)return exact;
  if(TAGALIAS[lo])return TAGALIAS[lo];
  return null;
}
// topic -> node id: app-free resolution used by open/map and the mind-map box
async function resolveTopic(q){
  if(!q)return null;q=String(q).trim();
  const s=resolveShort(q);if(s)return s;
  if(q.startsWith('#')||q.startsWith('tag:')){const t=await canonicalTag(q.replace(/^tag:/,''));return t?'tag:'+t:null;}
  const t=await canonicalTag(q);
  const ms=await get('/map/search?q='+encodeURIComponent(q)).catch(()=>({results:[]}));
  const lo=q.toLowerCase();
  const exact=(ms.results||[]).find(r=>(r.name||'').toLowerCase()===lo);
  if(exact){remember(exact.id,exact.id.startsWith('p:')?'person':'concept',exact.name);return exact.id;}
  if(t)return'tag:'+t;
  if((ms.results||[]).length){const r=ms.results[0];remember(r.id,r.id.startsWith('p:')?'person':'concept',r.name);return r.id;}
  const sr=await post('/search',{query:q,mode:'lexical',limit:1}).catch(()=>({results:[]}));
  if((sr.results||[]).length){const r=sr.results[0];return remember('note:'+r.document_id,'note',r.title).id;}
  const tk=await loadTasks('status=all&q='+encodeURIComponent(q)).catch(()=>[]);
  if(tk.length)return'task:'+tk[0].id;
  return null;
}
const STATUS_CLS={READY:'todo',NEXT:'todo',SOMEDAY:'todo',INBOX:'todo',ACTIVE:'doing',IN_PROGRESS:'doing',WAITING:'blocked',BLOCKED:'blocked',DONE:'done',CANCELLED:'done'};
const stCls=s=>STATUS_CLS[String(s||'').toUpperCase()]||'todo';
const isDone=s=>['DONE','CANCELLED'].includes(String(s||'').toUpperCase());

function md(src){
  const inline=s=>esc(s).replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<b>$1</b>').replace(/(^|[^*])\*([^*\s][^*]*)\*/g,'$1<i>$2</i>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,(m,t,u)=>`<a href="${u}" target="_blank" rel="noopener noreferrer">${t}</a>`)
    .replace(/\[\[([^\]]+)\]\]/g,(m,t)=>`<a class="wl" data-find="${t}">${t}</a>`);
  let out='',inList=false,inCode=false,code=[];
  const close=()=>{if(inList){out+='</ul>';inList=false;}};
  for(const line of String(src||'').split('\n')){
    if(line.trim().startsWith('```')){if(inCode){out+=`<pre>${esc(code.join('\n'))}</pre>`;code=[];inCode=false;}else{close();inCode=true;}continue;}
    if(inCode){code.push(line);continue;}
    let m;
    if(m=line.match(/^#\s+(.*)/)){close();out+=`<h1>${inline(m[1])}</h1>`;}
    else if(m=line.match(/^#{2,6}\s+(.*)/)){close();out+=`<h2>${inline(m[1])}</h2>`;}
    else if(m=line.match(/^\s*[-*] \[( |x|X)\] (.*)/)){if(!inList){out+='<ul>';inList=true;}out+=`<li class="ck"><input type="checkbox" class="cb" disabled ${m[1]!==' '?'checked':''} aria-label="checklist item"> ${inline(m[2])}</li>`;}
    else if(m=line.match(/^\s*[-*+] (.*)/)){if(!inList){out+='<ul>';inList=true;}out+=`<li>${inline(m[1])}</li>`;}
    else if(m=line.match(/^\s*\d+[.)] (.*)/)){if(!inList){out+='<ul>';inList=true;}out+=`<li>${inline(m[1])}</li>`;}
    else if(m=line.match(/^> ?(.*)/)){close();out+=`<blockquote>${inline(m[1])}</blockquote>`;}
    else if(/^\s*(---+|\*\*\*+)\s*$/.test(line)){close();out+='<hr>';}
    else if(!line.trim()){close();}
    else{close();out+=`<p>${inline(line)}</p>`;}
  }
  if(inCode)out+=`<pre>${esc(code.join('\n'))}</pre>`;
  close();return out;
}
