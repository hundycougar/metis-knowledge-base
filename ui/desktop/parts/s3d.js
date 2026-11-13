/* ================= phase 2: task editor, tag picker, weather (same endpoints/payloads as classic) ================= */
const tagNorm=s=>String(s||'').toLowerCase().replace(/[^a-z0-9]/g,'');
const tagForm=s=>String(s||'').trim().toLowerCase().replace(/[\s_]+/g,'-').replace(/-{2,}/g,'-').replace(/^-+|-+$/g,'');
const tagStem=k=>k.length>4?k.replace(/(es|s)$/,''):k;
function tagLev(a,b,max){
  if(Math.abs(a.length-b.length)>max)return max+1;
  let prev=[];for(let j=0;j<=b.length;j++)prev.push(j);
  for(let i=1;i<=a.length;i++){const cur=[i];let best=i;
    for(let j=1;j<=b.length;j++){cur.push(Math.min(prev[j]+1,cur[j-1]+1,prev[j-1]+(a[i-1]===b[j-1]?0:1)));if(cur[j]<best)best=cur[j];}
    if(best>max)return max+1;prev=cur;}
  return prev[b.length];
}
function tagVocab(){ // built from the /tags cache (loadTags) the same way classic's loadTagVocab does
  const tags=TAGLIST.map(n=>({n,u:TAGUSE[n]||0,k:tagNorm(n)}));const byNorm={},aliases={};
  tags.forEach(t=>{if(!byNorm[t.k]||byNorm[t.k].u<t.u)byNorm[t.k]=t;});
  Object.entries(TAGALIAS).forEach(([a,c])=>{aliases[tagNorm(a)]=c;});
  return{tags,byNorm,aliases,uses:TAGUSE};
}
function tagOptions(v,text,chosen){ // ported from classic tagOptions: alias, match, near ("did you mean?"), explicit create
  const t=tagForm(text),k=tagNorm(text),out=[],seen={};
  const push=(name,kind,note)=>{if(!name||seen[name]||chosen.includes(name))return;seen[name]=1;out.push({name,uses:v.uses[name]||0,kind,note:note||''});};
  if(!k){v.tags.slice().sort((a,b)=>b.u-a.u).slice(0,12).forEach(x=>push(x.n,'popular'));return out;}
  const alias=v.aliases[k];if(alias)push(alias,'alias','“'+t+'” is an alias');
  const exact=v.byNorm[k];if(exact)push(exact.n,'match',exact.n!==t?'same tag':'');
  v.tags.filter(x=>x.k.includes(k)||x.n.includes(t)).sort((a,b)=>{const pa=a.k.indexOf(k)===0?0:1,pb=b.k.indexOf(k)===0?0:1;return pa-pb||b.u-a.u||a.n.length-b.n.length;}).slice(0,7).forEach(x=>push(x.n,'match'));
  if(!exact&&!alias&&k.length>=4){const st=tagStem(k),max=k.length>=7?2:1;
    v.tags.filter(x=>x.u>=2&&!seen[x.n]&&(tagStem(x.k)===st||tagLev(x.k,k,max)<=max)).sort((a,b)=>b.u-a.u).slice(0,3).forEach(x=>push(x.n,'near','did you mean?'));}
  if(!exact&&!alias&&t&&!chosen.includes(t))out.push({name:t,uses:0,kind:'create',note:''});
  return out;
}
function tagPicker(initial){
  let chosen=(initial||[]).map(x=>String(x).toLowerCase()),text='',hi=-1,open=false;
  const el=h(`<div class="tp"><div class="tpbox"><input class="tpin" placeholder="add tags…" aria-label="Tags" autocomplete="off"></div><div class="tpmenu" role="listbox" hidden></div></div>`);
  const box=$('.tpbox',el),inp=$('.tpin',el),menu=$('.tpmenu',el);
  const opts=()=>open?tagOptions(tagVocab(),text,chosen):[];
  const cur=o=>hi>=0?hi:Math.max(0,o.findIndex(x=>x.kind!=='near'));
  const drawChips=()=>{box.querySelectorAll('.tpchip').forEach(c=>c.remove());
    chosen.forEach(t=>{const c=h(`<span class="tpchip" title="${esc(TAGUSE[t]!=null?TAGUSE[t]+' uses':'new tag')}"><span class="tpn">#${esc(t)}</span><span class="tpx" role="button" aria-label="Remove tag ${esc(t)}">×</span></span>`);
      $('.tpx',c).onmousedown=e=>{e.preventDefault();chosen=chosen.filter(x=>x!==t);drawChips();drawMenu();};box.insertBefore(c,inp);});};
  const drawMenu=()=>{const o=opts();if(!o.length){menu.hidden=true;return;}const c=cur(o);menu.hidden=false;
    menu.innerHTML=o.map((x,i)=>`<div class="tpopt${i===c?' hi':''}${x.kind==='near'?' near':''}" data-i="${i}" role="option">${x.kind==='create'?`+ Create new tag “<b>${esc(x.name)}</b>”`:`#${esc(x.name)}${x.uses?` <span class="faint">· ${x.uses}</span>`:''}${x.note?` <span class="faint">— ${esc(x.note)}</span>`:''}`}</div>`).join('');};
  const add=name=>{const n=tagForm(name);if(n&&!chosen.includes(n))chosen.push(n);text='';inp.value='';hi=-1;open=false;drawChips();drawMenu();}; // menu closes after a pick so it never covers the save button; typing reopens it
  const leftover=()=>{if(!text.trim())return;const v=tagVocab(),k=tagNorm(text);add(v.aliases[k]||(v.byNorm[k]&&v.byNorm[k].n)||text);};
  menu.onmousedown=e=>{const o=e.target.closest('[data-i]');if(!o)return;e.preventDefault();const x=opts()[+o.dataset.i];if(x)add(x.name);};
  inp.oninput=()=>{text=inp.value;open=true;hi=-1;drawMenu();};
  inp.onfocus=()=>{open=true;drawMenu();};
  inp.onblur=()=>{leftover();open=false;menu.hidden=true;};
  inp.onkeydown=e=>{const o=opts();
    if(e.key==='Enter'||e.key===','||e.key==='Tab'){if(!text.trim()){if(e.key==='Enter')e.preventDefault();return;}e.preventDefault();const x=o[Math.min(cur(o),o.length-1)];add(x?x.name:text);}
    else if(e.key==='ArrowDown'){e.preventDefault();open=true;hi=Math.min(cur(o)+1,Math.max(o.length-1,0));drawMenu();}
    else if(e.key==='ArrowUp'){e.preventDefault();hi=Math.max(cur(o)-1,0);drawMenu();}
    else if(e.key==='Escape'){e.stopPropagation();open=false;menu.hidden=true;}
    else if(e.key==='Backspace'&&!text&&chosen.length){chosen.pop();drawChips();}};
  drawChips();
  return{el,value:()=>{leftover();return chosen.slice();},peek:()=>chosen.slice(),pending:()=>!!text.trim()};
}
const PRESETS=[['Low',20],['Normal',50],['High',75],['Critical',95]];
const presetOf=v=>v==null?50:PRESETS.reduce((a,b)=>Math.abs(b[1]-v)<Math.abs(a[1]-v)?b:a)[1];
function queuePaths(areas){const by={};areas.forEach(a=>by[a.id]=a);
  return areas.map(a=>{const n=[],seen={};let c=a;while(c&&!seen[c.id]){seen[c.id]=1;n.unshift(c.name);c=by[c.parent_area_id];}return{id:a.id,path:n.join(' › ')};}).sort((x,y)=>x.path.toLowerCase()<y.path.toLowerCase()?-1:1);}
const loadRefs=()=>Promise.all([cached('projects',120000,()=>get('/projects')).catch(()=>({projects:[]})),cached('engines',120000,()=>get('/engines')).catch(()=>({engines:[]})),loadTags().catch(()=>[])])
  .then(([p,a])=>({projects:p.projects||[],queues:queuePaths(a.engines||[])}));
// Editable statuses: the open ones. DONE goes through "mark done" (POST /complete, which also
// schedules the next recurring instance); delete/cancel are not offered here.
const EDIT_STATUSES=['INBOX','READY','ACTIVE','WAITING','BLOCKED','SCHEDULED','SOMEDAY'];
async function taskEditor(root,uuid,onDone){
  root.innerHTML=loadingHTML;
  invalidate('ent:'+uuid);
  const [ent,refs]=await Promise.all([get('/desktop/entity/'+uuid),loadRefs()]);const e=ent.entity;
  if(e.type!=='TASK')throw new Error('not a task');
  if(isDone(e.status)){root.innerHTML='<div class="empty">completed tasks are not edited here — reopen it first</div>';return;}
  const o={title:e.label||'',description:e.description||'',due:e.due_at?String(e.due_at).slice(0,10):(e.scheduled_at?String(e.scheduled_at).slice(0,10):''),
    est:e.estimated_minutes==null?'':String(e.estimated_minutes),imp:presetOf(e.importance),urg:presetOf(e.urgency),
    tags:(e.tags||[]).map(t=>String(t).toLowerCase()),project:e.project_id||'',area:e.area_id||'',status:e.status};
  const sel=(name,list,val)=>`<select class="in" name="${name}">${list.map(([v,l])=>`<option value="${esc(v)}"${String(v)===String(val)?' selected':''}>${esc(l)}</option>`).join('')}</select>`;
  const projOpts=[['','— none —'],...refs.projects.map(p=>[p.id,p.title+(p.status&&p.status!=='ACTIVE'?' ('+String(p.status).toLowerCase()+')':'')])];
  if(o.project&&!refs.projects.some(p=>p.id===o.project))projOpts.push([o.project,e.project||o.project]);
  const qOpts=[['','— none —'],...refs.queues.map(q=>[q.id,q.path])];
  if(o.area&&!refs.queues.some(q=>q.id===o.area))qOpts.push([o.area,e.area||o.area]);
  const stOpts=EDIT_STATUSES.includes(o.status)?EDIT_STATUSES:[o.status,...EDIT_STATUSES];
  root.innerHTML=`<form class="tedit" autocomplete="off"><div class="meta">${badge('task')}<span class="faint">editing · ${esc(shortId('task:'+uuid))}${e.recurrence_rule?' · ↻ recurring':''}</span></div>
    <label>Title<input class="in" name="title" value="${esc(o.title)}" required maxlength="500"></label>
    <label>Notes<textarea class="in" name="description" rows="5">${esc(o.description)}</textarea></label>
    <div class="trow"><label>Due<input class="in" type="date" name="due" value="${esc(o.due)}"></label>
      <label>Estimate (min)<input class="in" type="number" min="0" step="5" name="est" value="${esc(o.est)}"></label>
      <label>Status${sel('status',stOpts.map(s=>[s,s.charAt(0)+s.slice(1).toLowerCase()]),o.status)}</label></div>
    <div class="trow"><label>Importance${sel('imp',PRESETS.map(([l,v])=>[v,l]),o.imp)}</label><label>Urgency${sel('urg',PRESETS.map(([l,v])=>[v,l]),o.urg)}</label></div>
    <div class="trow"><label>Project${sel('project',projOpts,o.project)}</label><label>Engine${sel('area',qOpts,o.area)}</label></div>
    <label>Tags<span class="tpslot"></span></label>
    <div class="faint tmsg" style="font-size:11.5px;min-height:16px">${e.scheduled_at&&!e.due_at?'due shows the scheduled date (as in classic); it is only saved as a due date if you change it':''}</div>
    <div class="acts"><button class="btn pri" type="submit" data-act="save">save changes</button><button class="btn ghost" type="button" data-act="cancel">cancel</button></div></form>`;
  const f=$('form',root),tp=tagPicker(o.tags);$('.tpslot',f).appendChild(tp.el);const msg=$('.tmsg',f);
  const diff=()=>{const v=n=>f.elements[n].value,out={};
    const title=v('title').trim();if(title!==o.title)out.title=title;
    if(v('description')!==o.description)out.description=v('description')||null;
    if(v('due')!==o.due)out.due_at=v('due')?v('due')+'T00:00:00+00:00':null;
    if(v('est')!==o.est)out.estimated_minutes=v('est')?Number(v('est')):null;
    if(+v('imp')!==o.imp)out.importance=+v('imp');if(+v('urg')!==o.urg)out.urgency=+v('urg');
    if(v('project')!==o.project)out.project_id=v('project')||null;
    if(v('area')!==o.area)out.area_id=v('area')||null;
    if(v('status')!==o.status)out.status=v('status');
    const tg=tp.value();if(tg.slice().sort().join()!==o.tags.slice().sort().join())out.tags=tg;
    return out;};
  f.addEventListener('click',ev=>{if(ev.target.closest('[data-act="cancel"]'))onDone(false);});
  f.addEventListener('keydown',ev=>{if(ev.key==='Escape')ev.stopPropagation();});
  f.addEventListener('submit',async ev=>{ev.preventDefault();const b=$('[data-act="save"]',f);
    if(!f.elements.title.value.trim()){msg.textContent='A task needs a title.';return;}
    const d=diff(),n=Object.keys(d).length;if(!n){msg.textContent='nothing changed';return;}
    if(!armed(b,`save ${n} change${n>1?'s':''} (${Object.keys(d).join(', ').replace('_at','').replace('_id','')})?`))return;
    b.disabled=true;msg.textContent='saving…';
    try{await patch('/tasks/'+uuid,d);toast('✓ saved: '+trunc(d.title||o.title,60));
      invalidate('tasks:','ent:','counts','graph:','tags');if(d.tags)loadTags().catch(()=>{});emit('tasks');loadCounts().catch(()=>{});onDone(true);}
    catch(err){b.disabled=false;b.dataset.armed='';b.classList.remove('arm');b.textContent='save changes';msg.textContent='save failed: '+err.message;}});
  f.elements.title.focus();
}
/* weather (server-side Open-Meteo, cached 30 min there; 10 min here) */
const loadWeather=()=>cached('wx',600000,()=>get('/desktop/weather'));
function wxLine(w){
  if(!w||!w.available)return '';const c=w.current||{},d=(w.days||[])[0]||{};const r=v=>v==null?'?':Math.round(v);
  return `<span class="wxnow" title="${esc(w.location)} · ${esc(w.source)}${w.observed_at?' · observed '+esc(String(w.observed_at).slice(11,16))+' CT':''}${w.stale?' · (cached, service unreachable)':''}${(w.days||[])[1]?' · tomorrow '+esc(w.days[1].summary)+' '+r(w.days[1].high_f)+'°/'+r(w.days[1].low_f)+'°':''}">${esc(w.location.replace(', FL',''))} ${r(c.temp_f)}°F · ${esc(c.summary)}${d.high_f!=null?` · H ${r(d.high_f)}° L ${r(d.low_f)}°`:''}${d.precip_prob?` · ${r(d.precip_prob)}% rain`:''}</span>`;
}
function untilTxt(iso){const s=(new Date(iso)-Date.now())/1000;if(s<60)return Math.max(0,Math.round(s))+'s';if(s<5400)return Math.round(s/60)+'m';if(s<172800)return Math.round(s/3600)+'h';return Math.round(s/86400)+'d';}
