// Activity on RW staging (:8789 -> tunnel 18789, assistant_groomtest). Classic tab + Desktop window.
const {chromium}=require('/workspace/metis-mockup-test/node_modules/playwright-core');const fs=require('fs');
const BASE='http://127.0.0.1:8789',A=BASE+'/api/plugins/personal-assistant',OUT='/workspace/metis-activity/shots/';
const ZA='/workspace/metis-activity/samsunghealth_synthetic_A_20261102.zip',ZB='/workspace/metis-activity/samsunghealth_synthetic_B_20261102.zip';
const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1400,height:1000},timezoneId:'America/Chicago'});const p=await ctx.newPage();
 const errs=[],apiFail=[];p.on('pageerror',e=>errs.push(e.message));p.on('dialog',d=>{console.log('INFO dialog: '+d.message());d.accept();});
 p.on('response',r=>{if(r.url().includes('/api/')&&r.status()>=400)apiFail.push(r.status()+' '+r.url().replace(BASE,''));});
 await p.goto(BASE+'/login?next=/');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await sleep(3000);
 const imp0=(await (await ctx.request.get(A+'/activity/imports')).json());console.log('INFO imports before: '+JSON.stringify(imp0).slice(0,300));
 // ---- classic
 await p.getByRole('button',{name:'Activity',exact:true}).click();await p.waitForSelector('[data-testid=activity-tab]');await sleep(1500);
 await p.screenshot({path:OUT+'01-classic-activity-before.png',fullPage:true});
 const fi='[data-testid=activity-tab] input[type=file]';
 const up=async(sel,file,force)=>{const resp=p.waitForResponse(r=>r.url().includes('/activity/upload'),{timeout:60000});await p.setInputFiles(sel,file);const r=await resp;return [r.status(),await r.json()];};
 let [s1,r1]=await up(fi,ZA);ok(s1===200&&!r1.skipped,`classic upload A #1 -> ${s1} workouts_added=${r1.workouts_added} days_added=${r1.days_added} in_file=${r1.workouts_in_file}/${r1.days_in_file}`);
 console.log('INFO report A#1 '+JSON.stringify({files:r1.files,unknown:r1.unknown_exercise_types,rejected:r1.rejected_rows,unrecognised:(r1.unrecognised||[]).map(u=>u.type),stored:r1.stored_as||r1.file}));
 await sleep(2000);await p.screenshot({path:OUT+'02-classic-after-upload-A.png',fullPage:true});
 let [s2,r2]=await up(fi,ZA);ok(s2===200&&r2.skipped===true,`classic upload A #2 (same file) -> ${s2} skipped=${r2.skipped}`);
 await sleep(1500);await p.screenshot({path:OUT+'03-classic-reupload-A-skipped.png',fullPage:true});
 // quick log
 await p.fill('[data-testid=activity-tab] input[placeholder^="Log a workout"]','3x12 squats');await p.click('[data-testid=activity-tab] button[type=submit]');await sleep(2500);
 ok(/Squats/i.test(await p.locator('[data-testid=activity-tab]').innerText()),'quick log "3x12 squats" shows in recent');
 // goal change with confirm
 await p.fill('[data-testid=activity-tab] input[aria-label="Daily steps goal"]','9000');await p.getByRole('button',{name:'Save goal'}).click();await sleep(2500);
 const g=(await (await ctx.request.get(A+'/activity/summary')).json()).steps_goal;ok(g===9000,'steps goal saved after confirm -> '+g);
 await p.screenshot({path:OUT+'04-classic-after-log-and-goal.png',fullPage:true});
 // ---- desktop
 await p.goto(BASE+'/desktop');await sleep(3500);
 await p.evaluate(()=>{if(!__metis.WM.wins.get('activity'))__metis.openWin('activity');});await sleep(3500);
 const W='.win[data-key="activity"]';ok(await p.locator(W).isVisible(),'desktop Activity window opens');
 ok(/9,000/.test(await p.locator(W).innerText()),'desktop shows goal 9,000');
 await p.locator(W).screenshot({path:OUT+'05-desktop-activity-window.png'});
 let [s3,r3]=await up(W+' input[type=file]',ZB);ok(s3===200&&!r3.skipped&&r3.workouts_added===0&&r3.days_added===0,`desktop upload B (overlapping export) -> ${s3} workouts_added=${r3.workouts_added} days_added=${r3.days_added} in_file=${r3.workouts_in_file}/${r3.days_in_file}`);
 await sleep(2000);await p.locator(W).screenshot({path:OUT+'06-desktop-upload-B-overlap.png'});
 await p.check(W+' input[name=force]');
 let [s4,r4]=await up(W+' input[type=file]',ZA);ok(s4===200&&r4.forced&&r4.workouts_added===0&&r4.days_added===0,`desktop forced re-import A -> ${s4} forced=${r4.forced} workouts_added=${r4.workouts_added} days_added=${r4.days_added}`);
 await sleep(2000);await p.locator(W).screenshot({path:OUT+'07-desktop-forced-reimport-A.png'});await p.screenshot({path:OUT+'08-desktop-full.png'});
 // restore goal to 8000 via the API (audited) so groomtest is back to default
 const rg=await ctx.request.put(A+'/activity/goal',{data:{steps_goal:8000}});ok(rg.status()===200,'goal reset to 8000');
 const imp1=(await (await ctx.request.get(A+'/activity/imports')).json());console.log('INFO imports after: '+JSON.stringify(imp1).slice(0,600));
 ok(errs.length===0,'no page errors '+JSON.stringify(errs));ok(apiFail.length===0,'no API errors '+JSON.stringify(apiFail));
 console.log(fails?`${fails} FAILED`:'ALL PASS');await b.close();process.exit(fails?1:0);})().catch(e=>{console.error(e);process.exit(2);});
