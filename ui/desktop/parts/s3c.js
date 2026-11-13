/* ================= shared bits for the data windows ================= */
const pick=o=>o==null?'':typeof o==='string'?o:(o.title||o.text||o.label||o.name||o.summary||'');
const loadingHTML='<div class="loading">loading…</div>';
const errHTML=(e,retry)=>`<div class="empty err">couldn't load: ${esc(e.message||e)}${retry?'<br><br><button class="btn" data-act="retry">retry</button>':''}</div>`;
function armed(b,label='confirm?'){ // two-click confirm for anything that changes data in bulk or merges
  if(b.dataset.armed==='1')return true;
  b.dataset.armed='1';b._t=b.innerHTML;b.innerHTML=esc(label);b.classList.add('arm');
  setTimeout(()=>{if(b.isConnected&&b.dataset.armed==='1'){b.dataset.armed='';b.innerHTML=b._t;b.classList.remove('arm');}},4000);
  return false;
}
function taskRow(t,opts={}){
  const done=isDone(t.status),rec=!!t.recurrence_rule,dis=done&&rec;
  rememberTask(t);
  return `<div class="row${done?' done':''}"><input type="checkbox" class="cb" data-toggle="${esc(t.id)}" ${done?'checked':''} ${dis||t.status==='CANCELLED'?'disabled title="recurring/cancelled tasks are reopened from the classic view"':''} aria-label="Mark ${esc(t.title)} ${done?'not done':'done'}">
    <span class="tt" data-open="task:${esc(t.id)}">${esc(t.title)}${rec?' <span class="faint" title="recurring">↻</span>':''}</span>
    ${opts.tags&&t.tags&&t.tags.length?`<span>${t.tags.slice(0,1).map(x=>`<span class="chip tag" data-tag="${esc(x)}">${esc(x)}</span>`).join('')}</span>`:''}
    <span class="st ${stCls(t.status)}">${esc(String(t.status||'').toLowerCase())}</span><span class="due">${esc(fmtDue(t.due_at))}</span>${opts.edit&&!done?`<button class="ed" data-edit="${esc(t.id)}" title="Edit task" aria-label="Edit ${esc(t.title)}">✎</button>`:''}</div>`;
}
const TASKS_BY_ID=new Map();
async function setTaskDone(id,done){
  let t=TASKS_BY_ID.get(id);
  // Today-window priorities come from the daily snapshot (id/title only): look the task up first so the
  // recurring confirm and the reopen guards below behave exactly as for rows from the task lists.
  if(!t||!('recurrence_rule' in t)){
    try{const e=(await get('/desktop/entity/'+id)).entity||{};t={id,title:e.label||(t&&t.title)||nodeInfo('task:'+id).label,status:e.status,recurrence_rule:e.recurrence_rule||null};}
    catch(e){t=t||{title:nodeInfo('task:'+id).label};}
  }
  if(done&&t.recurrence_rule&&!confirm(`"${t.title}" is recurring. Completing it schedules the next occurrence. Continue?`)){emit('tasks');return;}
  if(!done&&(t.recurrence_rule||String(t.status||'').toUpperCase()==='CANCELLED')){toast('recurring/cancelled tasks are reopened from the classic view','err');emit('tasks');return;}
  try{
    if(done)await post('/tasks/'+id+'/complete',{});
    else await patch('/tasks/'+id,{status:'READY'});
    toast((done?'✓ done: ':'reopened: ')+trunc(t.title,60));
  }catch(e){toast('task update failed: '+e.message,'err');}
  invalidate('tasks:','counts','ent:','daily');emit('tasks');loadCounts().catch(()=>{});
}
// Priority row in the Today window: same checkbox (data-toggle -> setTaskDone) as taskRow; done-state is
// the live one from GET /daily (priorities[].done), so completed priorities stay listed, checked and struck through.
function prioRow(p){
  const t=TASKS_BY_ID.get(String(p.id)),done=!!p.done,rec=!!(t&&t.recurrence_rule),dis=done&&rec,title=pick(p);
  return `<div class="row${done?' done':''}"><input type="checkbox" class="cb" data-toggle="${esc(p.id)}" ${done?'checked':''} ${dis?'disabled title="recurring tasks are reopened from the classic view"':''} aria-label="Mark ${esc(title)} ${done?'not done':'done'}">
    <span class="tt" data-open="task:${esc(p.id)}">${esc(title)}${rec?' <span class="faint" title="recurring">↻</span>':''}</span>
    ${p.when?`<span class="due"${p.overdue&&!done?' style="color:var(--danger)"':''}>${esc(p.when)}</span>`:''}</div>`;
}
function wireTasks(root){
  root.addEventListener('change',e=>{const c=e.target.closest('[data-toggle]');if(!c)return;c.disabled=true;setTaskDone(c.dataset.toggle,c.checked);});
  root.addEventListener('click',e=>{const b=e.target.closest('[data-edit]');if(!b||b.closest('.tedit'))return;e.stopPropagation();editTask(b.dataset.edit);});
}
function editTask(id){const t=TASKS_BY_ID.get(id);if(t)rememberTask(t);const w=openWin('item','task:'+id);if(w&&w.api&&w.api.edit)w.api.edit();}
const track=list=>{list.forEach(t=>TASKS_BY_ID.set(t.id,t));return list;};
function onBus(names,fn){names.forEach(n=>bus.addEventListener(n,fn));return()=>names.forEach(n=>bus.removeEventListener(n,fn));}

/* ================= today ================= */
// Meetings can be marked attended on the same days the notes box can be edited: post-cutover days with a daily record,
// and today (classic Daily shows the box whenever the day is editable). Read-only days keep the plain "✓ attended" text.
const canEditDay=d=>!!d&&!!d.editable&&(!!d.exists||d.date===todayISO());
function attCell(m,i,can){
  if(!can)return m.attended===true?' <span class="faint">✓ attended</span>':'';
  return ` <label class="att" title="Did you attend this meeting?"><input type="checkbox" class="cb" data-att="${i}" ${m.attended===true?'checked':''} aria-label="Attended ${esc(m.title)}"> attended</label>`;
}
/* Day navigation (2026-10-31): ◀ / date / ▶ / today, like the classic Daily page (localDay). The window follows the
   current day (sel=null) until another day is picked; the 5-minute refresh re-reads the selected day. Other days are
   read with GET /daily?date= only (read-only server-side): nothing here creates a daily record for them. */
