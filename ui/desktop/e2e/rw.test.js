// Write tests against the SCRATCH DB (assistant_groomtest) staging on 127.0.0.1:8789 only.
const {chromium}=require('playwright-core');const fs=require('fs');
const BASE='http://127.0.0.1:8789';const PW=fs.readFileSync('/workspace/metis-desktop2-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const p=await (await b.newContext({viewport:{width:1500,height:940}})).newPage();const errs=[],writes=[];
 p.on('console',m=>{if(m.type()==='error')errs.push(m.text());});p.on('pageerror',e=>errs.push('pageerror: '+e.message));
 p.on('request',r=>{if(r.method()!=='GET'&&r.url().includes('/api/'))writes.push(r.method()+' '+r.url().replace(BASE+'/api/plugins/personal-assistant','')+' '+(r.postData()||''));});
 await p.goto(BASE+'/login');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);
 await p.goto(BASE+'/desktop');await sleep(3500);
 const api=(m,path,body)=>p.evaluate(async([m,path,body])=>{const r=await fetch('/api/plugins/personal-assistant'+path,{method:m,credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});return{s:r.status,j:await r.json().catch(()=>null)};},[m,path,body]);
 // setup: two test-labeled captures on scratch
 const stamp=Date.now();
 const c1=await api('POST','/capture',{text:'[desktop-test] convert me '+stamp});const c2=await api('POST','/capture',{text:'[desktop-test] review me '+stamp});
 ok(c1.s===200&&c2.s===200,'setup captures on scratch: '+c1.s+','+c2.s);
 writes.length=0;
 // inbox: convert + process with two-click confirm
 await p.evaluate(()=>__metis.openWin('inbox'));await sleep(2500);
 const card=t=>p.locator('.win[data-key="inbox"] .card',{hasText:t});
 await card('convert me '+stamp).locator('[data-act="convert"]').click();await sleep(300);
 ok(writes.length===0,'first click only arms (no write)');
 await card('convert me '+stamp).locator('[data-act="convert"]').click();await sleep(2500);
 await card('review me '+stamp).locator('[data-act="process"]').click();await card('review me '+stamp).locator('[data-act="process"]').click();await sleep(2500);
 const ib=await api('GET','/inbox');ok(!(ib.j.items||[]).some(i=>String(i.captured_text).includes(String(stamp))),'both captures left the inbox');
 ok(writes.some(w=>/POST \/inbox\/[0-9a-f-]+\/convert/.test(w))&&writes.some(w=>/POST \/inbox\/[0-9a-f-]+\/process/.test(w)),'inbox writes used classic endpoints');
 // task toggle complete + reopen
 const tk=await api('GET','/tasks?status=all&q='+encodeURIComponent('convert me '+stamp));const task=(tk.j.tasks||[])[0];
 ok(!!task,'converted task exists: '+(task&&task.status));
 if(task){
  await p.evaluate(()=>__metis.openWin('tasks'));await sleep(1500);
  await p.fill('.win[data-key="tasks"] .tq',String(stamp));await sleep(1800);
  await p.locator(`.win[data-key="tasks"] [data-toggle="${task.id}"]`).check();await sleep(2500);
  let t2=(await api('GET','/tasks?status=all&q='+stamp)).j.tasks.find(x=>x.id===task.id);ok(t2&&t2.status==='DONE','task completed via checkbox: '+(t2&&t2.status));
  await p.click('.win[data-key="tasks"] [data-f="done"]');await sleep(2000);
  await p.locator(`.win[data-key="tasks"] [data-toggle="${task.id}"]`).uncheck();await sleep(2500);
  t2=(await api('GET','/tasks?status=all&q='+stamp)).j.tasks.find(x=>x.id===task.id);ok(t2&&t2.status==='READY','task reopened via checkbox: '+(t2&&t2.status));
  ok(writes.some(w=>w.startsWith('POST /tasks/'+task.id+'/complete'))&&writes.some(w=>w.startsWith('PATCH /tasks/'+task.id+' {"status":"READY"}')),'task writes used classic endpoints');
  const del=await api('DELETE','/tasks/'+task.id);ok(del.s===200,'cleanup: archived scratch test task');
 }
 // grooming keep / dismiss / merge (two-click)
 const g0=(await api('GET','/grooming?limit=1')).j.counts;const tot0=Object.values(g0).reduce((a,b)=>a+b,0);
 await p.evaluate(()=>__metis.openWin('grooming'));await sleep(2500);
 await p.click('.win[data-key="grooming"] [data-k="TAG_TYPO"]');await sleep(2000);
 const cards=p.locator('.win[data-key="grooming"] .card');
 const ids=await cards.evaluateAll(cs=>cs.slice(0,3).map(c=>c.dataset.gid));
 await cards.nth(0).locator('[data-act="keep"]').click();await sleep(1500);
 await p.locator(`.win[data-key="grooming"] .card[data-gid="${ids[1]}"] [data-act="dismiss"]`).click();await sleep(1500);
 const mb=p.locator(`.win[data-key="grooming"] .card[data-gid="${ids[2]}"] [data-act="merge"]`);
 const nW=writes.length;await mb.click();await sleep(300);ok(writes.length===nW,'merge first click only arms');
 await mb.click();await sleep(2500);
 const g1=(await api('GET','/grooming?limit=1')).j.counts;const tot1=Object.values(g1).reduce((a,b)=>a+b,0);
 ok(tot0-tot1===3,`grooming pending ${tot0} -> ${tot1}`);
 const gw=writes.filter(w=>w.includes('/grooming/'));console.log('grooming writes:',JSON.stringify(gw));
 ok(gw.length===3&&/"decision":"keep"/.test(gw[0])&&/"decision":"dismiss"/.test(gw[1])&&/"decision":"merge","into":/.test(gw[2]),'grooming writes match classic decide payloads');
 const real=errs.filter(e=>!/favicon/.test(e));ok(real.length===0,'no console errors'+(real.length?': '+real.join(' || '):''));
 console.log('all writes:',JSON.stringify(writes));
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);
})().catch(e=>{console.error('CRASH',e);process.exit(2);});
