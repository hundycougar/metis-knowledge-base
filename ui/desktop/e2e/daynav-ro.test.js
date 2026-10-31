// Day navigation on READ-ONLY staging (prod data, DB session forced read-only): 127.0.0.1:8788. GETs only; prod itself: login page only.
const {chromium}=require('playwright-core');const fs=require('fs');
const BASE='http://127.0.0.1:8788',A=BASE+'/api/plugins/personal-assistant',OUT='/workspace/metis-desktop-prod/';
const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:1000},timezoneId:'America/Chicago',ignoreHTTPSErrors:true});const p=await ctx.newPage();
 const writes=[],errs=[],apiFail=[],refresh=[];
 p.on('request',r=>{const u=r.url();if(u.includes('/api/')&&r.method()!=='GET')writes.push(r.method()+' '+u);if(u.includes('/daily/refresh'))refresh.push(u);});
 p.on('pageerror',e=>errs.push(e.message));p.on('response',r=>{if(r.url().includes('/api/')&&r.status()>=400)apiFail.push(r.status()+' '+r.url().replace(BASE,''));});
 await p.goto('https://metis.tail8bf3d1.ts.net:8787/login?next=/desktop');await sleep(1000);await p.screenshot({path:OUT+'daynav-prod-login.png'});
 await p.goto(BASE+'/login?next=/desktop');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await sleep(3000);
 // server-side: GET /daily?date= on a read-only DB session for record / no-record / pre-cutover / future days
 const dates=(await (await ctx.request.get(A+'/daily/dates')).json()).dates||[];ok(dates.length>0,'/daily/dates -> '+dates.length+' days');
 const today=await p.evaluate(()=>new Date().toLocaleDateString('en-CA'));
 const sh=(d,n)=>{const x=new Date(d+'T12:00:00Z');x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10);};
 const past=dates.filter(d=>d<today&&d>='2026-10-07').sort().pop();
 let norec=null;for(let d=sh(today,-1);d>='2026-10-07';d=sh(d,-1))if(!dates.includes(d)){norec=d;break;}
 for(const d of [past,norec,'2026-10-06','2026-09-15',sh(today,1),sh(today,7)].filter(Boolean)){
   const r=await ctx.request.get(A+'/daily?date='+d);let j={};try{j=await r.json();}catch(e){}
   ok(r.status()===200,`GET /daily?date=${d} on read-only DB -> ${r.status()} exists=${j.exists} editable=${j.editable}`);}
 const d2=(await (await ctx.request.get(A+'/daily/dates')).json()).dates||[];ok(d2.length===dates.length,'no new daily dates after past-day reads ('+d2.length+')');
 if(!norec)console.log('INFO no post-cutover past day without a record in prod');
 // UI
 await p.evaluate(()=>{if(!__metis.WM.wins.get('today'))__metis.openWin('today');});await sleep(4000);
 const W='.win[data-key="today"]';
 ok(/Today/.test(await p.locator(W+' .tbar .ttl').textContent()),'title Today');
 await p.locator(W+' .tddate').fill(past);await p.locator(W+' .tddate').dispatchEvent('change');await sleep(4000);
 const ttl=(await p.locator(W+' .tbar .ttl').textContent()).trim();ok(ttl!=='Today'&&!/^Today$/.test(ttl),'title for past day: '+ttl);
 ok(/● daily record/.test(await p.locator(W+' .tdrec').textContent()),'record marker shown');
 ok(await p.locator(W+' [data-day="today"]:not(.lnk)').isVisible(),'today button visible');
 const pr=await p.locator(W+' .rows.prio [data-toggle]').count(),pc=await p.locator(W+' .rows.prio [data-toggle]:checked').count();console.log('INFO past-day priorities',pr,'checked',pc);
 await p.locator(W).screenshot({path:OUT+'daynav-desktop-pastday.png'});await p.screenshot({path:OUT+'daynav-desktop-full.png'});
 await p.locator(W+' .tddate').fill('2026-10-06');await p.locator(W+' .tddate').dispatchEvent('change');await sleep(4000);
 ok(/pre-cutover/i.test(await p.locator(W).innerText()),'pre-cutover day labelled');
 await p.locator(W).screenshot({path:OUT+'daynav-desktop-precutover.png'});
 await p.click(W+' [data-day="today"]:not(.lnk)');await sleep(3500);
 ok(/Today/.test(await p.locator(W+' .tbar .ttl').textContent()),'back to Today');
 ok(writes.length===0,'no writes: '+JSON.stringify(writes));ok(refresh.length===0,'no /daily/refresh');ok(errs.length===0,'no page errors '+JSON.stringify(errs));
 ok(apiFail.length===0,'no API errors '+JSON.stringify(apiFail));
 console.log(fails?`${fails} FAILED`:'ALL PASS');await b.close();process.exit(fails?1:0);})().catch(e=>{console.error(e);process.exit(2);});