const shiftDay=(iso,n)=>{const d=new Date(iso+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};
const dayDate=iso=>new Date(iso+'T12:00:00Z');
function dayLabel(iso){
  if(iso===todayISO())return'Today';
  const d=dayDate(iso),y=iso.slice(0,4)!==todayISO().slice(0,4);
  return d.toLocaleDateString('en-US',{timeZone:'UTC',weekday:'short',month:'short',day:'numeric',year:y?'numeric':undefined}).replace(/,/g,'');
}
const DAY_RE=/^\d{4}-\d{2}-\d{2}$/;
function buildToday(body,w){
  const root=h(`<div class="scroll pad today"><div class="tdnav" role="toolbar" aria-label="Choose a day">
      <button class="btn" type="button" data-day="prev" title="Previous day" aria-label="Previous day">◀</button>
      <input class="in tddate" type="date" aria-label="Day to show">
      <button class="btn" type="button" data-day="next" title="Next day" aria-label="Next day">▶</button>
      <button class="btn" type="button" data-day="today" hidden title="Back to today">today</button>
      <span class="faint tdrec" role="status"></span></div>
    <div class="tdA">${loadingHTML}</div><div class="tdN" hidden></div><div class="tdB"></div></div>`);body.appendChild(root);wireTasks(root);
  const A=$('.tdA',root),B=$('.tdB',root),dn=dailyNotes($('.tdN',root)),di=$('.tddate',root),tb=$('[data-day="today"]',root),rec=$('.tdrec',root);
  let busy=false,again=false,sel=null,DATES=null;   // sel: null = follow today; else the picked YYYY-MM-DD
  let MT={day:null,list:[]};                           // meetings as last drawn (for the attended checkboxes)
  const cur=()=>sel||todayISO();
  const loadDates=()=>cached('daily-dates',300000,()=>get('/daily/dates')).then(r=>{DATES=new Set(r.dates||[]);}).catch(()=>{});
  const head=()=>{const d=cur(),t=d===todayISO();di.value=d;tb.hidden=t;
    if(w)setWinTitle(w,t?'Today':dayLabel(d));
    rec.textContent=DATES?(DATES.has(d)?'● daily record':'no daily record'):'';
    rec.title=DATES?(DATES.has(d)?'A Daily View record exists for this day':'No Daily View record was saved for this day'):'';};
  const draw=async()=>{
    if(busy){again=true;return;}busy=true;again=false;
    const want=cur(),isT=want===todayISO();
    try{
      head();
      const [d,tk,wx]=await Promise.all([sel?cached('daily:'+want,60000,()=>get('/daily?date='+encodeURIComponent(want))):cached('daily',60000,()=>get('/daily')),
        isT?loadTasks('view=today').then(track):Promise.resolve(null),isT?loadWeather().catch(()=>null):Promise.resolve(null),loadDates()]);
      if(isT)await loadCounts().catch(()=>{});
      if(want!==cur()){again=true;return;}            // the day was switched while loading: draw the new one
      head();
      const c=COUNTS||{},r=REVIEW||{},mt=d.meetings||[],pr=d.priorities||[],otd=d.on_this_day||[];
      const nowHM=new Date().toLocaleTimeString('en-GB',{timeZone:TZ,hour:'2-digit',minute:'2-digit'}),past=want<todayISO();
      const when=isT?'today':'on '+dayLabel(want);
      dn.load(d);
      const canAtt=canEditDay(d);MT={day:want,list:mt};
      A.innerHTML=`<div class="hero"><div class="sun" aria-hidden="true"></div><div><div class="date">${esc(fmtDate(dayDate(want)))}</div><div class="wx">${isT?`${wx&&wx.available?wxLine(wx):'<span class="faint" title="'+esc(wx&&wx.reason||'weather unavailable')+'">weather unavailable</span>'} · <span class="faint">${esc(fmtClock())} CT</span>`:`<span class="faint">${past?'a past day':'an upcoming day'}${d.exists?'':' · no daily record'}${d.legacy_markdown?' · pre-cutover, read-only':''}</span> · <span class="lnk" data-day="today">back to today</span>`}</div>${d.one_thing?`<div class="wx">one thing: ${esc(trunc(pick(d.one_thing),120))}</div>`:''}</div></div>
       <h3 class="sec">Calendar</h3>${mt.length?`<div class="cal">${mt.map((m,i)=>{const hm=(String(m.time||'').match(/\d{1,2}:\d{2}/)||[''])[0].padStart(5,'0');const gone=past||(isT&&hm&&hm<nowHM);return `<div class="ev${gone?' past':''}"><span class="tm">${esc(m.time||'—')}</span><span>${m.document_id?`<span class="lnk" data-open="note:${esc(m.document_id)}">${esc(m.title)}</span>`:esc(m.title)} ${m.is_work?'<span class="chip">work</span>':''}${attCell(m,i,canAtt)}</span></div>`;}).join('')}</div>`:`<div class="faint">${d.legacy_markdown?'meetings for pre-cutover days are in the saved Daily View below':'no meetings '+esc(when)}</div>`}`;
      B.innerHTML=`${pr.length?`<h3 class="sec">Priorities${isT?'':' <span class="faint">· snapshot for '+esc(dayLabel(want))+', done-state is live</span>'}</h3><div class="rows prio">${pr.slice(0,8).map(p=>p&&p.id?prioRow(p):`<div class="row"><span class="tt">${esc(pick(p))}</span></div>`).join('')}</div>`:(isT?'':`<h3 class="sec">Priorities</h3><div class="faint">no priorities snapshot ${esc(when)}</div>`)}
       ${isT?`<h3 class="sec">Due today · ${tk.length}</h3><div class="rows">${tk.slice(0,12).map(t=>taskRow(t)).join('')||'<div class="faint">nothing due today</div>'}</div>
       ${tk.length>12?`<div class="faint" style="margin-top:4px"><span class="lnk" data-openapp="tasks">${tk.length-12} more in Tasks →</span></div>`:''}
       <h3 class="sec">At a glance</h3><div class="muted">${c.open_tasks??'?'} open tasks · ${c.waiting??0} waiting · <span class="lnk" data-openapp="inbox">${(c.inbox||0)+(r.proposals||0)} to triage</span> · <span class="lnk" data-openapp="grooming">${r.grooming||0} grooming</span> · ${c.documents??'?'} notes · ${c.tags??'?'} tags</div>`:''}
       ${d.legacy_markdown?`<details class="digest" open><summary class="sec">Saved Daily View (pre-cutover, read-only)</summary><div class="doc">${md(String(d.legacy_markdown))}</div></details>`:''}
       ${otd.length?`<h3 class="sec">On this day</h3><div class="rows">${otd.slice(0,6).map(o=>`<div class="row"><span class="tt"${o.id||o.document_id?` data-open="note:${esc(o.document_id||o.id)}"`:''}>${esc(trunc(pick(o),100))}</span><span class="due">${esc(o.ago||o.year||o.date||'')}</span></div>`).join('')}</div>`:''}
       ${d.digest?`<details class="digest"><summary class="sec">Daily digest</summary><div class="doc">${md(String(d.digest))}</div></details>`:''}
       ${d.quiz&&d.quiz.question?`<details class="digest"><summary class="sec">Quiz</summary><p>${esc(d.quiz.question)}</p><details><summary class="faint">answer</summary><p>${esc(d.quiz.answer||'')}</p></details></details>`:''}`;
    }catch(e){if(want===cur()){A.innerHTML=errHTML(e,true);B.innerHTML='';}else again=true;}
    finally{busy=false;if(again)setTimeout(draw,0);}
  };
  // Switch days. Unsaved notes: ask first (same idea as closing a window with unsaved edits); if you go ahead the
  // text stays as this device's draft for that day and is offered again when you come back to it.
  const goDay=target=>{
    if(!target||!DAY_RE.test(target)){di.value=cur();return false;}
    const nsel=target===todayISO()?null:target;
    if(nsel===sel){di.value=cur();return true;}
    const nd=dn.day();
    if(dn.dirty()&&nd!==target){
      if(w&&w.min)restoreWin(w);
      if(!confirm(`Your notes for ${dayLabel(nd)==='Today'?'today':dayLabel(nd)} (${nd}) aren't saved. Switch to ${dayLabel(target)==='Today'?'today':dayLabel(target)} anyway?\n\nThe unsaved text is kept as a draft on this device and offered again when you come back to ${nd}.`)){di.value=cur();return false;}
      dn.release();
    }else if(nd!==target)dn.release();
    sel=nsel;head();A.innerHTML=loadingHTML;B.innerHTML='';draw();return true;
  };
  root.addEventListener('click',e=>{const a=e.target.closest('[data-openapp]');if(a)openWin(a.dataset.openapp);if(e.target.closest('[data-act="retry"]')){invalidate('daily');draw();}
    const b=e.target.closest('[data-day]');if(b){const k=b.dataset.day;goDay(k==='today'?todayISO():shiftDay(cur(),k==='prev'?-1:1));}});
  di.addEventListener('change',()=>{if(di.value)goDay(di.value);else di.value=cur();});
  // Attended checkbox: classic DailyMeeting's toggleAttended -> PUT /daily/attended {date,title,attended,manual,is_work}
  // (harness op daily meeting_attended -> DailyViewService.set_attended, audited; creates the meeting's MEETING note on
  // first use, as in classic). The day is re-read first so a read-only / no-record day or a meeting that has gone is
  // never written. Unchecking sets attended=false, so it is reversible like the priorities checkbox.
  root.addEventListener('change',async e=>{const c=e.target.closest('[data-att]');if(!c)return;
    const dd=MT.day,m=MT.list[+c.dataset.att],val=c.checked;c.disabled=true;
    try{
      if(!m||!dd)throw new Error('meeting not found');
      const f=await get('/daily?date='+encodeURIComponent(dd));
      if(!canEditDay(f))throw new Error('meetings on '+dd+' are read-only here');
      const now=(f.meetings||[]).find(x=>x.key===m.key);
      if(!now)throw new Error('“'+m.title+'” is no longer on '+dd);
      await put('/daily/attended',{date:dd,title:now.title,attended:val,manual:!!now.manual,is_work:!!now.is_work});
      toast(val?'Marked attended':'Marked not attended');
    }catch(err){c.checked=!val;toast('Not saved: '+(err.message||err),'err');}
    finally{c.disabled=false;invalidate('daily');draw();}});
  head();draw();const t=setInterval(()=>{invalidate('daily','wx');draw();},300000);
  const un=onBus(['tasks','inbox','counts-changed','refresh'],draw);
  return{destroy:()=>{un();clearInterval(t);dn.destroy();},dirty:dn.dirty,flush:dn.flush,goDay,get day(){return cur();},onReopen:a=>{if(DAY_RE.test(String(a||'')))goDay(a);}};
}

/* Today window: "Your notes for today" — the classic Daily page's notes box (2026-10-31).
   Reads come from GET /daily; saves use the classic endpoint PUT /daily/notes {date, notes} (harness op
   daily notes_set -> DailyViewService.set_notes, audited). Before writing, the day is re-read: if the day's
   record doesn't exist yet (before the 03:10 CT rollover) it is created first through the existing
   POST /daily/refresh (same rollover as the cron job, so yesterday's open "- [ ]" items carry over), and if the
   saved notes changed since they were loaded nothing is written: the saved text is put above the unsaved text
   for review. The box is never re-rendered while it has unsaved edits; drafts survive reloads. */
const DAILY_DRAFT='metis.desktop.dailydraft.';
function dailyNotes(box){
  let day=null,base='',busy=false,dead=false,lastDirty=false,dt=null;
  const norm=s=>nlNorm(s).replace(/\s+$/,'').replace(/^\s*\n/,'');
  box.innerHTML=`<h3 class="sec"><span class="dnttl">Your notes for today</span> <span class="faint dnday"></span><span class="ndirty" hidden>● unsaved</span></h3>
    <div class="dnro faint" hidden></div>
    <div class="dnedit"><div class="nbanner" hidden></div>
    <textarea class="in dnta" rows="7" spellcheck="true" aria-label="Your notes for today (Markdown)" placeholder="Type here. Lines starting with - [ ] carry to tomorrow until checked."></textarea>
    <div class="acts"><button class="btn pri" type="button" data-dn="save" disabled>save notes</button><button class="btn ghost" type="button" data-dn="revert" hidden>discard changes</button><span class="faint dnmsg" role="status"></span></div></div>`;
  const ta=$('.dnta',box),ban=$('.nbanner',box),msg=$('.dnmsg',box),sv=$('[data-dn="save"]',box),rv=$('[data-dn="revert"]',box);
  const dirty=()=>!dead&&day!==null&&!box.hidden&&!$('.dnedit',box).hidden&&norm(ta.value)!==norm(base);
  const keepDraft=()=>{if(day===null)return;try{if(dirty())localStorage.setItem(DAILY_DRAFT+day,JSON.stringify({base,text:ta.value,at:Date.now()}));else localStorage.removeItem(DAILY_DRAFT+day);}catch(e){}};
  const banner=t=>{ban.hidden=!t;ban.textContent=t||'';};
  const changed=()=>{const d=dirty();$('.ndirty',box).hidden=!d;sv.disabled=busy||!d;rv.hidden=!d;
    if(d!==lastDirty){lastDirty=d;const w=box.closest('.win');if(w)w.classList.toggle('dirty',d);}
    clearTimeout(dt);dt=setTimeout(keepDraft,400);};
  const fresh=dd=>get('/daily?date='+encodeURIComponent(dd));
  const title=dd=>{const t=dd===todayISO();$('.dnttl',box).textContent=t?'Your notes for today':'Your notes for '+dayLabel(dd);ta.setAttribute('aria-label',(t?'Your notes for today':'Your notes for '+dd)+' (Markdown)');};
  // Another day without a daily record is never started from here (no /daily/refresh, no PUT): only today's first save may create a record.
  const canEdit=d=>!!d.editable&&(d.exists||d.date===todayISO());
  function load(d){
    if(dead||busy||!d||!d.date)return;
    box.hidden=false;
    if(!canEdit(d)){
      if(dirty())return;
      day=d.date;title(d.date);$('.dnday',box).textContent='· '+d.date;$('.dnedit',box).hidden=true;const ro=$('.dnro',box);ro.hidden=false;
      ro.textContent=!d.editable?'Notes for '+d.date+' are read-only here (pre-cutover day)'+(d.legacy_markdown?' — the saved Daily View is shown below.':'.')
        :d.date<todayISO()?'No daily record was saved for '+d.date+', so there are no notes for that day (viewing a day never creates one).'
        :'The daily record for '+d.date+' hasn’t started yet — notes open on the day.';
      return;}
    $('.dnro',box).hidden=true;$('.dnedit',box).hidden=false;
    const server=String(d.notes||'');
    if(day===d.date){                       // same day: refresh the text only when nothing is unsaved
      if(dirty()){if(norm(server)!==norm(base))banner('These notes were changed elsewhere since you started typing — saving will check and keep both.');return;}
      if(norm(server)!==norm(base)){base=server;ta.value=server;}
      changed();return;}
    if(day!==null&&dirty()){banner('Still editing notes for '+day+' (the day has changed). Save or discard them to move to '+d.date+'.');return;}
    day=d.date;base=server;ta.value=server;banner('');msg.textContent='';title(d.date);
    $('.dnday',box).textContent='· '+d.date+(d.exists?'':' · not started yet');
    let dr=null;try{dr=JSON.parse(localStorage.getItem(DAILY_DRAFT+day)||'null');}catch(e){}
    if(dr&&typeof dr.text==='string'&&norm(dr.text)!==norm(server)){
      ta.value=dr.text;base=typeof dr.base==='string'?dr.base:server;  // keep the draft's base so save detects changes made since
      banner('Restored your unsaved notes from this device'+(norm(base)!==norm(server)?' (the saved notes have changed since — saving will check and keep both)':'')+'.');}
    changed();
  }
  async function save(){
    if(busy||!dirty())return;busy=true;sv.disabled=true;msg.textContent='saving…';
    const dd=day,mine=nlNorm(ta.value);
    try{
      let f=await fresh(dd);
      if(!f.editable)throw new Error('notes for '+dd+' are read-only here');
      if(!f.exists&&dd!==todayISO())throw new Error('there is no daily record for '+dd+' (only today’s record is started from here)');
      if(!f.exists){msg.textContent='starting the day…';await post('/daily/refresh',{date:dd});f=await fresh(dd);}
      if(norm(f.notes||'')!==norm(base)){
        const saved=nlNorm(f.notes||'').trim();
        base=String(f.notes||'');ta.value=(saved?saved+'\n\n':'')+'----- your unsaved text below -----\n'+mine.trim()+'\n';
        banner('Nothing was saved: the notes for '+dd+' changed since you loaded them (e.g. to-dos carried over at the morning rollover, or an edit elsewhere). The saved notes are shown first, your text below the divider — tidy up and save again.');
        msg.textContent='';changed();return;}
      await put('/daily/notes',{date:dd,notes:mine});
      base=mine;banner('');msg.textContent='saved '+fmtClock();try{localStorage.removeItem(DAILY_DRAFT+dd);}catch(e){}
      invalidate('daily');toast('Notes saved');
    }catch(e){msg.textContent='';banner('Not saved: '+e.message+' — your text is still here.');}
    finally{busy=false;changed();}
  }
  ta.addEventListener('input',changed);
  ta.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='s'){e.preventDefault();save();}});
  sv.addEventListener('click',save);
  rv.addEventListener('click',()=>{if(!confirm('Discard your unsaved notes?'))return;ta.value=base;banner('');try{localStorage.removeItem(DAILY_DRAFT+day);}catch(e){}changed();});
  // Day switch (after the window asked about unsaved text): keep this day's draft on the device, then forget the day.
  const release=()=>{if(dead)return;clearTimeout(dt);keepDraft();day=null;base='';ta.value='';banner('');msg.textContent='';box.hidden=true;changed();clearTimeout(dt);};
  return{load,dirty,release,day:()=>day,flush:()=>{clearTimeout(dt);keepDraft();},destroy:()=>{clearTimeout(dt);if(!dead){dead=true;try{if(day!==null)localStorage.removeItem(DAILY_DRAFT+day);}catch(e){}}}};
}

