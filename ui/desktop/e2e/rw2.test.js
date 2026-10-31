const {chromium}=require('playwright-core');const fs=require('fs');const {execSync}=require('child_process');
const BASE='http://127.0.0.1:8789';const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const p=await (await b.newContext({viewport:{width:1500,height:940}})).newPage();const errs=[],writes=[];
 p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error')errs.push(m.text());});
 p.on('request',r=>{if(r.method()!=='GET'&&r.url().includes('/api/'))writes.push(r.method()+' '+r.url().replace(BASE+'/api/plugins/personal-assistant','')+' '+(r.postData()||''));});
 await p.goto(BASE+'/login');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await p.goto(BASE+'/desktop');await sleep(3000);
 const api=(m,path,body)=>p.evaluate(async([m,path,body])=>{const r=await fetch('/api/plugins/personal-assistant'+path,{method:m,credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});return{s:r.status,j:await r.json().catch(()=>null)};},[m,path,body]);
 const st=Date.now();
 await api('POST','/capture',{text:'[desktop-test] proposal approve '+st});await api('POST','/capture',{text:'[desktop-test] proposal reject '+st});
 const sql=`insert into inbox_proposals(id,inbox_item_id,action,proposed,rationale,confidence,model,prompt_version)
  select gen_random_uuid(), i.id, 'NOTE', jsonb_build_object('title','[desktop-test] note '||${st},'tags',jsonb_build_array('desktop-test')), 'desktop test', 0.9, 'desktop-test', 'desktop-test'
  from inbox_items i where i.captured_text like '[desktop-test] proposal % ${st}';`;
 execSync(`ssh metis /home/box/metis/grooming-20261030/tq.sh assistant_groomtest`,{input:sql});
 const pr=(await api('GET','/proposals')).j.proposals.filter(x=>String(x.captured_text).includes(String(st)));ok(pr.length===2,'2 scratch test proposals');
 writes.length=0;await p.evaluate(()=>__metis.openWin('inbox'));await sleep(2500);
 const card=t=>p.locator('.win[data-key="inbox"] .card',{hasText:t});
 const a=card('proposal approve '+st).locator('[data-act="approve"]');await a.click();await a.click();await sleep(3000);
 const r=card('proposal reject '+st).locator('[data-act="reject"]');await r.click();await r.click();await sleep(2500);
 const left=(await api('GET','/proposals')).j.proposals.filter(x=>String(x.captured_text).includes(String(st)));ok(left.length===0,'both proposals decided');
 ok(writes.some(w=>/POST \/proposals\/[0-9a-f-]+\/approve \{\}/.test(w))&&writes.some(w=>/POST \/proposals\/[0-9a-f-]+\/reject \{\}/.test(w)),'proposal writes: '+JSON.stringify(writes));
 const out=execSync(`ssh metis /home/box/metis/grooming-20261030/tq.sh assistant_groomtest`,{input:`select status from inbox_proposals where model='desktop-test' and proposed->>'title' like '%${st}' order by status;`}).toString().trim();
 console.log('scratch proposal statuses:',out.replace(/\n/g,','));
 ok(errs.length===0,'no console errors '+errs.join('|'));
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);
})().catch(e=>{console.error('CRASH',e);process.exit(2);});
