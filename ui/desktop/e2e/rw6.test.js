// Today-window priorities checkbox write tests: ONLY against the scratch-DB staging container (127.0.0.1:8789 -> assistant_groomtest).
const {chromium}=require('playwright-core');const fs=require('fs');const {execSync}=require('child_process');
const BASE='http://127.0.0.1:8789';const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const q=sql=>execSync(`ssh metis /home/box/metis/grooming-20261030/tq.sh assistant_groomtest`,{input:sql}).toString().trim();
const DAY=execSync("TZ=America/Chicago date +%F").toString().trim();
(async()=>{
 if(q('select current_database();')!=='assistant_groomtest')throw new Error('not the scratch DB');
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:1000},timezoneId:'America/Chicago'});const p=await ctx.newPage();
 const errs=[],writes=[],dialogs=[];let dismiss=false;
 p.on('dialog',async d=>{dialogs.push(d.message());if(dismiss)await d.dismiss();else await d.accept();});
 p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error'&&!/status of 40[49]/.test(m.text()))errs.push(m.text());});
 const strip=u=>u.replace(BASE+'/api/plugins/personal-assistant','');
 p.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes.push(r.method()+' '+strip(r.url())+' '+(r.postData()||'').slice(0,120));});
 await p.goto(BASE+'/login?next=/desktop');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);ok(p.url().endsWith('/desktop'),'login lands on /desktop');await sleep(2500);
 const api=(m,path,body)=>p.evaluate(async([m,path,body])=>{const r=await fetch('/api/plugins/personal-assistant'+path,{method:m,credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});let j=null;try{j=await r.json();}catch(e){}return {s:r.status,j};},[m,path,body]);
 const st=Date.now();
 // two scratch tasks ranked to the top of the priorities snapshot (overdue since 2000, max score, '!!' title)
 const mk=async n=>{const t=await api('POST','/tasks',{title:'!! [desktop-test] priority '+n+' '+st});return t.j&&(t.j.task||t.j).id;};
 const A=await mk('A'),R=await mk('R');ok(A&&R,'scratch tasks created');
 q(`update tasks set importance=100, urgency=100, due_at='2000-01-01T00:00:00Z' where id in ('${A}','${R}'); update tasks set recurrence_rule='FREQ=DAILY' where id='${R}';`);
 const rf=await api('POST','/daily/refresh',{date:DAY});ok(rf.s===200,'scratch priorities re-snapshotted ('+rf.s+')');
 const d=await api('GET','/daily?date='+DAY);const ids=(d.j.priorities||[]).slice(0,8).map(x=>x.id);
 ok(ids.includes(A)&&ids.includes(R),'test tasks are in the top-8 priorities');
 const status=id=>q(`select status from tasks where id='${id}';`);
 writes.length=0;await p.reload();await sleep(3000);await p.evaluate(()=>{if(!__metis.WM.wins.get('today'))__metis.openWin('today');});
 await sleep(3500);
 const W='.win[data-key="today"]',P=W+' .rows.prio',PA=`${P} [data-toggle="${A}"]`,DA=`${W} .tdB .rows:not(.prio) [data-toggle="${A}"]`;
 await p.waitForSelector(PA,{timeout:15000}).catch(()=>{});
 ok(await p.locator(PA).count()===1,'priority row has a checkbox');
 ok(!(await p.locator(PA).isChecked()),'open priority unchecked');
 ok(await p.locator(DA).count()===1,'same task listed in Due today');
 ok(writes.length===0,'no writes on load: '+JSON.stringify(writes));
 // 1. complete from the priority -> same endpoint as the task list; stays listed, checked and struck through
 let n=writes.length;await p.check(PA);await sleep(3500);
 ok(writes.slice(n).some(w=>w.startsWith(`POST /tasks/${A}/complete`)),'priority used POST /tasks/{id}/complete');
 ok(status(A)==='DONE','DB: task DONE');
 ok(await p.locator(PA).isChecked(),'priority now checked');
 ok(await p.locator(`${P} .row.done:has([data-toggle="${A}"])`).count()===1,'priority row struck through (row.done)');
 ok(await p.locator(DA).count()===0,'Due today list drops the completed task (its normal behaviour)');
 // 2. undo by unchecking the priority (task-list reopen = PATCH status READY)
 n=writes.length;await p.uncheck(PA);await sleep(3500);
 ok(writes.slice(n).some(w=>w.startsWith(`PATCH /tasks/${A} `)&&w.includes('READY')),'uncheck used PATCH /tasks/{id} {status:READY}');
 ok(status(A)==='READY','DB: task reopened');
 ok(!(await p.locator(PA).isChecked()),'priority unchecked again');
 ok(await p.locator(DA).count()===1,'task back in Due today');
 // 3. complete from the Due today list -> priority reflects it
 n=writes.length;await p.check(DA);await sleep(3500);
 ok(status(A)==='DONE','DB: DONE via task list');
 ok(await p.locator(PA).isChecked(),'priority checked after completing in the task list');
 // 4. recurring priority: confirm shown; dismiss -> nothing written
 const PR=`${P} [data-toggle="${R}"]`;dismiss=true;dialogs.length=0;n=writes.length;
 await p.check(PR);await sleep(2500);
 ok(dialogs.some(x=>/recurring/.test(x)),'recurring confirm shown for priority');
 ok(!writes.slice(n).some(w=>w.includes('/complete')),'dismissed: no complete sent');
 ok(status(R)!=='DONE'&&!(await p.locator(PR).isChecked()),'dismissed: still open and unchecked');
 // accept -> completes (next occurrence scheduled by the server), priority checked, reopen refused
 dismiss=false;n=writes.length;await p.check(PR);await sleep(3500);
 ok(status(R)==='DONE','DB: recurring task completed after confirm');
 ok(await p.locator(PR).isChecked(),'recurring priority checked');
 const dis=await p.locator(PR).isDisabled();n=writes.length;
 if(!dis){await p.uncheck(PR).catch(()=>{});await sleep(2500);}
 ok(dis||!writes.slice(n).some(w=>w.startsWith('PATCH')),'done recurring priority is not reopened here');
 ok(status(R)==='DONE','DB: recurring stays DONE');
 await p.locator(W).screenshot({path:'/workspace/metis-desktop-prod/priorities-scratch-today.png'});
 ok(errs.length===0,'no page errors '+JSON.stringify(errs));
 console.log('writes:',writes.join(' | '));
 // tidy scratch: archive test tasks (scratch only)
 q(`update entities set archived_at=now() where id in (select id from tasks where title like '!! [desktop-test] priority %${st}');`);
 await api('POST','/daily/refresh',{date:DAY});
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);})().catch(e=>{console.error(e);process.exit(2);});
