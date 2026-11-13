/* ================= Activity (workouts, steps, sleep, weight, Samsung Health upload) ================= */
const actMi=m=>m==null?'':(m/1609.344).toFixed(m<16093?2:1)+' mi';
const actLb=kg=>kg==null?'':(kg*2.20462).toFixed(1)+' lb';
const actDur=s=>{if(!s)return'';if(s<120)return s+' s';const m=Math.round(s/60);return m>=60?Math.floor(m/60)+' h'+(m%60?' '+m%60+' min':''):m+' min';};
const actSleep=m=>m==null?'—':Math.floor(m/60)+'h '+String(m%60).padStart(2,'0')+'m';
const actAmt=a=>[a.sets&&a.reps?a.sets+' × '+a.reps:(a.reps?a.reps+' reps':null),a.duration_s?actDur(a.duration_s):null,a.distance_m?actMi(a.distance_m):null,a.avg_hr?a.avg_hr+' bpm':null].filter(Boolean).join(' · ');
const actDay=d=>new Date(d+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric'});
function actSteps(pts,goal){
  const max=Math.max(goal*1.15,...pts.map(p=>p.steps||0)),W=600,H=120,bw=W/Math.max(pts.length,1),y=v=>H-(v/max)*(H-10);
  return `<svg viewBox="0 0 ${W} ${H+14}" role="img" aria-label="Steps, last 30 days">${pts.map((p,i)=>{const v=p.steps||0;
    return `<rect x="${i*bw+2}" y="${y(v)}" width="${bw-4}" height="${H-y(v)}" rx="2" fill="${p.qualifies?'rgba(61,214,181,.8)':'rgba(140,150,170,.45)'}"><title>${esc(p.date)}: ${p.steps==null?'no data':p.steps.toLocaleString()+' steps'+(p.steps_source==='manual'?' (manual)':'')}${p.workouts?' · '+p.workouts+' workout(s)':''}</title></rect>${p.workouts?`<circle cx="${i*bw+bw/2}" cy="${H+7}" r="3" fill="rgba(169,137,255,.95)"/>`:''}`;}).join('')}
    <line x1="0" x2="${W}" y1="${y(goal)}" y2="${y(goal)}" stroke="currentColor" stroke-dasharray="4 4" opacity=".5"/><text x="${W-4}" y="${y(goal)-4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".7">goal ${goal.toLocaleString()}</text></svg>`;
}
function actWeight(pts){
  if(pts.length<2)return `<div class="faint">${pts.length?'one weighing: '+esc(actLb(pts[0].weight_kg))+' on '+esc(actDay(pts[0].date)):'no weight yet: enter it above or import from Samsung Health'}</div>`;
  const v=pts.map(p=>p.weight_kg),lo=Math.min(...v)-.5,hi=Math.max(...v)+.5,W=600,H=90,t0=+new Date(pts[0].date),t1=+new Date(pts[pts.length-1].date);
  const xy=pts.map(p=>[((+new Date(p.date)-t0)/Math.max(t1-t0,1))*(W-20)+10,H-((p.weight_kg-lo)/(hi-lo))*(H-10)-5]);
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Weight, last 90 days"><polyline points="${xy.map(p=>p.join(',')).join(' ')}" fill="none" stroke="rgba(169,137,255,.95)" stroke-width="2"/>${xy.map((p,i)=>`<circle cx="${p[0]}" cy="${p[1]}" r="3" fill="rgba(169,137,255,.95)"><title>${esc(pts[i].date)}: ${esc(actLb(pts[i].weight_kg))}${pts[i].source==='manual'?' (manual)':''}</title></circle>`).join('')}</svg>`;
}
function actReport(r){
  if(!r)return'';
  if(r.skipped)return `<div class="rep">Already imported${r.previous&&r.previous.imported_at?' '+esc(fmtWhen(r.previous.imported_at)):''}: this exact file was imported before, so nothing changed. Tick “import again” to re-apply it (still no duplicates).</div>`;
  const f=r.files||{},uk=Object.keys(r.unknown_exercise_types||{}),rj=Object.keys(r.rejected_rows||{}),un=r.unrecognised||[];
  return `<div class="rep" data-testid="act-import-report"><b>Imported ${esc(r.file||'')}${r.forced?' (again)':''}</b><br>${r.workouts_added||0} new workouts, ${r.days_added||0} new days <span class="faint">(file had ${r.workouts_in_file||0} workouts over ${r.days_in_file||0} days${r.first_day?', '+esc(actDay(r.first_day))+' – '+esc(actDay(r.last_day)):''}; existing rows updated, none duplicated)</span>
    <br><span class="faint">rows read: ${esc(Object.keys(f).map(k=>k.replace('_',' ')+' '+f[k]).join(', '))}</span>
    ${rj.length?`<br><span class="faint">skipped unusable rows: ${esc(rj.map(k=>k+' '+r.rejected_rows[k]).join(', '))}</span>`:''}
    ${uk.length?`<br>unrecognised exercise type codes (saved as “other”): ${esc(uk.map(k=>k+' ×'+r.unknown_exercise_types[k]).join(', '))}`:''}
    ${un.length?`<details><summary>${un.length} file${un.length===1?'':'s'} not used (not tracked yet)</summary><span class="faint">${esc(un.map(u=>u.type).join(', '))}</span></details>`:''}</div>`;
}
function buildActivity(body){
  const root=h(`<div class="scroll pad act">${loadingHTML}</div>`);body.appendChild(root);
  let D=null,editing=null,report=null,busy=false,dDay=todayISO(),dRec=null;
  const lbIn=x=>x==null?'':String(Math.round(x*10)/10);
  const dailyHTML=()=>{const r=dRec&&dRec.date===dDay?dRec:null,mn=(r&&r.manual)||{},im=(r&&r.imported)||{};
    const src=[im.steps!=null?im.steps.toLocaleString()+' steps':null,im.weight_lb!=null?im.weight_lb.toFixed(1)+' lb':null].filter(Boolean);
    return `<div class="qlog dlog" data-testid="act-daily"><span class="faint" style="font-size:11.5px;min-width:96px">steps &amp; weight</span><input class="in" type="date" name="dday" value="${esc(dDay)}" max="${todayISO()}" aria-label="Date for steps and weight" style="width:140px">
      <input class="in" type="number" name="dsteps" min="0" max="100000" step="1" value="${mn.steps??''}" placeholder="steps" aria-label="Steps (manual)" style="width:110px">
      <input class="in" type="number" name="dwlb" min="50" max="700" step="0.1" value="${lbIn(mn.weight_lb)}" placeholder="weight lb" aria-label="Weight in lb (manual)" style="width:110px">
      <button class="btn pri" data-act="daily">save</button>
      <span class="faint" style="font-size:11.5px">${r?(mn.steps!=null||mn.weight_lb!=null?'<span class="chip">manual</span> ':'')+(src.length?'imported: '+esc(src.join(' · '))+(mn.steps!=null||mn.weight_lb!=null?' (manual wins)':''):'nothing imported for this day'):'loading…'} · blank a field to clear it</span></div>`;};
  const loadDaily=async()=>{const want=dDay;try{const r=await get('/activity/daily?date='+encodeURIComponent(want));if(want===dDay){dRec=r;draw();}}catch(e){toast(e.message,'err');}};
  const draw=()=>{
    if(!D)return;
    const t=D.today||{},m=t.metrics||{},wk=D.week||{},st=D.streak||{},W=D.weight_90d||[],lw=W[W.length-1],fw=W.length>1?W[0]:null,n=(t.activities||[]).length;
    root.innerHTML=`<div class="cards">
      <div class="card"><div class="k">today</div><div class="v">${n} workout${n===1?'':'s'}</div><div class="s">${m.steps!=null?m.steps.toLocaleString()+' / '+D.steps_goal.toLocaleString()+' steps'+(m.steps_source==='manual'?' (manual)':''):'no steps yet'} · sleep ${actSleep(m.sleep_minutes)}</div></div>
      <div class="card"><div class="k">this week · ${esc(actDay(wk.start))} – ${esc(actDay(wk.end))}</div><div class="v">${wk.active_days||0} / 7 days</div><div class="s">${wk.workouts||0} workouts${wk.steps_avg!=null?' · avg '+wk.steps_avg.toLocaleString()+' steps':''}</div></div>
      <div class="card"><div class="k">streak</div><div class="v">${st.current||0} day${st.current===1?'':'s'}</div><div class="s">best ${st.best_365d||0} · ${t.qualifies?'today counts ✓':'today not yet'}</div></div>
      <div class="card"><div class="k">weight</div><div class="v">${lw?esc(actLb(lw.weight_kg)):'—'}</div><div class="s">${lw?esc(actDay(lw.date))+(lw.source==='manual'?' · manual':'')+(fw?' · '+(((lw.weight_kg-fw.weight_kg)*2.20462)>=0?'+':'')+((lw.weight_kg-fw.weight_kg)*2.20462).toFixed(1)+' lb / 90d':''):'enter below or import'}</div></div></div>
      <form class="qlog"><input class="in" name="line" placeholder="log: 11 push-ups · 3x12 squats · ran 5k in 28 min · 45 min walk" aria-label="Log a workout" autocomplete="off"><input class="in" type="date" name="day" value="${todayISO()}" max="${todayISO()}" aria-label="Workout date"><button class="btn pri">log</button></form>
      ${dailyHTML()}
      <h3 class="sec">steps · last 30 days <span class="faint" style="font-weight:400">green = streak day (${esc(st.rule||'')}) · dot = workout</span></h3>${actSteps(D.steps_30d||[],D.steps_goal)}
      <h3 class="sec">last 30 days by activity</h3>${(D.totals_30d||[]).length?`<table><tbody>${D.totals_30d.map(r=>`<tr><td class="jname">${esc(r.label)}</td><td>${r.sessions}×</td><td class="muted">${esc([r.reps?r.reps.toLocaleString()+' reps':null,r.duration_s?actDur(r.duration_s):null,r.distance_m?actMi(r.distance_m):null].filter(Boolean).join(' · '))}</td><td class="muted">${r.days} day${r.days===1?'':'s'}</td></tr>`).join('')}</tbody></table>`:'<div class="faint">nothing logged in the last 30 days</div>'}
      <h3 class="sec">recent workouts</h3>${(D.recent||[]).length?`<div class="rows">${D.recent.map(a=>editing===a.id?`<div class="row" data-id="${esc(a.id)}"><div class="ed2">
          <input class="in" type="date" name="activity_date" value="${esc(a.activity_date)}" aria-label="Date" style="width:130px"><input class="in" name="activity_type" value="${esc(a.activity_type)}" aria-label="Activity" style="width:120px">
          <input class="in" type="number" min="0" name="sets" value="${a.sets??''}" placeholder="sets" aria-label="Sets"><input class="in" type="number" min="0" name="reps" value="${a.reps??''}" placeholder="reps" aria-label="Reps">
          <input class="in" type="number" min="0" step="any" name="minutes" value="${a.duration_s?Math.round(a.duration_s/6)/10:''}" placeholder="min" aria-label="Minutes"><input class="in" name="notes" value="${esc(a.notes||'')}" placeholder="notes" aria-label="Notes" style="flex:1;min-width:80px">
          <button class="btn pri" data-act="save">save</button><button class="btn" data-act="cancel">cancel</button></div></div>`
        :`<div class="row" data-id="${esc(a.id)}"><span class="due" style="min-width:52px">${esc(actDay(a.activity_date))}</span><span class="tt"><b>${esc(a.label)}</b> <span class="muted">${esc(actAmt(a))}</span>${a.notes?' <span class="faint">— '+esc(trunc(a.notes,60))+'</span>':''}</span>${a.source!=='manual'?`<span class="chip">${a.source==='samsung_health'?'samsung':esc(a.source)}</span>`:''}<button class="btn" data-act="edit" title="Edit">✎</button><button class="btn" data-act="del" title="Delete" aria-label="Delete ${esc(a.label)}">✕</button></div>`).join('')}</div>`:'<div class="faint">no workouts yet: log one above or upload a Samsung Health export</div>'}
      <h3 class="sec">weight · last 90 days</h3>${actWeight(W)}
      <h3 class="sec">samsung health import</h3><div class="drop"><div class="faint" style="font-size:11.5px">Samsung Health → Settings → Download personal data. Upload the .zip: it is kept in the import folder and imported at once. Re-uploading never duplicates anything.</div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px"><input type="file" accept=".zip,application/zip" aria-label="Samsung Health export zip" ${busy?'disabled':''}><label class="faint" style="font-size:11.5px"><input type="checkbox" name="force"> import again if already imported</label><span class="upst faint"></span></div>
        ${actReport(report)}${!report&&D.last_import?`<div class="faint" style="font-size:11.5px;margin-top:4px">last import: ${esc(D.last_import.file_name)} · ${esc(fmtWhen(D.last_import.imported_at))}</div>`:''}</div>
      <h3 class="sec">daily steps goal</h3><div class="goal"><input class="in" type="number" min="500" max="100000" step="500" name="goal" value="${D.steps_goal}" aria-label="Daily steps goal"><button class="btn" data-act="goal">save goal</button><span class="faint" style="font-size:11.5px">a day counts toward the streak with any workout, or this many steps</span></div>`;
  };
  const load=async()=>{try{D=await get('/activity/summary');draw();loadDaily();}catch(e){root.innerHTML=errHTML(e,true);}};
  const upload=f=>{
    if(!f)return;if(!/\.zip$/i.test(f.name)){toast('choose the Samsung Health export .zip','err');return;}
    if(f.size>300*1048576){toast('file is larger than 300 MB','err');return;}
    const force=root.querySelector('[name=force]')?.checked,stEl=root.querySelector('.upst');
    const x=new XMLHttpRequest();busy=true;report=null;x.open('POST',API+'/activity/upload');x.withCredentials=true;
    x.upload.onprogress=e=>{if(e.lengthComputable&&stEl)stEl.textContent='uploading '+Math.round(e.loaded/e.total*100)+'%'+(e.loaded>=e.total?' · importing…':'');};
    x.onload=()=>{busy=false;let b={};try{b=JSON.parse(x.responseText||'{}');}catch(e){}
      if(x.status===401){onAuthLost();return;}
      if(x.status>=200&&x.status<300){report=b;toast(b.skipped?'already imported':'imported '+(b.workouts_added||0)+' workouts, '+(b.days_added||0)+' days');load();}
      else{toast(typeof b.detail==='string'?b.detail:'upload failed: '+x.status,'err');draw();}};
    x.onerror=()=>{busy=false;toast('network error while uploading','err');draw();};
    const fd=new FormData();fd.append('file',f,f.name);if(force)fd.append('force','1');x.send(fd);
  };
  root.addEventListener('submit',async e=>{const fm=e.target.closest('form.qlog');if(!fm)return;e.preventDefault();
    const line=fm.line.value.trim();if(!line)return;
    try{const r=await post('/activity/log',{text:line,activity_date:fm.day.value||todayISO()});toast('logged '+r.label+(actAmt(r)?': '+actAmt(r):''));await load();}catch(er){toast(er.message,'err');}});
  root.addEventListener('change',e=>{if(e.target.matches('input[type=file]'))upload(e.target.files[0]);
    else if(e.target.matches('[name=dday]')){const v=e.target.value||todayISO();if(v>todayISO()){toast('date must not be in the future','err');e.target.value=dDay;return;}dDay=v;dRec=null;draw();loadDaily();}});
  root.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.closest('.dlog')&&e.target.matches('input[type=number]')){e.preventDefault();root.querySelector('[data-act=daily]')?.click();}});
  root.addEventListener('dragover',e=>{const d=e.target.closest('.drop');if(d&&e.dataTransfer&&[...(e.dataTransfer.types||[])].includes('Files')){e.preventDefault();d.classList.add('on');}});
  root.addEventListener('dragleave',e=>{const d=e.target.closest('.drop');if(d&&!d.contains(e.relatedTarget))d.classList.remove('on');});
  root.addEventListener('drop',e=>{const d=e.target.closest('.drop');if(!d||!e.dataTransfer?.files?.length)return;e.preventDefault();d.classList.remove('on');upload(e.dataTransfer.files[0]);});
  root.addEventListener('click',async e=>{
    const b=e.target.closest('[data-act]');if(!b)return;const act=b.dataset.act,row=b.closest('.row'),id=row?.dataset.id;
    try{
      if(act==='retry'){root.innerHTML=loadingHTML;await load();}
      else if(act==='edit'){editing=id;draw();}
      else if(act==='cancel'){editing=null;draw();}
      else if(act==='save'){const v=n=>row.querySelector(`[name=${n}]`).value;const mins=v('minutes');
        await patch('/activity/'+id,{activity_date:v('activity_date'),activity_type:v('activity_type'),sets:v('sets')||null,reps:v('reps')||null,duration_s:mins?Math.round(parseFloat(mins)*60):null,notes:v('notes')||null});
        editing=null;toast('saved');await load();}
      else if(act==='del'){if(!armed(b,'delete?'))return;await send('DELETE','/activity/'+id);toast('deleted');await load();}
      else if(act==='daily'){const box=b.closest('.dlog'),r=dRec&&dRec.date===dDay?dRec:null;if(!r){toast('still loading that day','err');return;}
        const mn=r.manual||{},sv=box.querySelector('[name=dsteps]').value.trim(),wv=box.querySelector('[name=dwlb]').value.trim(),body={date:dDay},say=[];
        if(sv!==String(mn.steps??'')){if(sv===''){body.steps=null;say.push('clear steps');}else{const n=Number(sv);if(!Number.isInteger(n)||n<0||n>100000){toast('steps must be a whole number 0–100,000','err');return;}body.steps=n;say.push(n.toLocaleString()+' steps');}}
        if(wv!==lbIn(mn.weight_lb)){if(wv===''){body.weight_lb=null;say.push('clear weight');}else{const w=Number(wv);if(!isFinite(w)||w<50||w>700){toast('weight must be 50–700 lb','err');return;}body.weight_lb=w;say.push(w+' lb');}}
        if(!say.length){toast('nothing changed');return;}
        if(!armed(b,'save '+say.join(', ')+'?'))return;
        const res=await send('PUT','/activity/daily',body);dRec=res;toast('saved '+actDay(dDay)+': '+say.join(', '));await load();}
      else if(act==='goal'){const g=parseInt(root.querySelector('[name=goal]').value,10);
        if(!g||g<500||g>100000){toast('steps goal must be 500–100,000','err');return;}if(g===D.steps_goal)return;
        if(!armed(b,'set '+g.toLocaleString()+'?'))return;await send('PUT','/activity/goal',{steps_goal:g});toast('steps goal is now '+g.toLocaleString());await load();}
    }catch(er){toast(er.message,'err');}
  });
  load();
  return{destroy:()=>{}};
}

