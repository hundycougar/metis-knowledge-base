"use strict";
/* ================= terminal ================= */
const CMDS=['help','search','open','new','tags','tag','today','tasks','inbox','map','groom','jobs','refresh','classic','clear','theme','retro','whoami','date','history','exit'];
const TASK_VIEWS=['open','today','upcoming','waiting','next','someday','done'];
const HELP=[['help','show this help'],['search <query>','hybrid knowledge search + matching tasks, people, tags'],['open <id|name|app>','open an item (or app) in its own window'],['new task <title>','create a task (same as classic New task; asks y to confirm)'],['new note <title> [-- text]','create a note (same as classic New note; asks y to confirm)'],['tags [filter]','most-used tags (optionally filtered)'],['tag <name>','items with a tag'],['today [YYYY-MM-DD|yesterday]','daily view: meetings, priorities, tasks due (or another day)'],['tasks [view]','tasks: open|today|upcoming|waiting|next|someday|done'],['inbox','captures + triage proposals awaiting review'],['map <topic>','open the mind map centered on a topic, #tag or id'],['groom','pending grooming suggestions'],['jobs','background job status (cron runs, agent jobs, alerts)'],['refresh','reload data in all windows'],['classic','back to the classic interface'],['theme <hub|graphite|ember>','switch color theme'],['retro [on|off]','old-school scanline mode'],['history','command history'],['clear','clear the screen  (Ctrl+L)']];
const HKEY='metis.desktop.termhist.v1';
let THIST=[],TPEND=null;try{THIST=JSON.parse(localStorage.getItem(HKEY)||'[]');}catch(e){}
const pad=(s,n)=>s+' '.repeat(Math.max(1,n-s.length));
const PS1=`<span class="ps1">owner<span class="d">@</span>metis <span class="p">~</span> <span class="d">$</span></span>`;
function itemLine(n,extra=''){
  const s=shortId(n.id);
  return `<span class="t-${n.type}">${pad('['+n.type+']',10)}</span><span class="lnk" data-open="${esc(n.id)}">${esc(s)}</span>${' '.repeat(Math.max(1,15-s.length))}${esc(trunc(n.label,90))}${n.status?' <span class="'+({todo:'muted',doing:'warn',blocked:'err',done:'ok'}[stCls(n.status)])+'">· '+esc(String(n.status).toLowerCase())+'</span>':''}${extra}${n.tags&&n.tags.length?'  <span class="faint">'+n.tags.slice(0,4).map(t=>'#'+esc(t)).join(' ')+'</span>':''}`;
}
const taskNode=t=>({id:'task:'+t.id,type:'task',label:t.title,status:t.status,tags:t.tags});
function buildTerminal(body,w){
  const root=h(`<div class="term" aria-label="Terminal"><div class="out" role="log" aria-live="polite"></div><div class="inline">${PS1}&nbsp;<span class="typed"></span></div><input class="tin" aria-label="Terminal command input" autocomplete="off" autocapitalize="off" spellcheck="false"></div>`);
  body.appendChild(root);
  const out=$('.out',root),typed=$('.typed',root),inp=$('.tin',root);
  let hi=THIST.length,draft='',batch=0,queue=Promise.resolve();
  const print=(html,cls='')=>{if(html.includes('\n')&&cls!=='raw'){html.split('\n').forEach(l=>print(l,(cls+' clip').trim()));return;}const d=document.createElement('div');d.className='ol '+cls;d.innerHTML=html;d.style.animationDelay=Math.min(batch++*16,480)+'ms';out.appendChild(d);return d;};
  const scroll=()=>{root.scrollTop=root.scrollHeight;};
  const render=()=>{const v=inp.value,p=inp.selectionStart==null?v.length:inp.selectionStart;typed.innerHTML=esc(v.slice(0,p))+'<span class="cur">'+(v[p]?esc(v[p]):'&nbsp;')+'</span>'+esc(v.slice(p+1));};
  const focus=()=>{inp.focus({preventScroll:true});root.classList.add('focused');render();};
  root.addEventListener('mouseup',()=>{if(!String(getSelection()))focus();});
  inp.addEventListener('focus',()=>root.classList.add('focused'));
  inp.addEventListener('blur',()=>root.classList.remove('focused'));
  ['input','select','keyup','click'].forEach(ev=>inp.addEventListener(ev,render));
  root.addEventListener('click',e=>{
    const o=e.target.closest('[data-open]');if(o){run('open '+o.dataset.open,true);return;}
    const td=e.target.closest('[data-todayday]');if(td){const w=openWin('today');if(w&&w.api&&w.api.goDay)w.api.goDay(td.dataset.todayday);return;}
    const r=e.target.closest('[data-run]');if(r){run(r.dataset.run,true);}
  });
  print(`<span class="banner">◆ <b>Metis shell</b> <span class="muted">· personal ops console</span> <span class="beta">beta</span></span>`);
  print(`<span class="ok">●</span> <span class="muted">live data · reads and writes use the same API as the classic view</span>`);
  print(`<span class="faint">type</span> <span class="lnk" data-run="help">help</span> <span class="faint">to begin · Tab completes · ↑/↓ history · Ctrl+\` toggles</span>`);
  print('');
  const complete=()=>{
    const v=inp.value;const m=v.match(/^(\s*)(\S*)$/);
    let word,pool,prefix;
    if(m){word=m[2];pool=CMDS;prefix=m[1];}
    else{
      const mm=v.match(/^(\s*\S+\s+)(.*)$/);const cmd=v.trim().split(/\s+/)[0];
      prefix=mm[1];word=mm[2];
      pool=cmd==='new'?['task','note']:cmd==='tag'||cmd==='map'?TAGLIST:cmd==='open'?DESK_APPS:cmd==='tasks'?TASK_VIEWS:cmd==='theme'?THEMES.map(t=>t.id):cmd==='retro'?['on','off']:[];
    }
    const c=pool.filter(p=>p.toLowerCase().startsWith(word.toLowerCase())).slice(0,200);
    if(!c.length)return;
    if(c.length===1){inp.value=prefix+c[0]+' ';}
    else{
      let cp=c[0];c.forEach(x=>{while(!x.toLowerCase().startsWith(cp.toLowerCase()))cp=cp.slice(0,-1);});
      if(cp.length>word.length)inp.value=prefix+cp;
      else{batch=0;print(PS1+' <span class="cmdl">'+esc(v)+'</span>');print(c.slice(0,40).map(x=>`<span class="acc">${esc(x)}</span>`).join('  ')+(c.length>40?` <span class="faint">… ${c.length-40} more</span>`:''));scroll();}
    }
    inp.setSelectionRange(inp.value.length,inp.value.length);render();
  };
  inp.addEventListener('keydown',e=>{
    if(e.key==='Enter'){e.preventDefault();const v=inp.value;inp.value='';run(v);render();}
    else if(e.key==='Tab'){e.preventDefault();complete();}
    else if(e.key==='ArrowUp'){e.preventDefault();if(hi===THIST.length)draft=inp.value;if(hi>0){hi--;inp.value=THIST[hi];}inp.setSelectionRange(inp.value.length,inp.value.length);render();}
    else if(e.key==='ArrowDown'){e.preventDefault();if(hi<THIST.length){hi++;inp.value=hi===THIST.length?draft:THIST[hi];}inp.setSelectionRange(inp.value.length,inp.value.length);render();}
    else if(e.ctrlKey&&e.key.toLowerCase()==='l'){e.preventDefault();out.innerHTML='';}
    else if(e.ctrlKey&&e.key.toLowerCase()==='c'&&!String(getSelection())){e.preventDefault();print(PS1+' '+esc(inp.value)+'<span class="muted">^C</span>');inp.value='';render();scroll();}
    else requestAnimationFrame(render);
  });
  function run(raw,fromClick){
    const v=raw.trim();
    if(v){if(THIST[THIST.length-1]!==v)THIST.push(v);THIST=THIST.slice(-100);try{localStorage.setItem(HKEY,JSON.stringify(THIST));}catch(e){}}
    hi=THIST.length;draft='';
    queue=queue.then(async()=>{
      batch=0;print(PS1+' <span class="cmdl">'+esc(raw)+'</span>');scroll();
      const [cmd,...rest]=v.split(/\s+/);const arg=rest.join(' ');
      const spin=print('<span class="faint">…</span>','pending');
      try{
        const pend=TPEND;TPEND=null;
        if(pend&&/^(y|yes)$/i.test(v))await pend.go();
        else{if(pend)print('<span class="faint">cancelled: '+esc(pend.what)+'</span>');if(!(pend&&/^(n|no)$/i.test(v)))await exec(cmd,arg);}
      }catch(err){print('error: '+esc(err.message),'err');}
      spin.remove();scroll();
    });
    if(fromClick)focus();
    return queue;
  }
  const enc=encodeURIComponent;
  async function exec(cmd,arg){
    switch((cmd||'').toLowerCase()){
    case '':return;
    case 'help':print(HELP.map(([c,d])=>`  <span class="acc">${esc(pad(c,29))}</span><span class="muted">${esc(d)}</span>`).join('\n'));return;
    case 'search':{
      if(!arg){print('usage: search &lt;query&gt;','err');return;}
      let mode='hybrid';
      const [sr0,tk,pp]=await Promise.all([post('/search',{query:arg,mode:'hybrid',limit:12}).catch(e=>({error:e.message})),
        loadTasks('status=all&q='+enc(arg)).catch(()=>[]),get('/people?q='+enc(arg)).catch(()=>({people:[]}))]);
      let sr=sr0;if(sr.error){mode='lexical';sr=await post('/search',{query:arg,mode:'lexical',limit:12}).catch(e=>({error:e.message,results:[]}));}
      await loadTags().catch(()=>{});
      const lo=arg.toLowerCase(),tg=TAGLIST.filter(t=>t.toLowerCase().includes(lo)).slice(0,10);
      const notes=(sr.results||[]).map(r=>({...remember('note:'+r.document_id,'note',r.title),snip:r.snippet}));
      const ppl=(pp.people||[]).map(p=>remember('p:'+p.id,'person',p.display_name));
      const n=notes.length+tk.length+ppl.length;
      print(`<span class="muted">${n} result${n===1?'':'s'} for</span> "<span class="acc">${esc(arg)}</span>" <span class="faint">· ${mode} knowledge search${sr.error?' failed: '+esc(sr.error):''}</span>`);
      if(notes.length)print(notes.map(x=>itemLine(x)).join('\n'));
      if(tk.length)print(tk.slice(0,10).map(t=>itemLine(taskNode(t))).join('\n'));
      if(ppl.length)print(ppl.map(x=>itemLine(x)).join('\n'));
      if(tg.length)print('<span class="muted">tags:</span> '+tg.map(t=>`<span class="lnk t-tag" data-run="tag ${esc(t)}">#${esc(t)}</span>`).join('  '));
      if(!n&&!tg.length)print('<span class="faint">  (nothing found)</span>');
      const first=notes[0]||ppl[0]||(tk[0]&&taskNode(tk[0]));
      if(first)print(`<span class="faint">tip: </span><span class="lnk" data-run="open ${esc(first.id)}">open ${esc(shortId(first.id))}</span><span class="faint"> or click any id</span>`);
      return;}
    case 'open':{
      if(!arg){print('usage: open &lt;id|name|app&gt;','err');return;}
      const a=arg.toLowerCase();
      if(APPS[a]&&a!=='item'){openWin(a,null,null,{quiet:true});print(`<span class="ok">✓</span> opened ${LABEL[a]}`);return;}
      const id=await resolveTopic(arg);
      if(id&&openWin('item',id,null,{quiet:true})){print(`<span class="ok">✓</span> opened ${esc(nodeInfo(id).label)} <span class="faint">(${esc(shortId(id))})</span>`);return;}
      print(`open: nothing matching "${esc(arg)}"`,'err');return;}
    case 'new':{ // creates through the same endpoints as classic (POST /tasks, POST /notes); always asks first
      const m=arg.match(/^(task|note)\s+(.+)$/i);
      if(!m){print('usage: new task &lt;title&gt;  |  new note &lt;title&gt; [-- text]','err');return;}
      const kind=m[1].toLowerCase();let title=m[2].trim(),text='';
      if(kind==='note'){const i=title.indexOf(' -- ');if(i>=0){text=title.slice(i+4).trim();title=title.slice(0,i).trim();}}
      if(!title){print('a title is required','err');return;}
      if(title.length>500){print('title is too long (max 500 characters)','err');return;}
      const what=`new ${kind} “${trunc(title,80)}”`;
      TPEND={what,go:async()=>{
        if(kind==='task'){const r=await post('/tasks',{title});const t=r.task||r;
          if(t&&t.id){rememberTask(t);print(`<span class="ok">✓</span> created task <span class="lnk" data-open="task:${esc(t.id)}">${esc(shortId('task:'+t.id))}</span> ${esc(trunc(title,80))}`);}else print('<span class="ok">✓</span> task created');
          invalidate('tasks:','counts');emit('tasks');loadCounts().catch(()=>{});}
        else{const r=await post('/notes',{title,content_markdown:text?text+'\n':'# '+title+'\n',tags:[]});const id=r.id||(r.note&&r.note.id)||r.document_id;
          if(id){remember('note:'+id,'note',title);print(`<span class="ok">✓</span> created note <span class="lnk" data-open="note:${esc(id)}">${esc(shortId('note:'+id))}</span> ${esc(trunc(title,80))} <span class="faint">· open it and ✎ edit note to change the text</span>`);}else print('<span class="ok">✓</span> note created');
          invalidate('counts');loadCounts().catch(()=>{});}
      }};
      print(`<span class="warn">?</span> create ${esc(what)}? type <span class="acc">y</span> to confirm, anything else cancels`);
      return;}
    case 'tags':{
      await loadTags();
      const lo=arg.replace(/^#/,'').toLowerCase(),list=TAGLIST.filter(t=>!lo||t.toLowerCase().includes(lo));
      print(`<span class="muted">${list.length} of ${TAGLIST.length} tags${lo?' matching "'+esc(lo)+'"':''} · most used first${list.length>80?' · showing 80':''}</span>`);
      print(list.slice(0,80).map(t=>`<span class="lnk t-tag" data-run="tag ${esc(t)}">#${esc(t)}</span><span class="faint">(${TAGUSE[t]||0})</span>`).join('  '));return;}
    case 'tag':{
      if(!arg){print('usage: tag &lt;name&gt;','err');return;}
      const t=await canonicalTag(arg);
      if(!t){print(`tag: unknown tag "${esc(arg)}" · try <span class="lnk" data-run="tags ${esc(arg.replace(/^#/,''))}">tags ${esc(arg.replace(/^#/,''))}</span>`,'err');return;}
      const g=await get('/desktop/graph?id='+enc('tag:'+t)+'&limit=60');
      const nb=g.neighbours.map(rememberServer);
      print(`<span class="t-tag">#${esc(t)}</span> <span class="muted">· ${g.total} items (${Object.entries(g.by_type||{}).map(([k,v])=>v+' '+(TYPE_PLURAL[SERVER_TYPE[k]]||k)).join(', ')})${g.truncated?' · showing '+nb.length:''}</span>  <span class="lnk" data-run="map #${esc(t)}">[map]</span>`);
      print(nb.map(n=>itemLine(n)).join('\n')||'<span class="faint">  (no items)</span>');return;}
    case 'today':{
      const a=(arg||'').trim().toLowerCase(),T=todayISO();
      const day=!a||a==='today'?T:a==='yesterday'?shiftDay(T,-1):a==='tomorrow'?shiftDay(T,1):/^[+-]\d{1,3}$/.test(a)?shiftDay(T,+a):a;
      if(!DAY_RE.test(day)||isNaN(dayDate(day))){print('usage: today [YYYY-MM-DD|yesterday|tomorrow|-N]','err');return;}
      if(day!==T){   // another day: read-only GET /daily?date= (no due-today list, that is only meaningful for today)
        const d=await get('/daily?date='+enc(day));
        print(`<span class="acc">${esc(fmtDate(dayDate(day)))}</span> <span class="faint">· ${d.exists?'daily record':'no daily record'}${d.legacy_markdown?' · pre-cutover':''}</span>${d.one_thing?`  <span class="muted">· one thing:</span> ${esc(trunc(d.one_thing,90))}`:''}  <span class="lnk" data-todayday="${esc(day)}">[open in Today]</span>`);
        const mt=d.meetings||[];
        print(mt.length?mt.map(m=>`  <span class="acc">${esc(pad(m.time||'—',13))}</span>${esc(trunc(m.title,80))}${m.is_work?'':' <span class="faint">(personal)</span>'}`).join('\n'):'  <span class="faint">no meetings recorded</span>');
        const pr=d.priorities||[];print(pr.length?'<span class="muted">priorities:</span>\n'+pr.slice(0,8).map(p=>'  '+(p.done?'<span class="ok">✓</span>':'•')+' '+esc(trunc(p.title||p.text||p.label||'',90))+(p.when?' <span class="faint">'+esc(p.when)+'</span>':'')).join('\n'):'<span class="faint">no priorities snapshot</span>');
        if(d.notes)print('<span class="muted">notes:</span>\n'+esc(trunc(d.notes,600)));
        return;}
      const [d,tk]=await Promise.all([get('/daily'),loadTasks('view=today')]);await loadCounts().catch(()=>{});
      print(`<span class="acc">${esc(fmtDate())}</span>${d.one_thing?`  <span class="muted">· one thing:</span> ${esc(trunc(d.one_thing,90))}`:''}`);
      const mt=d.meetings||[];
      print(mt.length?mt.map(m=>`  <span class="acc">${esc(pad(m.time||'—',13))}</span>${esc(trunc(m.title,80))}${m.is_work?'':' <span class="faint">(personal)</span>'}`).join('\n'):'  <span class="faint">no meetings on the calendar</span>');
      const pr=d.priorities||[];if(pr.length)print('<span class="muted">priorities:</span>\n'+pr.slice(0,6).map(p=>'  • '+esc(trunc(p.title||p.text||p.label||JSON.stringify(p),90))).join('\n'));
      print(`<span class="muted">due today (${tk.length}):</span>`+(tk.length?'\n'+tk.slice(0,10).map(t=>itemLine(taskNode(t))).join('\n'):' <span class="faint">nothing</span>'));
      if(COUNTS)print(`<span class="faint">${COUNTS.inbox} in inbox · ${(REVIEW||{}).proposals||0} proposals · ${(REVIEW||{}).grooming||0} grooming · ${COUNTS.open_tasks} open tasks</span>`);
      return;}
    case 'tasks':{
      const v=(arg||'open').toLowerCase();if(!TASK_VIEWS.includes(v)){print('usage: tasks ['+TASK_VIEWS.join('|')+']','err');return;}
      const tk=await loadTasks(v==='done'?'status=done':'view='+v);
      print(`<span class="muted">${tk.length} ${v} task${tk.length===1?'':'s'}</span>  <span class="lnk" data-run="open tasks">[open tasks]</span>`);
      print(tk.slice(0,40).map(t=>itemLine(taskNode(t),t.due_at?` <span class="muted">due ${esc(fmtDue(t.due_at))}</span>`:'')).join('\n')||'<span class="faint">  (none)</span>');return;}
    case 'inbox':{
      const [pr,ib]=await Promise.all([get('/proposals'),get('/inbox')]);
      const P=pr.proposals||[],I=(ib.items||[]).filter(i=>!P.some(p=>p.inbox_item_id===i.id));
      if(!P.length&&!I.length){print('inbox zero ✨','ok');return;}
      print(`<span class="muted">${P.length} triage proposal${P.length===1?'':'s'} · ${I.length} other capture${I.length===1?'':'s'} awaiting review</span>  <span class="lnk" data-run="open inbox">[open inbox]</span>`);
      print([...P.map(p=>`  <span class="warn">${esc(pad(String(p.action||'?').toLowerCase(),10))}</span><span class="faint">${esc(pad(fmtWhen(p.captured_at),18))}</span>${esc(trunc((p.proposed&&p.proposed.title)||p.captured_text,80))}`),
             ...I.map(i=>`  <span class="faint">${esc(pad('capture',10))}${esc(pad(fmtWhen(i.captured_at),18))}</span>${esc(trunc(i.captured_text,80))}`)].join('\n'));return;}
    case 'map':{
      if(!arg){print('usage: map &lt;topic&gt;','err');return;}
      const id=await resolveTopic(arg);
      if(!id){print(`map: no topic matching "${esc(arg)}"`,'err');return;}
      openWin('mindmap',id,null,{quiet:true});
      print(`<span class="ok">✓</span> mind map centered on <span class="t-${nodeInfo(id).type}">${esc(nodeInfo(id).label)}</span>`);return;}
    case 'groom':{
      const g=await get('/grooming?limit=12');const c=g.counts||{},tot=Object.values(c).reduce((a,b)=>a+b,0);
      if(!tot){print('no pending suggestions','ok');return;}
      print(`<span class="muted">${tot} pending suggestions (${Object.entries(c).map(([k,v])=>v+' '+k.toLowerCase().replace('_',' ')).join(', ')})</span>  <span class="lnk" data-run="open grooming">[review]</span>`);
      print((g.suggestions||[]).map(s=>`  <span class="warn">${esc(pad(s.kind.toLowerCase(),13))}</span>${esc(trunc(s.title,70))}  <span class="faint">${((s.payload||{}).members||[]).slice(0,4).map(m=>'#'+esc(m)).join(' ')}</span>`).join('\n'));return;}
    case 'jobs':{
      const [j,al]=await Promise.all([refreshJobs(),get('/health/alerts').catch(()=>({alerts:[]}))]);
      if(j.error){print('jobs: '+esc(j.error),'err');return;}
      if(j.cron&&j.cron.available){
        const js=j.cron.jobs.filter(x=>x.runs!==0).sort((a,b)=>String(b.last_start).localeCompare(String(a.last_start)));
        print(js.map(x=>`  ${x.last_rc!==0?'<span class="err">✗</span>':x.stale?'<span class="warn">!</span>':'<span class="ok">✓</span>'} ${esc(pad(x.name.replace(/^metis-/,''),24))}<span class="muted">${esc(pad('last '+ago(x.last_start),14))}</span>${esc(pad('rc='+x.last_rc,6))}<span class="faint">${x.runs_24h} runs/24h${x.failed_24h?' · '+x.failed_24h+' failed':''}${x.stale?' · late':''}</span>`).join('\n'));
      }else print('<span class="warn">cron status not available:</span> '+esc((j.cron||{}).reason||'unknown'));
      const aj=j.agent_jobs||[];print(`<span class="faint">agent jobs: ${aj.length?aj.filter(a=>a.status==='DONE').length+' done of last '+aj.length+' · latest '+ago(aj[0].created_at):'none'} · alerts: ${(al.alerts||[]).filter(a=>a.status!=='RESOLVED').length}</span>  <span class="lnk" data-run="open jobs">[open jobs]</span>`);
      return;}
    case 'refresh':_cache.clear();['counts','tasks','inbox','groom','jobs','refresh'].forEach(n=>emit(n));print('<span class="ok">✓</span> reloading all windows');return;
    case 'classic':print('→ classic view','muted');try{localStorage.setItem('metis.view.last','classic');}catch(e){}setTimeout(()=>{location.href='/';},200);return;
    case 'clear':out.innerHTML='';return;
    case 'theme':
      if(setTheme(arg.trim().toLowerCase()))print(`<span class="ok">✓</span> theme → ${esc(theme)}`);else print('usage: theme &lt;hub|graphite|ember&gt;  (green/cyan/amber also work)','err');return;
    case 'retro':{const a=arg.trim().toLowerCase();setRetro(a==='on'?true:a==='off'?false:!retroOn);print(`<span class="ok">✓</span> retro mode ${retroOn?'on':'off'}`);return;}
    case 'whoami':print('owner  <span class="faint">(signed in to Metis · Central time)</span>');return;
    case 'date':print(esc(fmtDate()+' '+fmtTime()+' CT'));return;
    case 'history':print(THIST.map((c,i)=>`  <span class="faint">${String(i+1).padStart(3)}</span>  <span class="lnk" data-run="${esc(c)}">${esc(c)}</span>`).join('\n'));return;
    case 'exit':setTimeout(()=>closeWin(w),150);print('bye 👋','muted');return;
    default:print(`command not found: ${esc(cmd)} · try <span class="lnk" data-run="help">help</span>`,'err');
    }
  }
  return{onFocus:focus,run};
}
