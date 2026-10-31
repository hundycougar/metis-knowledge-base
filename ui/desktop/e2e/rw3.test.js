// Phase 2 write tests: ONLY against the scratch-DB staging container (127.0.0.1:8789 -> assistant_groomtest).
const {chromium}=require('playwright-core');const fs=require('fs');const {execSync}=require('child_process');
const BASE='http://127.0.0.1:8789';const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const q=sql=>execSync(`ssh metis /home/box/metis/grooming-20261030/tq.sh assistant_groomtest`,{input:sql}).toString().trim();
(async()=>{
 if(!q('select current_database();').includes('assistant_groomtest'))throw new Error('not the scratch DB');
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const p=await (await b.newContext({viewport:{width:1500,height:940}})).newPage();const errs=[],writes=[];
 p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error')errs.push(m.text());});
 p.on('request',r=>{if(r.method()!=='GET'&&r.url().includes('/api/'))writes.push(r.method()+' '+r.url().replace(BASE+'/api/plugins/personal-assistant','')+' '+(r.postData()||''));});
 await p.goto(BASE+'/login?next=/desktop');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);ok(p.url().endsWith('/desktop'),'login lands on /desktop');await sleep(3000);
 const api=(m,path,body)=>p.evaluate(async([m,path,body])=>{const r=await fetch('/api/plugins/personal-assistant'+path,{method:m,credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});let j=null;try{j=await r.json();}catch(e){}return {s:r.status,j};},[m,path,body]);
 const st=Date.now();
 // ---- task editing
 const t=await api('POST','/tasks',{title:'[desktop-test] edit '+st});const tid=(t.j&&(t.j.task||t.j).id);ok(t.s<300&&tid,'scratch task created');
 await p.evaluate(id=>__metis.openWin('item','task:'+id),tid);await sleep(2500);
 const W=`.win[data-key="item:task:${tid}"]`;await p.click(W+' [data-edit]');await p.waitForSelector(W+' form.tedit');
 await p.fill(W+' input[name=title]','[desktop-test] edited '+st);
 await p.selectOption(W+' select[name=imp]','95');
 await p.fill(W+' .tpin','desktop-test-'+st);await sleep(400);
 const create=p.locator(W+' .tpopt',{hasText:'Create new tag'});ok(await create.count()===1,'create-new-tag option offered');await create.click();
 writes.length=0;const save=p.locator(W+' [data-act="save"]');await save.click();
 ok(/save 3 changes/.test(await save.textContent()),'confirm names 3 changes: '+(await save.textContent()));await save.click();await sleep(2500);
 const pw=writes.filter(w=>w.startsWith('PATCH'));ok(pw.length===1,'one PATCH: '+JSON.stringify(pw));
 const body=pw[0]?JSON.parse(pw[0].slice(pw[0].indexOf('{'))):{};
 ok(JSON.stringify(Object.keys(body).sort())===JSON.stringify(['importance','tags','title']),'PATCH sends only changed fields: '+Object.keys(body));
 const row=q(`select t.title||'|'||t.importance from tasks t where t.id='${tid}';`);ok(row==='[desktop-test] edited '+st+'|95','DB updated: '+row);
 const tg=q(`select count(*) from entity_tags tt join tags g on g.id=tt.tag_id where tt.entity_id='${tid}' and g.name='desktop-test-${st}';`);ok(tg==='1','tag attached ('+tg+')');
 // ---- inbox: discard + file-as change
 await api('POST','/capture',{text:'[desktop-test] proposal discard '+st});await api('POST','/capture',{text:'[desktop-test] proposal fileas '+st});
 q(`insert into inbox_proposals(id,inbox_item_id,action,proposed,rationale,confidence,model,prompt_version)
  select gen_random_uuid(), i.id, 'NOTE', jsonb_build_object('title','[desktop-test] note '||${st},'tags',jsonb_build_array('desktop-test')), 'desktop test', 0.9, 'desktop-test', 'desktop-test'
  from inbox_items i where i.captured_text like '[desktop-test] proposal % ${st}';`);
 writes.length=0;await p.evaluate(()=>__metis.openWin('inbox'));await sleep(2500);
 const card=x=>p.locator('.win[data-key="inbox"] .card',{hasText:x});
 const d=card('proposal discard '+st).locator('[data-act="discard"]');await d.click();await sleep(300);
 ok(writes.length===0,'first discard click only arms');await d.click();await sleep(2500);
 const fc=card('proposal fileas '+st);await fc.locator('select[data-f="action"]').selectOption('TASK');
 await fc.locator('input.ptitle').fill('[desktop-test] filed task '+st);
 const ap=fc.locator('[data-act="approve"]');ok(/approve as task/.test(await ap.textContent()),'approve label follows file-as');await ap.click();await ap.click();await sleep(3000);
 ok(writes.some(w=>/POST \/proposals\/[0-9a-f-]+\/approve \{"action":"DISCARD"\}/.test(w)),'discard sends approve DISCARD');
 ok(writes.some(w=>w.includes('"action":"TASK"')&&w.includes('"title":"[desktop-test] filed task '+st+'"')),'file-as sends action+title only: '+JSON.stringify(writes));
 const ps=q(`select i.captured_text||'='||p.status from inbox_proposals p join inbox_items i on i.id=p.inbox_item_id where p.model='desktop-test' and i.captured_text like '%${st}' order by 1;`);
 console.log('  proposal statuses:',ps.replace(/\n/g,', '));ok(!/=PENDING/.test(ps),'both proposals decided');
 ok(q(`select count(*) from tasks where title='[desktop-test] filed task ${st}';`)==='1','filed task exists');
 // ---- terminal new task / new note
 await p.evaluate(()=>__metis.openWin('terminal'));await sleep(800);const tin='.win[data-key="terminal"] .tin';
 const typ=async s=>{await p.focus(tin);await p.keyboard.type(s);await p.keyboard.press('Enter');await sleep(1500);};
 writes.length=0;await typ('new task [desktop-test] term task '+st);ok(writes.length===0,'new task waits for confirm');await typ('y');
 await typ('new note [desktop-test] term note '+st+' -- body text '+st);await typ('y');
 ok(q(`select count(*) from tasks where title='[desktop-test] term task ${st}';`)==='1','terminal task created');
 const nl=await api('GET','/notes?limit=50');const nn=((nl.j&&(nl.j.notes||nl.j.items))||[]).filter(n=>n.title==='[desktop-test] term note '+st);
 ok(nn.length===1,'terminal note created');ok(writes.some(w=>w.startsWith('POST /notes')&&w.includes('body text '+st)),'note body sent');
 ok(errs.length===0,'no console errors '+errs.join('|'));
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);
})().catch(e=>{console.error('CRASH',e);process.exit(2);});
