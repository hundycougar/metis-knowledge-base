// :8788 = activity image on PROD DB forced read-only. Other tabs must work; Activity is expected to error until prod is migrated. GETs only.
const {chromium}=require('/workspace/metis-mockup-test/node_modules/playwright-core');const fs=require('fs');
const BASE='http://127.0.0.1:8788',OUT='/workspace/metis-activity/shots/';
const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};
(async()=>{const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1400,height:1000},timezoneId:'America/Chicago'});const p=await ctx.newPage();
 const writes=[],errs=[],fail=[];p.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes.push(r.method()+' '+r.url());});
 p.on('pageerror',e=>errs.push(e.message));p.on('response',r=>{if(r.url().includes('/api/')&&r.status()>=400)fail.push(r.status()+' '+r.url().replace(BASE,''));});
 await p.goto(BASE+'/login?next=/');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await sleep(3000);
 for(const t of ['Today','Tasks','Travel','Knowledge']){await p.getByRole('button',{name:t,exact:true}).click();await sleep(2500);}
 await p.getByRole('button',{name:'Travel',exact:true}).click();await sleep(2500);await p.screenshot({path:OUT+'10-ro-prod-classic-travel.png'});
 const nonAct=fail.filter(f=>!f.includes('/activity/'));ok(nonAct.length===0,'other tabs: no API errors '+JSON.stringify(nonAct));
 await p.getByRole('button',{name:'Activity',exact:true}).click();await sleep(2500);await p.screenshot({path:OUT+'11-ro-prod-classic-activity-premigration.png'});
 console.log('INFO activity on unmigrated prod: '+JSON.stringify(fail.filter(f=>f.includes('/activity/'))));
 await p.goto(BASE+'/desktop');await sleep(5000);await p.screenshot({path:OUT+'12-ro-prod-desktop.png'});
 ok(writes.filter(w=>!w.includes('/login')).length===0,'no writes '+JSON.stringify(writes));ok(errs.length===0,'no page errors '+JSON.stringify(errs));
 console.log(fails?`${fails} FAILED`:'ALL PASS');await b.close();process.exit(fails?1:0);})().catch(e=>{console.error(e);process.exit(2);});