/* ================= inbox (triage proposals + captures; same endpoints as classic Review/Inbox) ================= */
function buildInbox(body){
  const root=h(`<div class="scroll pad">${loadingHTML}</div>`);body.appendChild(root);
  let P=[],I=[];
  const draw=async()=>{
    try{
      const [pr,ib,eng]=await Promise.all([get('/proposals'),get('/inbox'),get('/engines').catch(()=>({engines:[]}))]);
      const engOpts=(eng.engines||[]).map(e=>`<option value="${esc(e.id)}">${esc(e.name)}</option>`).join('');
      P=pr.proposals||[];I=(ib.items||[]).filter(i=>!P.some(p=>p.inbox_item_id===i.id));
      const n=P.length+I.length;
      root.innerHTML=`<h3 class="sec">awaiting review · <span class="cnt">${n}</span></h3>`+
       (!n?`<div class="empty">inbox zero ✨</div>`:'')+
       P.map(p=>{const pp=p.proposed||{};const act=String(p.action||'').toUpperCase();return `<div class="card" data-pid="${esc(p.id)}">
         <div class="src">${esc(p.capture_type||'capture')} · ${esc(fmtWhen(p.captured_at))} · proposal: <b>${esc(act.toLowerCase())}</b>${p.confidence!=null?' · '+Math.round(p.confidence*100)+'% conf':''}</div>
         ${pp.title?`<div><b>${esc(pp.title)}</b></div>`:''}<div class="muted clip3">${esc(trunc(p.captured_text,300))}</div>
         ${p.rationale?`<div class="faint" style="font-size:11.5px;margin-top:4px"><i>${esc(trunc(p.rationale,200))}</i></div>`:''}
         <div style="margin-top:6px;display:flex;gap:5px;flex-wrap:wrap">${(pp.tags||[]).map(t=>`<span class="chip tag" data-tag="${esc(t)}">${esc(t)}</span>`).join('')}${pp.due_date?`<span class="chip">due ${esc(pp.due_date)}</span>`:''}</div>
         <div class="fileas"><label>file as <select class="into" data-f="action">${['TASK','NOTE','REFERENCE','DISCARD'].map(a=>`<option value="${a}"${a===act?' selected':''}>${a.toLowerCase()}</option>`).join('')}</select></label>
           <input class="in ptitle" data-f="title" value="${esc(pp.title||'')}" placeholder="title" aria-label="Title"${act==='DISCARD'?' hidden':''}>
           <select class="in pengine" data-f="engine" aria-label="Engine"${act==='DISCARD'?' hidden':''}><option value="">engine</option>${engOpts}</select>
           <input class="in ptake" data-f="takeaway" placeholder="takeaway (your words)" aria-label="Takeaway"${act==='NOTE'||act==='REFERENCE'?'':' hidden'}></div>
         <div class="acts"><button class="btn pri" data-act="approve">${act==='DISCARD'?'🗑 discard (junk)':'✓ approve as '+esc(act.toLowerCase())}</button><button class="btn ghost" data-act="reject">✕ reject</button><button class="btn ghost del" data-act="discard" title="Junk: discard the capture (marked processed, never erased)">🗑 discard</button></div></div>`;}).join('')+
       I.map(i=>`<div class="card" data-iid="${esc(i.id)}"><div class="src">capture · ${esc(fmtWhen(i.captured_at))}${i.attachment?' · 📎 attachment':''}</div><div class="clip3">${esc(trunc(i.captured_text,300))}</div>
         <div class="acts"><button class="btn pri" data-act="convert">→ make task</button><button class="btn ghost" data-act="process">mark reviewed</button></div></div>`).join('');
    }catch(e){root.innerHTML=errHTML(e,true);}
  };
  root.addEventListener('change',e=>{const s=e.target.closest('[data-f="action"]');if(!s)return;const card=s.closest('.card');const v=s.value;
    $('.ptitle',card).hidden=v==='DISCARD';
    const engEl=$('.pengine',card);if(engEl)engEl.hidden=v==='DISCARD';
    const takeEl=$('.ptake',card);if(takeEl)takeEl.hidden=!(v==='NOTE'||v==='REFERENCE');
    const ap=$('[data-act="approve"]',card);ap.dataset.armed='';ap.classList.remove('arm');ap.textContent=v==='DISCARD'?'🗑 discard (junk)':'✓ approve as '+v.toLowerCase();});
  root.addEventListener('click',async e=>{
    const b=e.target.closest('[data-act]');if(!b)return;const a=b.dataset.act;
    if(a==='retry'){draw();return;}
    const card=b.closest('.card');if(!card)return;
    if(!armed(b))return;
    card.querySelectorAll('button').forEach(x=>x.disabled=true);
    try{
      if(card.dataset.pid){const id=card.dataset.pid;
        const p=P.find(x=>x.id===id)||{},pp=p.proposed||{};
        if(a==='approve'){ // send only what changed, like classic Review
          const body={},act=$('[data-f="action"]',card).value,title=$('.ptitle',card).value;
          if(act!==p.action)body.action=act;if(act!=='DISCARD'&&title!==(pp.title||''))body.title=title;
          const chosen=$('[data-f="engine"]',card);if(act!=='DISCARD'&&chosen&&chosen.value)body.area_id=chosen.value;
          const take=$('.ptake',card);if((act==='NOTE'||act==='REFERENCE')&&take&&take.value.trim())body.takeaway=take.value.trim();
          await post('/proposals/'+id+'/approve',body);b.dataset.done=act;}
        else if(a==='discard')await post('/proposals/'+id+'/approve',{action:'DISCARD'});
        else if(a==='reject')await post('/proposals/'+id+'/reject',{});
      }else{const id=card.dataset.iid;
        if(a==='convert')await post('/inbox/'+id+'/convert',{});else if(a==='process')await post('/inbox/'+id+'/process',{});
      }
      const filed=a==='approve'&&b.dataset.done!=='DISCARD';
      card.classList.add(filed||a==='convert'?'out-r':'out-l');
      toast(a==='approve'?(filed?'✓ filed as '+b.dataset.done.toLowerCase():'🗑 discarded'):{reject:'rejected — the capture stays in the inbox',discard:'🗑 discarded (marked processed)',convert:'✓ task created',process:'marked reviewed'}[a]);
      invalidate('counts','tasks:');setTimeout(()=>{emit('inbox');emit('tasks');loadCounts().catch(()=>{});},450);
    }catch(err){toast(err.message,'err');card.querySelectorAll('button').forEach(x=>x.disabled=false);}
  });
  draw();const un=onBus(['inbox','refresh'],draw);return{destroy:un};
}

