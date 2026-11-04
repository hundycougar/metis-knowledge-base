// Manual steps/weight on RW staging (:8789 via tunnel, assistant_groomtest). Classic tab + Desktop window. Cleans up after itself.
const {chromium}=require('/workspace/metis-mockup-test/node_modules/playwright-core');const fs=require('fs');
const BASE='http://127.0.0.1:8789',A=BASE+'/api/plugins/personal-assistant',OUT='/workspace/metis-activity/shots-mm/';
const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const TODAY=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Chicago'}).format(new Date()),PAST='2026-11-01';
(async()=>{const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1400,height:1100},timezoneId:'America/Chicago'});const p=await ctx.newPage();
 const errs=[],apiFail=[],dialogs=[];p.on('pageerror',e=>errs.push(e.message));p.on('dialog',d=>{dialogs.push(d.message());console.log('INFO dialog: '+d.message());d.accept();});
 p.on('response',r=>{if(r.url().includes('/api/')&&r.status()>=400)apiFail.push(r.status()+' '+r.url().replace(BASE,''));});
 await p.goto(BASE+'/login?next=/');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await sleep(3000);
 const day=async d=>(await (await ctx.request.get(A+'/activity/daily?date='+d)).json());
 const before={t:await day(TODAY),p:await day(PAST)};console.log('INFO before '+JSON.stringify(before));
 // ---- classic
 await p.getByRole('button',{name:'Activity',exact:true}).click();await p.waitForSelector('[data-testid=act-daily]');await sleep(1500);
 const F='[data-testid=act-daily]';await p.screenshot({path:OUT+'01-classic-before.png',fullPage:true});
 await p.fill(F+' input[aria-label="Weight in lb (manual)"]','174');await p.click(F+' button[type=submit]');await sleep(2500);
 let t=await day(TODAY);ok(t.manual&&t.manual.weight_kg===78.93&&t.manual.weight_lb===174&&t.manual.steps==null,'classic: today weight 174 lb saved as 78.93 kg, no steps '+JSON.stringify(t.manual));
 ok(dialogs.some(d=>/174 lb/.test(d)),'classic: confirm dialog shown before save');
 const tab=await p.locator('[data-testid=activity-tab]').innerText();ok(/174\.0 lb/.test(tab)&&/manual/i.test(tab),'classic: weight card shows 174.0 lb · manual');
 await p.fill(F+' input[type=date]',PAST);await sleep(1500);
 ok(/Imported from Samsung Health: [\d,]+ steps/.test(await p.locator(F).innerText()),'classic: past day shows imported steps');
 await p.fill(F+' input[aria-label="Steps (manual)"]','4321');await p.click(F+' button[type=submit]');await sleep(2500);
 let pd=await day(PAST);ok(pd.manual&&pd.manual.steps===4321&&pd.effective.steps===4321&&pd.effective.steps_source==='manual'&&pd.imported.steps>0,'classic: past-day manual steps win over import '+JSON.stringify(pd.effective)+' imported '+pd.imported.steps);
 await p.screenshot({path:OUT+'02-classic-after.png',fullPage:true});
 // clear the past-day steps from the classic form
 await p.fill(F+' input[aria-label="Steps (manual)"]','');await p.click(F+' button[type=submit]');await sleep(2500);
 pd=await day(PAST);ok(pd.manual===null&&pd.effective.steps_source==='imported','classic: clearing restores imported steps');
 // ---- desktop
 await p.goto(BASE+'/desktop');await sleep(3500);
 await p.evaluate(()=>{if(!__metis.WM.wins.get('activity'))__metis.openWin('activity');});await sleep(3500);
 const W='.win[data-key="activity"]',D=W+' [data-testid=act-daily]';ok(await p.locator(D).isVisible(),'desktop: daily form visible');
 ok(await p.locator(D+' [name=dwlb]').inputValue()==='174','desktop: today prefilled with manual 174');
 ok(/174\.0 lb/.test(await p.locator(W).innerText()),'desktop: weight card 174.0 lb');
 await p.fill(D+' [name=dday]',PAST);await p.dispatchEvent(D+' [name=dday]','change');await sleep(2000);
 await p.fill(D+' [name=dsteps]','5555');await p.fill(D+' [name=dwlb]','175.4');
 await p.click(D+' [data-act=daily]');await sleep(800);
 pd=await day(PAST);ok(pd.manual===null,'desktop: first click only arms (no save yet)');
 ok(/save 5,555 steps, 175.4 lb\?/.test(await p.locator(D+' [data-act=daily]').innerText()),'desktop: armed label shows what will be saved');
 await p.click(D+' [data-act=daily]');await sleep(2500);
 pd=await day(PAST);ok(pd.manual&&pd.manual.steps===5555&&pd.manual.weight_lb===175.4,'desktop: second click saves '+JSON.stringify(pd.manual));
 await p.locator(W).screenshot({path:OUT+'03-desktop-after.png'});
 // validation in the UI (no request)
 await p.fill(D+' [name=dwlb]','20');await p.click(D+' [data-act=daily]');await sleep(800);
 ok((await day(PAST)).manual.weight_lb===175.4,'desktop: out-of-range weight rejected client-side');
 // cleanup: clear everything this run created
 for(const d of [TODAY,PAST]){const r=await ctx.request.put(A+'/activity/daily',{data:{date:d,steps:null,weight_lb:null}});ok(r.status()===200,'cleanup '+d);}
 const after={t:await day(TODAY),p:await day(PAST)};ok(after.t.manual===null&&after.p.manual===null,'groomtest manual rows removed');
 ok(errs.length===0,'no page errors '+JSON.stringify(errs));ok(apiFail.length===0,'no API errors '+JSON.stringify(apiFail));
 console.log(fails?`${fails} FAILED`:'ALL PASS');await b.close();process.exit(fails?1:0);})().catch(e=>{console.error(e);process.exit(2);});
