// Today-window day navigation tests: ONLY against the scratch-DB staging container (127.0.0.1:8789 -> assistant_groomtest).
// navigate back/forward, date picker, today button, past-day notes save, dirty-guard prompt, 5-min refresh stays on the
// selected day, and viewing other days creates no daily rows (no POST /daily/refresh at all).
const {chromium}=require('playwright-core');const fs=require('fs');const {execSync}=require('child_process');
const BASE='http://127.0.0.1:8789';const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const q=sql=>execSync(`ssh metis /home/box/metis/grooming-20261030/tq.sh assistant_groomtest`,{input:sql}).toString().trim();
const DAY=execSync("TZ=America/Chicago date +%F").toString().trim();
const shift=(iso,n)=>{const d=new Date(iso+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};
const label=iso=>new Date(iso+'T12:00:00Z').toLocaleDateString('en-US',{timeZone:'UTC',weekday:'short',month:'short',day:'numeric'}).replace(/,/g,'');
const dailyRows=()=>q(`select count(*)||'|'||md5(coalesce(string_agg(k.id::text||':'||(k.metadata->>'daily_date'), ',' order by k.id),'')) from knowledge_documents k where k.document_type='DAILY';`);
const dbNotes=d=>q(`select k.content_markdown from knowledge_documents k join entities e on e.id=k.id where k.document_type='DAILY' and e.archived_at is null and k.metadata->>'daily_date'='${d}';`);
(async()=>{
 if(q('select current_database();')!=='assistant_groomtest')throw new Error('not the scratch DB');
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:1000},timezoneId:'America/Chicago'});const p=await ctx.newPage();
 await p.clock.install();
 const errs=[],writes=[],gets=[],dialogs=[];let dismiss=false;
 p.on('dialog',async d=>{dialogs.push(d.message());if(dismiss)await d.dismiss();else await d.accept();});
 p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error'&&!/status of 40[49]/.test(m.text()))errs.push(m.text());});
 const strip=u=>u.replace(BASE+'/api/plugins/personal-assistant','');
 p.on('request',r=>{if(!r.url().includes('/api/'))return;if(r.method()!=='GET')writes.push(r.method()+' '+strip(r.url())+' '+(r.postData()||'').slice(0,160));else gets.push(strip(r.url()));});
 await p.goto(BASE+'/login?next=/desktop');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await sleep(3000);
 const api=(m,path,body)=>p.evaluate(async([m,path,body])=>{const r=await fetch('/api/plugins/personal-assistant'+path,{method:m,credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});let j=null;try{j=await r.json();}catch(e){}return {s:r.status,j};},[m,path,body]);
 // pick days in the scratch DB: PAST = latest post-cutover day before today with a v2 record; EMPTY = a recent day with none
 const dates=new Set(((await api('GET','/daily/dates')).j.dates)||[]);
 let PAST=null,EMPTY=null;
 for(let i=1;i<40&&(!PAST||!EMPTY);i++){const d=shift(DAY,-i);if(d<'2026-10-07')break;
   if(!dates.has(d)){if(!EMPTY)EMPTY=d;continue;}
   if(!PAST){const v=await api('GET','/daily?date='+d);if(v.j&&v.j.editable&&v.j.exists)PAST=d;}}
 let HID=null;   // scratch only: no post-cutover day lacks a record, so hide one (archived_at) for the test and restore it after
 if(!EMPTY){const d='2026-10-08';HID=q(`select k.id from knowledge_documents k join entities e on e.id=k.id where k.document_type='DAILY' and e.archived_at is null and k.metadata->>'daily_date'='${d}';`);
   if(HID&&/^[0-9a-f-]{36}$/.test(HID)){q(`update entities set archived_at=now() where id='${HID}';`);EMPTY=d;}else HID=null;}
 process.on('exit',()=>{if(HID)q(`update entities set archived_at=null where id='${HID}';`);});
 console.log('scratch days: today',DAY,'past-with-record',PAST,'empty',EMPTY);
 ok(!!PAST,'scratch has a past post-cutover day with a record');
 const rows0=dailyRows(),notes0=PAST?dbNotes(PAST):'';
 writes.length=0;
 await p.evaluate(()=>{if(!__metis.WM.wins.get('today'))__metis.openWin('today');});await sleep(3000);
 const W='.win[data-key="today"]',TTL=W+' .tbar .ttl',DI=W+' .tddate',TB=W+' [data-day="today"]:not(.lnk)';
 const title=()=>p.locator(TTL).textContent();
 const tdHidden=async()=>!(await p.locator(TB).isVisible());
 ok(await title()==='Today','title "Today" on load');ok(await p.inputValue(DI)===DAY,'date input shows today');ok(await tdHidden(),'today button hidden on today');
 ok(await p.locator(W+' .tdB h3',{hasText:'Due today'}).count()===1,'Due today shown for today');
 // 1. ◀ back one day
 const Y=shift(DAY,-1);let g=gets.length;
 await p.click(W+' [data-day="prev"]');await sleep(2500);
 ok(await title()===label(Y),'◀: title '+label(Y)+' (got '+await title()+')');
 ok(await p.inputValue(DI)===Y,'◀: date input '+Y);ok(!(await tdHidden()),'◀: today button shown');
 ok(gets.slice(g).some(u=>u==='/daily?date='+Y),'◀: GET /daily?date='+Y);
 ok(await p.locator(W+' .tdB h3',{hasText:'Due today'}).count()===0,'◀: no Due today list on another day');
 ok((await p.locator(W+' .tdA .date').textContent()).includes(new Date(Y+'T12:00:00Z').toLocaleDateString('en-US',{timeZone:'UTC',month:'long',day:'numeric'})),'◀: hero shows that date');
 // 2. ▶ forward -> today again
 await p.click(W+' [data-day="next"]');await sleep(2500);
 ok(await title()==='Today'&&await tdHidden()&&await p.inputValue(DI)===DAY,'▶: back on today, today button hidden');
 // 3. ▶ to tomorrow: notes read-only (not started), nothing created
 await p.click(W+' [data-day="next"]');await sleep(2500);
 const TM=shift(DAY,1);ok(await title()===label(TM),'▶ from today: tomorrow '+label(TM));
 ok(!(await p.locator(W+' .dnedit').isVisible())&&(await p.locator(W+' .dnro').textContent()).includes('hasn’t started'),'tomorrow: notes read-only "not started"');
 // 4. today button
 await p.click(TB);await sleep(2500);ok(await title()==='Today'&&await tdHidden(),'today button returns to today');
 // 5. date picker -> EMPTY (no record): read-only notes, no writes
 if(EMPTY){await p.fill(DI,EMPTY);await sleep(2500);
   ok(await title()===label(EMPTY),'date picker: '+label(EMPTY));
   ok(!(await p.locator(W+' .dnedit').isVisible())&&/No daily record/.test(await p.locator(W+' .dnro').textContent()),'day without record: notes read-only, says no record');
   ok(HID||/no daily record/.test(await p.locator(W+' .tdrec').textContent()),'header marks day without record');
   ok(/no daily record/.test(await p.locator(W+' .tdA .wx').first().textContent()),'hero says no daily record');}
 else console.log('NOTE scratch has a record for every day since the cutover; no-record day not exercised');
 // pre-cutover day: saved legacy view read-only, notes read-only
 const LEG=[...dates].filter(d=>d<'2026-10-07').sort().pop();
 if(LEG){await p.fill(DI,LEG);await sleep(3000);
   ok(await title()===label(LEG),'pre-cutover day '+LEG);
   ok(!(await p.locator(W+' .dnedit').isVisible())&&/pre-cutover/.test(await p.locator(W+' .dnro').textContent()),'pre-cutover: notes read-only');
   const lv=(await api('GET','/daily?date='+LEG)).j;
   ok(!lv.legacy_markdown||await p.locator(W+' details.digest summary',{hasText:'Saved Daily View'}).count()===1,'pre-cutover: saved Daily View shown read-only');}
 // 6. date picker -> PAST: priorities snapshot + editable notes, save writes only PUT /daily/notes for PAST
 let w0=writes.length;
 await p.fill(DI,PAST);await sleep(3000);
 ok(await title()===label(PAST),'date picker: '+label(PAST));
 ok(/● daily record/.test(await p.locator(W+' .tdrec').textContent()),'header marks day with record');
 ok((await p.locator(W+' .tdN h3').textContent()).includes('Your notes for '+label(PAST)),'notes heading names the day');
 ok(await p.locator(W+' .dnta').isVisible(),'past day with record: notes editable');
 const pv=(await api('GET','/daily?date='+PAST)).j;
 ok(await p.locator(W+' .rows.prio [data-toggle]').count()===Math.min(8,(pv.priorities||[]).filter(x=>x.id).length),'past priorities rendered from that day snapshot ('+(pv.priorities||[]).length+')');
 ok(await p.locator(W+' .rows.prio [data-toggle]:checked').count()===Math.min(8,(pv.priorities||[]).slice(0,8).filter(x=>x.done).length),'past priorities done-state matches API');
 ok(writes.length===w0,'navigation alone wrote nothing: '+JSON.stringify(writes.slice(w0)));
 const st=Date.now(),T1='daynav past-day note '+st;
 const before=await p.inputValue(W+' .dnta');
 await p.fill(W+' .dnta',(before?before+'\n':'')+T1);await sleep(600);
 await p.click(W+' [data-dn="save"]');await sleep(3500);
 ok(dbNotes(PAST).includes(T1),'past-day notes saved to scratch DB');
 ok(writes.slice(w0).length===1&&writes[w0].startsWith('PUT /daily/notes')&&writes[w0].includes('"date":"'+PAST+'"'),'only write: PUT /daily/notes for '+PAST+' '+JSON.stringify(writes.slice(w0)));
 ok(!(await p.locator(W+' .ndirty').isVisible()),'clean after save');
 // 7. dirty guard: type, try ◀ / today -> prompt; dismiss stays; accept switches, draft kept and restored
 await p.type(W+' .dnta','\nunsaved '+st);await sleep(700);
 dismiss=true;dialogs.length=0;
 await p.click(TB);await sleep(1500);
 ok(dialogs.some(d=>/aren't saved/.test(d)&&d.includes(PAST)),'switching with unsaved notes prompts');
 ok(await title()===label(PAST)&&(await p.inputValue(W+' .dnta')).includes('unsaved '+st),'dismissed: still on '+PAST+', text intact');
 dialogs.length=0;await p.fill(DI,shift(PAST,-1));await sleep(1500);
 {const t=await title(),v=await p.inputValue(DI);ok(dialogs.length>=1&&t===label(PAST)&&v===PAST,'date picker also guarded; input reset to '+PAST+' '+JSON.stringify([dialogs.length,t,v]));}
 dismiss=false;dialogs.length=0;await p.click(TB);await sleep(2500);
 ok(dialogs.length===1&&await title()==='Today','accepted: moved to today');
 ok(!(await p.evaluate(()=>__metis.WM.wins.get('today').api.dirty())),'today notes not dirty after switch');
 ok(await p.evaluate(k=>!!localStorage.getItem(k),'metis.desktop.dailydraft.'+PAST),'draft for '+PAST+' kept on device');
 await p.fill(DI,PAST);await sleep(3000);
 ok((await p.inputValue(W+' .dnta')).includes('unsaved '+st)&&/Restored/.test(await p.locator(W+' .tdN .nbanner').textContent()),'returning restores the draft');
 ok(!dbNotes(PAST).includes('unsaved '+st),'draft never written to DB');
 dialogs.length=0;await p.click(W+' [data-dn="revert"]');await sleep(800);ok(!(await p.locator(W+' .ndirty').isVisible()),'draft discarded');
 // 8. 5-minute refresh re-reads the selected day (not today)
 g=gets.length;await p.clock.fastForward(300500);await sleep(4000);
 const after=gets.slice(g);
 ok(after.some(u=>u==='/daily?date='+PAST),'refresh re-read /daily?date='+PAST);
 ok(!after.some(u=>u==='/daily'),'refresh did not load today ('+JSON.stringify(after.filter(u=>u.startsWith('/daily')))+')');
 ok(await title()===label(PAST)&&await p.inputValue(DI)===PAST,'still on '+PAST+' after refresh');
 // 9. terminal: today <date>
 await p.evaluate(()=>{if(!__metis.WM.wins.get('terminal'))__metis.openWin('terminal');});await sleep(800);
 const TI='.win[data-key="terminal"] input';
 if(await p.locator(TI).count()){await p.fill(TI,'today '+PAST);await p.press(TI,'Enter');await sleep(2500);
   const out=await p.locator('.win[data-key="terminal"]').textContent();
   ok(out.includes('[open in Today]')&&/daily record/.test(out),'terminal "today '+PAST+'" prints that day');}
 else ok(false,'terminal input found');
 // 10. back to today; no daily rows created; no /daily/refresh ever
 await p.click(TB).catch(()=>{});await sleep(2000);
 ok(dailyRows()===rows0,'no DAILY rows created/removed by navigation ('+rows0+')');
 ok(!writes.some(w=>w.includes('/daily/refresh')),'no POST /daily/refresh sent');
 await p.locator(W).screenshot({path:'/workspace/metis-desktop-prod/daynav-scratch-pastday.png'}).catch(()=>{});
 ok(errs.length===0,'no page errors '+JSON.stringify(errs));
 console.log('writes:',writes.join(' | '));
 // tidy scratch: put the past day's notes back as they were
 if(PAST){const orig=notes0.replace(/^# Notes — \S+\s*\n/,'').trim();const r=await api('PUT','/daily/notes',{date:PAST,notes:orig});console.log('restored scratch notes for',PAST,r.s);}
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);})().catch(e=>{console.error(e);process.exit(2);});
