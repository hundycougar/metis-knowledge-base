// Today-window daily notes write tests: ONLY against the scratch-DB staging container (127.0.0.1:8789 -> assistant_groomtest).
const {chromium}=require('playwright-core');const fs=require('fs');const {execSync}=require('child_process');
const BASE='http://127.0.0.1:8789';const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const q=sql=>execSync(`ssh root@metis.tail8bf3d1.ts.net /home/box/metis/grooming-20261030/tq.sh assistant_groomtest`,{input:sql}).toString().trim();
const DAY=execSync("TZ=America/Chicago date +%F").toString().trim();
const dbNotes=()=>q(`select k.content_markdown from knowledge_documents k join entities e on e.id=k.id where k.document_type='DAILY' and e.archived_at is null and k.metadata->>'daily_date'='${DAY}';`);
(async()=>{
 if(!q('select current_database();').includes('assistant_groomtest'))throw new Error('not the scratch DB');
 const existed=dbNotes();console.log('scratch record for',DAY,'before:',existed?'exists':'none');
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:940},timezoneId:'America/Chicago'});const p=await ctx.newPage();const errs=[],writes=[];const dialogs=[];
 p.on('dialog',async d=>{dialogs.push(d.type()+': '+d.message());await d.accept();});
 p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error'&&!/status of 40[49]/.test(m.text()))errs.push(m.text());});
 const strip=u=>u.replace(BASE+'/api/plugins/personal-assistant','');
 p.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes.push(r.method()+' '+strip(r.url())+' '+(r.postData()||'').slice(0,120));});
 await p.goto(BASE+'/login?next=/desktop');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await sleep(3000);
 await p.evaluate(()=>{if(!__metis.WM.wins.get('today'))__metis.openWin('today');});await sleep(2500);
 const W='.win[data-key="today"]';
 ok(await p.locator(W+' .tdN').isVisible(),'notes section visible in Today window');
 ok((await p.locator(W+' .tdN h3').textContent()).includes(DAY),'shows the date '+DAY);
 ok(await p.locator(W+' [data-dn="save"]').isDisabled(),'save disabled when clean');
 ok(writes.length===0,'no writes on load: '+JSON.stringify(writes));
 const st=Date.now();const T1='desktop-test daily note '+st;
 const before=await p.inputValue(W+' .dnta');
 await p.fill(W+' .dnta',(before?before+'\n':'')+T1);await sleep(600);
 ok(await p.locator(W+' .ndirty').isVisible(),'unsaved marker shown');
 ok(await p.evaluate(()=>__metis.WM.wins.get('today').api.dirty()),'window reports dirty');
 // auto refresh must not clobber typed text
 await p.evaluate(()=>{__metis.invalidate&&__metis.invalidate('daily');});await p.evaluate(()=>window.dispatchEvent(new Event('x')));
 await p.click(W+' [data-dn="save"]');await sleep(3500);
 let txt=await p.inputValue(W+' .dnta');let ban=await p.locator(W+' .tdN .nbanner').textContent();
 if(!existed&&/Nothing was saved/.test(ban)){
   ok(txt.includes('----- your unsaved text below -----')&&txt.includes(T1),'creation: carried items merged above unsaved text, nothing lost');
   ok(!dbNotes().includes(T1),'creation: notes not overwritten on conflict');
   await p.fill(W+' .dnta',txt.replace('----- your unsaved text below -----\n',''));await p.click(W+' [data-dn="save"]');await sleep(3000);
 }
 let db=dbNotes();ok(db.includes(T1),'saved to scratch DB');
 ok(writes.some(w=>w.startsWith('PUT /daily/notes')),'used PUT /daily/notes');
 if(!existed)ok(writes.some(w=>w.startsWith('POST /daily/refresh')),'created day via POST /daily/refresh');
 ok(!(await p.locator(W+' .ndirty').isVisible()),'clean after save');
 // conflict: change notes elsewhere, then save from the window
 await p.type(W+' .dnta','\nmine '+st);await sleep(500);
 const other='other edit '+st;
 const cur=dbNotes().replace(/^# Notes — \S+\s*\n/,'').trim();
 const r=await p.evaluate(async([d,n])=>{const r=await fetch('/api/plugins/personal-assistant/daily/notes',{method:'PUT',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({date:d,notes:n})});return r.status;},[DAY,cur+'\n'+other]);
 ok(r===200,'external edit applied');const nw=writes.length;
 await p.click(W+' [data-dn="save"]');await sleep(3000);
 ok(!writes.slice(nw).some(w=>w.startsWith('PUT /daily/notes')),'conflict: no PUT sent');
 txt=await p.inputValue(W+' .dnta');ok(txt.includes(other)&&txt.includes('mine '+st),'conflict: both texts kept in box');
 ok(dbNotes().includes(other)&&!dbNotes().includes('mine '+st),'conflict: DB unchanged');
 // draft survives reload
 await p.reload();await sleep(4000);
 txt=await p.inputValue(W+' .dnta').catch(()=>'');ok(txt.includes('mine '+st),'draft restored after reload');
 ok((await p.locator(W+' .tdN .nbanner').textContent()).includes('Restored'),'restored banner');
 // discard + close guard
 dialogs.length=0;await p.evaluate(()=>__metis.closeWin?__metis.closeWin(__metis.WM.wins.get('today')):null);await sleep(800);
 ok(dialogs.some(d=>/unsaved/.test(d)),'close asks to confirm discarding');
 await p.evaluate(()=>__metis.openWin('today'));await sleep(2500);
 ok(!(await p.inputValue(W+' .dnta')).includes('mine '+st),'discarded draft gone after close');
 await p.screenshot({path:'/workspace/metis-desktop-prod/dailynote-scratch-today.png'});
 ok(errs.length===0,'no page errors '+JSON.stringify(errs));
 console.log('writes:',writes.join(' | '));
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);})().catch(e=>{console.error(e);process.exit(2);});