/* ================= tasks ================= */
function buildTasks(body){
  const root=h(`<div class="scroll pad"><div class="filters"></div><input class="tq" placeholder="search tasks…" aria-label="Search tasks"><div class="rows">${loadingHTML}</div><p class="faint" style="font-size:11px;margin-top:12px">tick to complete · untick to reopen · click a title to open · ✎ to edit</p></div>`);
  body.appendChild(root);wireTasks(root);
  let filt='open',q='',qt=0;const fl=$('.filters',root),rows=$('.rows',root),qi=$('.tq',root);
  const drawF=n=>{fl.innerHTML=TASK_VIEWS.map(f=>`<button class="btn${f===filt?' on':''}" data-f="${f}">${f}${f===filt&&n!=null?` <span class="faint">${n}</span>`:''}</button>`).join('');};
  const draw=async()=>{
    drawF();
    try{
      const base=filt==='done'?'status=done':'view='+filt;
      const list=track(await loadTasks(base+(q?'&q='+encodeURIComponent(q):'')));
      drawF(list.length);
      rows.innerHTML=list.slice(0,300).map(t=>taskRow(t,{tags:true,edit:true})).join('')||'<div class="empty">nothing here</div>';
    }catch(e){rows.innerHTML=errHTML(e);}
  };
  fl.addEventListener('click',e=>{const f=e.target.closest('[data-f]');if(f){filt=f.dataset.f;draw();}});
  qi.oninput=()=>{clearTimeout(qt);qt=setTimeout(()=>{q=qi.value.trim();draw();},250);};
  draw();const un=onBus(['tasks','refresh'],draw);return{destroy:un};
}

