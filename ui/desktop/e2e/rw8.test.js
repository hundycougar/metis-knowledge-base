// Today-window "attended" checkbox tests: ONLY against the scratch-DB staging container (127.0.0.1:8789 -> assistant_groomtest).
// Toggle attended on and off on a past day with a record and on today (manual meeting), check DB + persistence after a
// reload, read-only days show no checkbox, a failed save reverts the box, and nothing creates DAILY rows.
const {chromium}=require('playwright-core');const fs=require('fs');const {execSync}=require('child_process');
const BASE='http://127.0.0.1:8789';const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const q=sql=>execSync(`ssh metis /home/box/metis/grooming-20261030/tq.sh assistant_groomtest`,{input:sql}).toString().trim();
const DAY=execSync("TZ=America/Chicago date +%F").toString().trim();
const shift=(iso,n)=>{const d=new Date(iso+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};
const dailyRows=()=>q(`select count(*)||'|'||md5(coalesce(string_agg(k.id::text||':'||(k.metadata->>'daily_date')||':'||e.updated_at::text, ',' order by k.id),'')) from knowledge_documents k join entities e on e.id=k.id where k.document_type='DAILY';`);
const meetIds=()=>q(`select coalesce(string_agg(k.id::text, ',' order by k.id),'') from knowledge_documents k join entities e on e.id=k.id where k.document_type='MEETING' and e.archived_at is null;`).split(',').filter(Boolean);
const dbAtt=(d,title)=>q(`select coalesce(k.metadata->>'attended','null') from knowledge_documents k join entities e on e.id=k.id where k.document_type='MEETING' and e.archived_at is null and k.metadata->>'daily_date'='${d}' and k.metadata->>'meeting_title'='${title.replace(/'/g,"''")}';`);
(async()=>{
 if(q('select current_database();')!=='assistant_groomtest')throw new Error('not the scratch DB');
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:1000},timezoneId:'America/Chicago'});const p=await ctx.newPage();
 const errs=[],writes=[];
 p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error'&&!/status of (40[49]|500)/.test(m.text()))errs.push(m.text());});
 const strip=u=>u.replace(BASE+'/api/plugins/personal-assistant','');
 p.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes.push(r.method()+' '+strip(r.url())+' '+(r.postData()||'').slice(0,200));});
 await p.goto(BASE+'/login?next=/desktop');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await sleep(3000);
 const api=(m,path,body)=>p.evaluate(async([m,path,body])=>{const r=await fetch('/api/plugins/personal-assistant'+path,{method:m,credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});let j=null;try{j=await r.json();}catch(e){}return {s:r.status,j};},[m,path,body]);
 const ids0=meetIds(),rows0=dailyRows();
 const cleanup=()=>{const extra=meetIds().filter(x=>!ids0.includes(x));if(extra.length){q(`update entities set archived_at=now() where id in (${extra.map(x=>`'${x}'`).join(',')});`);console.log('scratch: archived',extra.length,'MEETING docs created by this test');}};
 process.on('exit',()=>{try{cleanup();}catch(e){}});
 // PAST: latest post-cutover day before today with a record and calendar meetings that have no attended value yet
 const dates=new Set(((await api('GET','/daily/dates')).j.dates)||[]);let PAST=null,PM=null;
 for(let i=1;i<40&&!PAST;i++){const d=shift(DAY,-i);if(d<'2026-10-07')break;if(!dates.has(d))continue;
   const v=(await api('GET','/daily?date='+d)).j;const m=(v.meetings||[]).find(x=>x.attended==null&&!x.manual);if(v.editable&&v.exists&&m){PAST=d;PM=m;}}
 ok(!!PAST,'scratch has a past day with a record and a meeting: '+PAST+' "'+(PM&&PM.title)+'"');
 const W='.win[data-key="today"]',DI=W+' .tddate';
 const openToday=async()=>{await p.evaluate(()=>{if(!__metis.WM.wins.get('today'))__metis.openWin('today');});await sleep(3000);};
 const goto=async d=>{await p.fill(DI,d);await sleep(3000);};
 const box=title=>p.locator(W+' .cal .ev').filter({hasText:title}).locator('input[data-att]');
 await openToday();
 // 1. past day: one checkbox per meeting, state matches API
 await goto(PAST);
 const pv=(await api('GET','/daily?date='+PAST)).j;
 ok(await p.locator(W+' .cal input[data-att]').count()===(pv.meetings||[]).length,'past day: a checkbox per meeting ('+(pv.meetings||[]).length+')');
 ok(await p.locator(W+' .cal input[data-att]:checked').count()===(pv.meetings||[]).filter(m=>m.attended===true).length,'past day: checked state matches API');
 ok(!(await box(PM.title).isChecked()),'"'+PM.title+'" starts unchecked');
 // 2. check it -> exactly one PUT /daily/attended, DB true, persists after reload
 let w0=writes.length;
 await box(PM.title).check();await sleep(3000);
 ok(writes.slice(w0).length===1&&writes[w0].startsWith('PUT /daily/attended')&&writes[w0].includes('"date":"'+PAST+'"')&&writes[w0].includes('"attended":true'),'check: only write PUT /daily/attended attended:true '+JSON.stringify(writes.slice(w0)));
 ok(dbAtt(PAST,PM.title)==='true','DB: attended=true for "'+PM.title+'" on '+PAST);
 ok(await box(PM.title).isChecked()&&!(await box(PM.title).isDisabled()),'checkbox checked and enabled after save');
 await p.reload();await sleep(3000);await openToday();await goto(PAST);
 ok(await box(PM.title).isChecked(),'after reload: still checked');
 // 3. uncheck -> attended false, persists after reload
 w0=writes.length;await box(PM.title).uncheck();await sleep(3000);
 ok(writes.slice(w0).length===1&&writes[w0].includes('"attended":false'),'uncheck: PUT /daily/attended attended:false');
 ok(dbAtt(PAST,PM.title)==='false','DB: attended=false after uncheck');
 await p.reload();await sleep(3000);await openToday();await goto(PAST);
 ok(!(await box(PM.title).isChecked()),'after reload: unchecked');
 // 4. a failed save reverts the checkbox and says so
 await p.route('**/daily/attended',r=>r.fulfill({status:500,contentType:'application/json',body:'{"detail":"boom (test)"}'}));
 await box(PM.title).check();await sleep(2500);
 ok(!(await box(PM.title).isChecked()),'failed save: checkbox reverted');
 ok(await p.locator('.toast.terr').count()>0,'failed save: error toast');
 ok(dbAtt(PAST,PM.title)==='false','failed save: DB unchanged');
 await p.unroute('**/daily/attended');
 // 5. today: manual meeting (scratch setup), toggle on/off, persists after reload; today has no record -> none created
 const MT='rw8 attended test '+Date.now();
 const r=await api('PUT','/daily/meeting',{date:DAY,title:MT,notes:'',manual:true,time:'23:50',is_work:false});ok(r.s===200,'setup: manual meeting today ('+r.s+')');
 await p.reload();await sleep(3000);await openToday();
 ok(await box(MT).count()===1,'today: checkbox on the manual meeting');
 await box(MT).check();await sleep(3000);ok(dbAtt(DAY,MT)==='true','today: DB attended=true');
 await p.reload();await sleep(3000);await openToday();ok(await box(MT).isChecked(),'today: checked after reload');
 await box(MT).uncheck();await sleep(3000);ok(dbAtt(DAY,MT)==='false','today: DB attended=false');
 await p.reload();await sleep(3000);await openToday();ok(!(await box(MT).isChecked()),'today: unchecked after reload');
 await p.locator(W).screenshot({path:'/workspace/metis-desktop-prod/attended-scratch-today.png'}).catch(()=>{});
 // 6. read-only days: no checkboxes (pre-cutover, tomorrow)
 const LEG=[...dates].filter(d=>d<'2026-10-07').sort().pop();
 if(LEG){await goto(LEG);ok(await p.locator(W+' .cal input[data-att]').count()===0,'pre-cutover '+LEG+': no attended checkbox');}
 await goto(shift(DAY,1));ok(await p.locator(W+' .cal input[data-att]').count()===0,'tomorrow (not started): no attended checkbox');
 await goto(PAST);await box(PM.title).check();await sleep(3000);
 await p.locator(W).screenshot({path:'/workspace/metis-desktop-prod/attended-scratch-pastday.png'}).catch(()=>{});
 await box(PM.title).uncheck();await sleep(3000);
 // 7. no DAILY rows created, only attended/meeting writes
 ok(dailyRows()===rows0,'no DAILY rows created or changed ('+rows0+')');
 const other=writes.filter(w=>!w.startsWith('PUT /daily/attended')&&!w.startsWith('PUT /daily/meeting'));
 ok(other.length===0,'no other writes '+JSON.stringify(other));
 ok(errs.length===0,'no page errors '+JSON.stringify(errs));
 console.log('writes:',writes.length);
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);})().catch(e=>{console.error(e);process.exit(2);});