function buildPlanning(body){
  const root=h(`<div class="scroll pad">${loadingHTML}</div>`);body.appendChild(root);
  let D=null;
  const engOpts=sel=>`<option value="">Choose</option>`+(D.engines||[]).filter(e=>e.present).map(e=>`<option value="${esc(e.slug)}"${e.slug===sel?' selected':''}>${esc(e.name)}</option>`).join('');
  const draw=()=>{
    const seeds=D.seeds||[],engines=D.engines||[],mix=D.note_mix||{};
    const week=(mix.week&&mix.week.engines)||{},quarter=(mix.quarter&&mix.quarter.engines)||{};
    const low=D.lowest,projects=D.projects_by_engine||{};
    root.innerHTML=`<h2 style="margin:0 0 6px">Planning</h2>
      <p class="faint">Stuck in my head, then the Life Engine audit. Scores are only ones you enter.</p>
      <h3 class="sec">Stuck in my head</h3>
      ${seeds.length?seeds.map(s=>`<div class="row" data-id="${esc(s.id)}"><span class="tt"><b>${esc(s.title)}</b> <span class="muted">${esc(s.engine||'')}</span>${s.note?`<div class="faint">${esc(s.note)}</div>`:''}</span><button class="btn pri" data-act="promote">Promote to project</button><button class="btn" data-act="discard">Discard</button></div>`).join(''):'<div class="faint">Nothing parked here.</div>'}
      <form class="qlog" data-form="seed"><input class="in" name="title" placeholder="A project or system" aria-label="Title" required><input class="in" name="note" placeholder="Note" aria-label="Note"><select class="in" name="engine" aria-label="Engine" required>${engOpts('')}</select><button class="btn pri">Add</button></form>
      <h3 class="sec">Life Engine audit</h3>
      <div class="faint">${low?`Lowest recorded score is ${low.score} (${esc((low.engines||[]).join(', '))}). That is the engine to inspect.`:'No scores yet. The first quarterly audit starts from a blank history.'}</div>
      ${engines.map(e=>{const w=week[e.slug]||{},q=quarter[e.slug]||{};
        return `<form class="qlog" data-form="engine" data-slug="${esc(e.slug)}"><b>${esc(e.name)}</b> <span class="faint">week ${w.documents||0} notes · ${w.items||0} items · quarter ${q.documents||0} notes · ${q.items||0} items${e.latest_score?` · latest ${e.latest_score.score}`:' · no score yet'}</span>${e.present?`<input class="in" name="definition" value="${esc(e.description||'')}" placeholder="10/10" aria-label="10/10 definition"><input class="in" name="score" type="number" min="1" max="10" placeholder="1-10" aria-label="Score" style="width:70px"><input class="in" name="notes" placeholder="Ripple / surplus" aria-label="Ripple or surplus"><button class="btn pri">Save</button>`:'<span class="faint">Not created yet.</span>'}</form>`;}).join('')}
      <h3 class="sec">Seasonal focus</h3>
      <form class="qlog" data-form="focus"><select class="in" name="engine" aria-label="Seasonal focus">${engOpts((D.focus&&D.focus.engine)||'')}</select><input class="in" name="notes" value="${esc((D.focus&&D.focus.notes)||'')}" placeholder="Notes" aria-label="Focus notes"><button class="btn pri">Save focus</button></form>
      <h3 class="sec">DRIVE projects by engine</h3>
      ${Object.keys(projects).length?Object.keys(projects).map(slug=>`<div><div class="faint">${esc(slug)}</div>${projects[slug].map(p=>`<div class="row"><span class="tt">${esc(p.title)} <span class="muted">${esc(p.status||'')}${p.desired_outcome?'':' · outcome empty'}</span></span></div>`).join('')}</div>`).join(''):'<div class="faint">No current projects.</div>'}`;
  };
  const load=async()=>{try{D=await get('/planning');draw();}catch(e){root.innerHTML=errHTML(e,true);}};
  root.addEventListener('submit',async e=>{
    const form=e.target.closest('form');if(!form)return;e.preventDefault();
    const kind=form.dataset.form;
    try{
      if(kind==='seed'){await post('/planning/seeds',{title:form.title.value,note:form.note.value,engine:form.engine.value});toast('Saved in your head.');}
      else if(kind==='focus'){await send('PUT','/planning/focus',{engine:form.engine.value,notes:form.notes.value});toast('Seasonal focus saved.');}
      else if(kind==='engine'){
        await send('PUT','/planning/engines/'+encodeURIComponent(form.dataset.slug)+'/definition',{description:form.definition.value});
        if(form.score.value)await post('/planning/scores',{engine:form.dataset.slug,score:Number(form.score.value),notes:form.notes.value});
        toast('Saved.');
      }
      await load();
    }catch(err){toast(err.message,'err');}
  });
  root.addEventListener('click',async e=>{
    const b=e.target.closest('[data-act]');if(!b)return;
    const row=b.closest('[data-id]');if(!row)return;
    const id=row.dataset.id;
    try{
      if(b.dataset.act==='promote'){await post('/planning/seeds/'+id+'/promote',{kind:'project'});toast('Promoted to a project.');}
      else if(b.dataset.act==='discard'){await post('/planning/seeds/'+id+'/discard',{});toast('Discarded.');}
      await load();
    }catch(err){toast(err.message,'err');}
  });
  load();
}