/* ================= item viewer (note / person / task / project / tag / …) ================= */
function linkList(list){return `<div class="links">${list.map(n=>`<button ${n.type==='tag'?`data-tag="${esc(n.label.replace(/^#/,''))}"`:`data-open="${esc(n.id)}"`}><span class="tdot" style="background:${TYPE_COLOR[n.type]||'#888'}"></span>${esc(trunc(n.label,70))}<small>${esc(n.type)}${n.via&&n.type!=='tag'?' · '+esc(n.via):''}</small></button>`).join('')}</div>`;}
const tagChips=tags=>(tags||[]).map(t=>`<span class="chip tag" data-tag="${esc(t)}">${esc(t)}</span>`).join('');
const badge=(type)=>`<span class="typebadge" style="background:${TYPE_COLOR[type]||'#888'}">${esc(type)}</span>`;
async function linkedSection(id){
  try{const g=await cached('graph:'+id,60000,()=>get('/desktop/graph?id='+encodeURIComponent(id)+'&limit=40'));
    const nb=g.neighbours.map(n=>({...rememberServer(n),via:n.via})).filter(n=>n.type!=='tag');
    return nb.length?`<h3 class="sec">linked · ${g.total}</h3>${linkList(nb)}`:'';}
  catch(e){return `<div class="faint">links unavailable: ${esc(e.message)}</div>`;}
}
async function itemDoc(id){
  const inf=nodeInfo(id);if(!inf)throw new Error('unknown item');
  const [pre,uuid]=id.split(/:(.*)/);const type=inf.type;
  const mapBtn=`<button class="btn" data-map="${esc(id)}">◎ show in mind map</button>`;
  if(type==='tag'){
    const g=await get('/desktop/graph?id='+encodeURIComponent(id)+'&limit=60');
    const nb=g.neighbours.map(n=>({...rememberServer(n),via:null}));
    return{title:'#'+inf.tag,html:`<div class="doc"><div class="meta">${badge('tag')}<span class="faint">${g.total} items · ${Object.entries(g.by_type||{}).map(([k,v])=>v+' '+(TYPE_PLURAL[SERVER_TYPE[k]]||k)).join(', ')}</span></div><h1>#${esc(inf.tag)}</h1>
      <div class="meta">${mapBtn}</div><h3 class="sec">tagged items${g.truncated?' · newest '+nb.length:''}</h3>${linkList(nb)}</div>`};
  }
  if(type==='note'){
    const n=(await get('/note/'+uuid)).note;remember(id,'note',n.title);
    let src=n.content_markdown||'';const cut=src.length>80000;if(cut)src=src.slice(0,80000);
    if(!/^#\s/.test(src))src='# '+n.title+'\n'+src;
    return{title:n.title,html:`<div class="doc"><div class="meta">${badge('note')}<span class="faint">${esc(n.document_type||'')} · ${esc(shortId(id))}</span></div>${md(src)}${cut?'<p class="faint">… preview truncated — ✎ edit note shows the full text</p>':''}
      <div class="meta" style="margin-top:12px">${tagChips(n.tags)}</div><div class="meta"><button class="btn" data-editnote="${esc(uuid)}">✎ edit note${draftGet(uuid)?' <span class="faint">(unsaved draft)</span>':''}</button>${mapBtn}</div>${await linkedSection(id)}</div>`};
  }
  if(type==='person'){
    const p=(await get('/person/'+uuid)).person;remember(id,'person',p.display_name);
    const tl=l=>l.length?`<div class="rows">${track(l).map(t=>taskRow(t)).join('')}</div>`:'<div class="faint">none</div>';
    return{title:p.display_name,html:`<div class="doc"><div class="meta">${badge('person')}<span class="faint">${esc([p.relationship_kind,p.job_title,p.organization].filter(Boolean).join(' · '))}</span></div><h1>${esc(p.display_name)}</h1>
      ${p.notes?md(p.notes):''}<div class="meta">${mapBtn}</div>
      <h3 class="sec">open tasks</h3>${tl(p.tasks||[])}<h3 class="sec">waiting on them</h3>${tl(p.waiting_for_tasks||[])}
      ${(p.projects||[]).length?`<h3 class="sec">projects</h3>${linkList(p.projects.map(x=>({...remember('proj:'+x.id,'project',x.title)})))}`:''}${await linkedSection(id)}</div>`};
  }
  const e=(await cached('ent:'+uuid,15000,()=>get('/desktop/entity/'+uuid))).entity;
  remember(id,SERVER_TYPE[e.type],e.label);
  let bodyHTML='';
  if(e.type==='TASK'){
    const done=isDone(e.status);TASKS_BY_ID.set(uuid,{id:uuid,title:e.label,status:e.status,recurrence_rule:e.recurrence_rule});
    bodyHTML=`<div class="meta"><span class="st ${stCls(e.status)}">${esc(String(e.status).toLowerCase())}</span>${e.due_at?`<span class="due">due ${esc(fmtDue(e.due_at))}</span>`:''}${e.recurrence_rule?'<span class="faint">↻ recurring</span>':''}${e.waiting_for?`<span class="faint">waiting for ${esc(e.waiting_for)}</span>`:''}</div>
      <h1>${esc(e.label)}</h1>${e.description?md(e.description):''}
      <div class="meta">${e.project_id?`<button class="btn" data-open="proj:${esc(e.project_id)}">project: ${esc(e.project||'')}</button>`:''}${e.area?`<span class="chip">${esc(e.area)}</span>`:''}${e.completed_at?`<span class="faint">completed ${esc(fmtWhen(e.completed_at))}</span>`:''}</div>
      <div class="meta">${!done?`<button class="btn pri" data-done="${esc(uuid)}">✓ mark done</button><button class="btn" data-edit="${esc(uuid)}">✎ edit</button>`:e.status==='DONE'&&!e.recurrence_rule?`<button class="btn" data-reopen="${esc(uuid)}">reopen</button>`:''}</div>`;
    if(e.project_id)remember('proj:'+e.project_id,'project',e.project);
  }else if(e.type==='PROJECT'){
    bodyHTML=`<div class="meta"><span class="chip">${esc(String(e.status||'').toLowerCase())}</span><span class="faint">${e.open_tasks} open tasks${e.target_date?' · target '+esc(e.target_date):''}</span></div><h1>${esc(e.label)}</h1>
      ${e.summary?md(e.summary):''}${e.description?md(e.description):''}${e.desired_outcome?'<h3 class="sec">desired outcome</h3>'+md(e.desired_outcome):''}${e.success_criteria?'<h3 class="sec">success criteria</h3>'+md(String(e.success_criteria)):''}`;
  }else if(e.type==='MEMORY'){
    bodyHTML=`<div class="meta">${e.occurred_on?`<span class="faint">${esc(e.occurred_on)}</span>`:''}${e.starred?'<span>★</span>':''}</div><h1>${esc(e.label)}</h1>${e.description?md(e.description):''}`;
    if(e.source_entity_id)bodyHTML+=`<div class="meta"><span class="faint">source</span> <span class="lnk" data-find="${esc(e.source_entity_id)}">${esc(e.source_entity_id.slice(0,8))}</span></div>`;
  }else if(e.type==='KNOWLEDGE_ITEM'){
    if(e.source_entity_id)remember('note:'+e.source_entity_id,'note',e.source_title);
    bodyHTML=`<div class="meta"><span class="chip">${esc(e.item_type||'fact')}</span>${e.occurred_on?`<span class="faint">${esc(e.occurred_on)}</span>`:''}</div><p style="font-size:15px">${esc(e.statement)}</p>${e.detail?md(String(e.detail)):''}
      ${e.source_entity_id&&e.source_title?`<div class="meta"><span class="faint">from</span> <button class="btn" data-open="note:${esc(e.source_entity_id)}">${esc(trunc(e.source_title,60))}</button></div>`:''}`;
  }else if(e.type==='CONCEPT'){
    bodyHTML=`<div class="meta"><span class="chip">${esc(e.concept_kind||'concept')}</span><span class="faint">mentioned in ${e.mentions} items</span></div><h1>${esc(e.label)}</h1>`;
  }else{
    bodyHTML=`<h1>${esc(e.label)}</h1>${e.description?md(e.description):''}`;
  }
  return{title:e.label,html:`<div class="doc"><div class="meta">${badge(SERVER_TYPE[e.type])}<span class="faint">${esc(shortId(id))} · updated ${esc(fmtWhen(e.updated_at))}</span></div>${bodyHTML}
    <div class="meta" style="margin-top:12px">${tagChips(e.tags)}</div><div class="meta">${mapBtn}</div>${await linkedSection(id)}</div>`};
}
function wireItem(root){
  wireTasks(root);
  root.addEventListener('click',e=>{
    const d=e.target.closest('[data-done]');if(d){d.disabled=true;setTaskDone(d.dataset.done,true);return;}
    const r=e.target.closest('[data-reopen]');if(r){r.disabled=true;setTaskDone(r.dataset.reopen,false);}
  });
}
function buildItem(body,w,id){
  const root=h(`<div class="scroll pad">${loadingHTML}</div>`);body.appendChild(root);
  let editing=false,cur=null,ned=null;
  const draw=async()=>{if(editing)return;cur=(async()=>{try{const d=await itemDoc(id);if(editing)return;root.innerHTML=d.html;if(d.title)setWinTitle(w,trunc(d.title,80));}catch(e){root.innerHTML=errHTML(e,true);}})();return cur;};
  const edit=async()=>{if(editing)return;
    if(id.startsWith('note:')){editing=true;ned={};root.classList.add('editing');
      try{await noteEditor(root,id.slice(5),{onDone:()=>{editing=false;ned=null;root.classList.remove('editing');draw();},onDirty:d=>w.el.classList.toggle('dirty',d)},ned);}
      catch(e){editing=false;ned=null;root.classList.remove('editing');root.innerHTML=errHTML(e,true);}
      return;}
    if(!id.startsWith('task:'))return;editing=true;
    try{await taskEditor(root,id.slice(5),()=>{editing=false;draw();});}catch(e){editing=false;root.innerHTML=errHTML(e,true);}};
  wireTasks(root);
  root.addEventListener('click',e=>{
    if(e.target.closest('[data-act="retry"]')){editing=false;draw();return;}
    const ed=e.target.closest('[data-edit]');if(ed&&!ed.closest('.tedit')){e.stopPropagation();edit();return;}
    if(e.target.closest('[data-editnote]')){e.stopPropagation();edit();return;}
    const d=e.target.closest('[data-done]');if(d){d.disabled=true;setTaskDone(d.dataset.done,true);return;}
    const r=e.target.closest('[data-reopen]');if(r){r.disabled=true;setTaskDone(r.dataset.reopen,false);}
  },true);
  draw();const un=onBus(['tasks'],()=>{if(id.startsWith('task:')||id.startsWith('p:')||id.startsWith('proj:')){invalidate('ent:');draw();}});
  const un2=onBus(['notes-changed'],ev=>{if(id==='note:'+(ev.detail&&ev.detail.id))draw();});
  return{destroy:()=>{un();un2();if(ned&&ned.destroy)ned.destroy();},edit,dirty:()=>!!(ned&&ned.dirty&&ned.dirty()),flush:()=>ned&&ned.flush&&ned.flush()};
}

/* ================= notes ================= */
function buildNotes(body,w){
  const root=h(`<div class="notes"><div class="list"><input placeholder="filter · Enter = full-text search" aria-label="Filter notes"><div class="lis">${loadingHTML}</div></div><div class="scroll pad view"><div class="empty">select a note</div></div></div>`);body.appendChild(root);
  wireItem(root);
  const lis=$('.lis',root),view=$('.view',root),f=$('input',root);let cur=null,all=[],found=null,ned=null;
  const leaveEditor=()=>{if(ned&&ned.dirty&&ned.dirty()&&!confirm('This note has unsaved edits. Discard them?'))return false;if(ned&&ned.destroy)ned.destroy();ned=null;view.classList.remove('editing');w.el.classList.remove('dirty');return true;};
  const editCur=async()=>{if(!cur||ned)return;const id=cur;ned={};view.classList.add('editing');
    try{await noteEditor(view,id,{onDone:()=>{ned=null;view.classList.remove('editing');w.el.classList.remove('dirty');if(cur===id)show(id,true);},onDirty:d=>w.el.classList.toggle('dirty',d)},ned);}
    catch(e){ned=null;view.classList.remove('editing');view.innerHTML=errHTML(e);}};
  const drawList=()=>{
    const q=f.value.toLowerCase().trim();
    const list=found||all.filter(n=>!q||(n.title+' '+(n.tags||[]).join(' ')+' '+(n.document_type||'')).toLowerCase().includes(q));
    lis.innerHTML=(found?`<div class="faint" style="padding:6px 8px">${found.length} search results · <span class="lnk" data-clear="1">clear</span></div>`:'')+
      list.slice(0,300).map(n=>`<div class="li${n.id===cur?' on':''}" data-sel="${esc(n.id)}" tabindex="0"><span class="tdot" style="background:${TYPE_COLOR.note}"></span> ${esc(n.title)}<small>${esc(n.document_type||'')} ${esc(fmtShortDate(new Date(n.updated_at||Date.now())))} ${(n.tags||[]).slice(0,3).map(t=>'#'+esc(t)).join(' ')}</small></div>`).join('')||'<div class="empty">no notes match</div>';
  };
  const show=async(id,force)=>{if(!force&&id===cur&&ned)return;if(!leaveEditor())return;cur=id;drawList();view.innerHTML=loadingHTML;
    try{const d=await itemDoc('note:'+id);if(cur!==id)return;view.innerHTML=d.html+`<div class="meta" style="margin-top:12px"><button class="btn" data-open="note:${esc(id)}">↗ open in own window</button></div>`;}catch(e){view.innerHTML=errHTML(e);}};
  lis.addEventListener('click',e=>{if(e.target.closest('[data-clear]')){found=null;f.value='';drawList();return;}const s=e.target.closest('[data-sel]');if(s)show(s.dataset.sel);});
  view.addEventListener('click',e=>{if(e.target.closest('[data-editnote]')){e.stopPropagation();editCur();}},true);
  lis.addEventListener('dblclick',e=>{const s=e.target.closest('[data-sel]');if(s)openWin('item','note:'+s.dataset.sel);});
  lis.addEventListener('keydown',e=>{const s=e.target.closest('[data-sel]');if(s&&e.key==='Enter')show(s.dataset.sel);});
  f.oninput=()=>{found=null;drawList();};
  f.addEventListener('keydown',async e=>{if(e.key!=='Enter'||!f.value.trim())return;
    try{const r=await post('/search',{query:f.value.trim(),mode:'hybrid',limit:30}).catch(()=>post('/search',{query:f.value.trim(),mode:'lexical',limit:30}));
      found=(r.results||[]).map(x=>({id:x.document_id,title:x.title,document_type:x.match_type,tags:[]}));found.forEach(n=>remember('note:'+n.id,'note',n.title));drawList();}catch(err){toast(err.message,'err');}});
  const loadList=async()=>{try{all=(await cached('notes',60000,()=>get('/notes'))).notes||[];all.forEach(n=>remember('note:'+n.id,'note',n.title));drawList();}catch(e){lis.innerHTML=errHTML(e);}};
  loadList();const un=onBus(['notes-changed'],ev=>{invalidate('notes');loadList();const id=ev.detail&&ev.detail.id;if(id&&id===cur&&!ned)show(id,true);});
  return{destroy:()=>{un();if(ned&&ned.destroy)ned.destroy();},dirty:()=>!!(ned&&ned.dirty&&ned.dirty()),flush:()=>ned&&ned.flush&&ned.flush()};
}

/* ================= grooming (port of the classic Review › Grooming cards) ================= */
const GKINDS=['TAG_MERGE','TAG_TYPO','TITLE','ENTITY_ALIAS','PROJECT_REF'];
const TAG_KINDS=['TAG_MERGE','TAG_TYPO','TITLE'];
function groomCard(s){
  const p=s.payload||{},members=p.members||[],uses=p.uses||{};
  let action='',detail='';
  if(TAG_KINDS.includes(s.kind)){
    const into=p.canonical||members[0];const choices=s.kind==='TITLE'?members.slice(1):members;
    detail=`<div class="chips">${members.map(m=>`<span class="chip tag">${esc(m)}${uses[m]!=null?' · '+uses[m]:''}</span>`).join('')}</div>`;
    action=choices.length>1?`<select class="into" aria-label="merge into">${choices.map(c=>`<option${c===into?' selected':''}>${esc(c)}</option>`).join('')}</select><button class="btn pri" data-act="merge">merge</button>`
      :`<button class="btn pri" data-act="merge" data-into="${esc(into)}">merge into ${esc(into)}</button>`;
  }else if(s.kind==='ENTITY_ALIAS'){
    detail=`<div class="muted" style="font-size:12px">${esc(p.method||'')}${p.confidence!=null?' · '+Math.round(p.confidence*100)+'% conf':''}</div>`;
    action=`<button class="btn pri" data-act="merge">merge into ${esc(p.canonical_name||'canonical')}</button>`;
  }else if(s.kind==='PROJECT_REF'){
    action=`<button class="btn pri" data-act="merge">link to ${esc(p.project_title||'project')}</button>`;
  }
  return `<div class="card" data-gid="${esc(s.id)}"><span class="conf">${esc(s.kind.toLowerCase().replace('_',' '))}</span>
    <div><b>${esc(s.title)}</b></div>${detail}${p.reason?`<div class="muted" style="font-size:11.5px;margin-top:5px"><i>${esc(p.reason)}</i></div>`:''}
    <div class="acts">${action}<button class="btn" data-act="keep">keep both</button><button class="btn ghost" data-act="dismiss">dismiss</button></div></div>`;
}
function buildGrooming(body){
  const root=h(`<div class="scroll pad gs"><div class="filters"></div><div class="glist">${loadingHTML}</div><div class="gmore"></div></div>`);body.appendChild(root);
  let kind='',offset=0,counts={};const fl=$('.filters',root),gl=$('.glist',root),gm=$('.gmore',root);const LIM=25;
  const drawF=()=>{const tot=Object.values(counts).reduce((a,b)=>a+b,0);
    fl.innerHTML=`<button class="btn${!kind?' on':''}" data-k="">all <span class="faint">${tot}</span></button>`+GKINDS.filter(k=>counts[k]).map(k=>`<button class="btn${k===kind?' on':''}" data-k="${k}">${k.toLowerCase().replace('_',' ')} <span class="faint">${counts[k]}</span></button>`).join('');};
  const load=async(more)=>{
    if(!more){offset=0;gl.innerHTML=loadingHTML;}
    try{
      const g=await get(`/grooming?limit=${LIM}&offset=${offset}${kind?'&kind='+kind:''}`);
      counts=g.counts||{};drawF();
      const html=(g.suggestions||[]).map(groomCard).join('');
      if(more)gl.insertAdjacentHTML('beforeend',html);else gl.innerHTML=html||'<div class="empty">all caught up ✓</div>';
      offset+=(g.suggestions||[]).length;
      const total=kind?counts[kind]||0:Object.values(counts).reduce((a,b)=>a+b,0);
      gm.innerHTML=offset<total?`<button class="btn" data-act="more">load more (${total-offset} left)</button>`:'';
    }catch(e){gl.innerHTML=errHTML(e,true);}
  };
  fl.addEventListener('click',e=>{const b=e.target.closest('[data-k]');if(b){kind=b.dataset.k;load(false);}});
  root.addEventListener('click',async e=>{
    const b=e.target.closest('[data-act]');if(!b)return;const a=b.dataset.act;
    if(a==='more'){load(true);return;}if(a==='retry'){load(false);return;}
    const card=b.closest('.card');if(!card)return;
    if(a==='merge'&&!armed(b,'confirm merge?'))return;
    const body={decision:a};
    if(a==='merge'){const sel=$('select.into',card);const into=sel?sel.value:b.dataset.into;if(into)body.into=into;}
    card.querySelectorAll('button,select').forEach(x=>x.disabled=true);
    try{
      const r=await post('/grooming/'+card.dataset.gid+'/decide',body);
      card.querySelector('.acts').insertAdjacentHTML('beforeend',`<span class="res ${a==='dismiss'?'faint':'acc'}">${esc(a==='merge'?'✓ done':a==='keep'?'kept both':'dismissed')}${r&&r.retagged!=null?' · '+r.retagged+' retagged':''}</span>`);
      setTimeout(()=>card.classList.add(a==='merge'?'out-r':'out-l'),400);
      setTimeout(()=>{card.remove();offset=Math.max(0,offset-1);const k=Object.keys(counts).find(k=>card.querySelector('.conf').textContent===k.toLowerCase().replace('_',' '));if(k&&counts[k])counts[k]--;drawF();if(!gl.querySelector('.card'))load(false);},900);
      if(a==='merge'){invalidate('tags','graph:');NB.clear();}
      invalidate('counts');loadCounts().catch(()=>{});
    }catch(err){toast(err.message,'err');card.querySelectorAll('button,select').forEach(x=>x.disabled=false);}
  });
  load(false);const un=onBus(['refresh'],()=>load(false));return{destroy:un};
}

/* ================= jobs (real status only: cron run records, agent jobs, LLM calls, nudges, alerts) ================= */
function buildJobs(body){
  const root=h(`<div class="scroll pad jobs2">${loadingHTML}</div>`);body.appendChild(root);
  const draw=async()=>{
    const j=JOBS&&!JOBS.error?JOBS:await refreshJobs();
    if(j.error){root.innerHTML=errHTML(new Error(j.error),true);return;}
    const al=await get('/health/alerts').catch(()=>({alerts:[]}));
    const c=j.cron||{};let html=`<div class="faint" style="font-size:11.5px">updated ${esc(fmtWhen(j.generated_at))} · refreshes every 2 min · <span class="lnk" data-act="retry">refresh now</span></div>`;
    if(c.available){
      const sc=j.schedule||{},SC=new Map((sc.jobs||[]).map(s=>[s.name,s]));
      const js=c.jobs.slice();(sc.jobs||[]).forEach(s=>{if(!js.some(x=>x.name===s.name))js.push({name:s.name,runs:0,runs_24h:0,failed_24h:0,recent:[]});});
      js.sort((a,b)=>String(b.last_start||'').localeCompare(String(a.last_start||''))||a.name.localeCompare(b.name));
      const schedTxt=x=>{const s=SC.get(x.name);if(!sc.available)return['—','schedule not available: '+(sc.reason||'crontab not mounted')];if(!s)return['<span class="faint">not in this server’s crontab</span>',''];return[esc(s.entries.map(e=>e.describe).join(' + ')),s.entries.map(e=>e.expr).join(' | ')+' ('+(sc.timezone||'')+')'];};
      html+=`<h3 class="sec">scheduled jobs · ${js.length}</h3><table><thead><tr><th>job</th><th>state</th><th>last run</th><th>24h</th><th>schedule (CT)</th><th>next run</th></tr></thead><tbody>${js.map(x=>{
        const s=SC.get(x.name),[sd,st2]=schedTxt(x);
        const st=x.runs===0?['idle','no run records']:x.last_rc!==0?['bad','failed rc='+x.last_rc]:x.stale?['warn','late']:['','ok'];
        const iv=x.typical_interval_s?(x.typical_interval_s>=3600?Math.round(x.typical_interval_s/3600)+'h':Math.round(x.typical_interval_s/60)+'m'):'—';
        return `<tr title="${esc((x.recent||[]).map(r=>r.start+' rc='+r.rc).join('\n'))}"><td class="jname">${esc(x.name)}</td><td><span class="jst"><span class="dot ${st[0]}"></span>${st[1]}</span></td><td class="muted">${esc(x.last_start?fmtWhen(x.last_start)+' ('+ago(x.last_start)+')':'—')}</td><td class="muted">${x.runs_24h}${x.failed_24h?` <span class="err">· ${x.failed_24h} failed</span>`:''}</td><td class="muted" title="${esc(st2+(x.typical_interval_s?' · observed every '+iv:''))}">${sd}</td><td class="muted">${s&&s.next_run?esc(fmtWhen(s.next_run))+' <span class="faint">(in '+esc(untilTxt(s.next_run))+')</span>':'—'}</td></tr>`;}).join('')}</tbody></table>
        <p class="faint" style="font-size:11px">status from the cron run records (start time + exit code only; job output is not shown) · schedule read from the server crontab (read-only)</p>`;
    }else html+=`<h3 class="sec">scheduled jobs</h3><div class="faint">not available yet: ${esc(c.reason||'cron run records are not mounted')}</div>`;
    const aj=j.agent_jobs||[];
    html+=`<h3 class="sec">agent jobs</h3>${aj.length?`<table><tbody>${aj.map(a=>`<tr><td class="jname">${esc(a.kind||'job')}</td><td>${esc(String(a.status||'').toLowerCase())}${a.attempts>1?' <span class="faint">×'+a.attempts+'</span>':''}</td><td class="muted">${esc(fmtWhen(a.finished_at||a.started_at||a.created_at))}</td><td class="muted" title="${esc(a.error||a.task||'')}">${a.error?'<span class="err">'+esc(trunc(a.error,50))+'</span>':esc(trunc(a.result_title||a.task||'',60))}</td></tr>`).join('')}</tbody></table>`:'<div class="faint">none recorded</div>'}`;
    const llm=j.llm||[];
    html+=`<h3 class="sec">model calls (7 days)</h3>${llm.length?`<table><thead><tr><th>purpose</th><th>24h</th><th>7d</th><th>failed</th><th>last</th></tr></thead><tbody>${llm.map(l=>`<tr><td class="jname">${esc(l.purpose)}</td><td>${l.n_24h}</td><td>${l.n_7d}</td><td>${l.failed_7d?`<span class="err">${l.failed_7d}</span>`:0}</td><td class="muted">${esc(ago(l.last_at))}</td></tr>`).join('')}</tbody></table>`:'<div class="faint">none</div>'}`;
    const nd=j.nudges||[];
    if(nd.length)html+=`<h3 class="sec">nudges (7 days)</h3><table><tbody>${nd.map(n=>`<tr><td class="jname">${esc(n.feature)}</td><td>${n.n_7d??n.n??''}</td><td class="muted">${esc(ago(n.last_at))}</td></tr>`).join('')}</tbody></table>`;
    const gr=j.grooming_runs||[];
    if(gr.length)html+=`<h3 class="sec">grooming runs</h3><table><tbody>${gr.map(g=>`<tr><td class="muted">${esc(fmtWhen(g.started_at))}</td><td>${g.suggestions??0} suggestions</td><td class="muted">${g.pending??0} pending</td></tr>`).join('')}</tbody></table>`;
    const A=al.alerts||[];
    html+=`<h3 class="sec">system alerts</h3>${A.length?`<div class="rows">${A.slice(0,10).map(a=>`<div class="row"><span class="tt">${a.urgent?'<span class="err">●</span> ':''}${esc(trunc(a.title,90))}</span><span class="st ${a.status==='RESOLVED'?'done':'blocked'}">${esc(String(a.status||'').toLowerCase())}</span><span class="due">${esc(fmtWhen(a.created_at))}</span></div>`).join('')}</div>`:'<div class="faint">no alerts</div>'}`;
    root.innerHTML=html;
  };
  root.addEventListener('click',async e=>{if(e.target.closest('[data-act="retry"]')){root.innerHTML=loadingHTML;await refreshJobs();}});
  draw();const f=()=>draw();bus.addEventListener('jobs',f);
  return{destroy:()=>bus.removeEventListener('jobs',f)};
}

/* ================= boot ================= */
function checkMobile(){
  const m=innerWidth<800;const was=isMobile();
  document.body.classList.toggle('mobile',m);
  if(!m)WM.wins.forEach(w=>{clampWin(w);applyGeom(w);});
  else if(!was&&WM.active)focusWin(WM.active,false);
}
window.addEventListener('resize',checkMobile);
(async()=>{
  try{localStorage.setItem('metis.view.last','desktop');}catch(e){}
  try{await get('/today');}catch(e){if(authLost){location.replace('/login?next=/desktop');return;}}
  checkMobile();drawWall();tickClock();updateJobInd();
  await loadTags().catch(()=>{});
  loadLayout();renderTaskbar();
  loadCounts().catch(()=>{});refreshJobs();
})();
window.__metis={WM,openWin,focusWin,closeWin,minimizeWin,restoreWin,toggleMax,resetLayout,LS,setTheme,setRetro,NODES,NB,get theme(){return theme;},get retro(){return retroOn;},get jobs(){return JOBS;}};
