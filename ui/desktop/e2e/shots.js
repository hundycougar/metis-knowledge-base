// Screenshots only. Prod-data views come from the READ-ONLY staging (127.0.0.1:8788, same image, DB session read-only); prod itself: login page only.
const {chromium}=require('playwright-core');const fs=require('fs');
const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();const OUT='/workspace/metis-desktop-prod/';const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:1000},timezoneId:'America/Chicago',ignoreHTTPSErrors:true});const p=await ctx.newPage();const writes=[];
 p.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes.push(r.method()+' '+r.url());});
 await p.goto('https://metis.tail8bf3d1.ts.net:8787/login?next=/desktop');await sleep(1000);await p.screenshot({path:OUT+'priorities-prod-login.png'});
 const B='http://127.0.0.1:8788';await p.goto(B+'/login?next=/desktop');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);await sleep(3000);
 await p.evaluate(()=>{if(!__metis.WM.wins.get('today'))__metis.openWin('today');});await sleep(4000);
 const W='.win[data-key="today"]';const n=await p.locator(W+' .rows.prio [data-toggle]').count();const c=await p.locator(W+' .rows.prio [data-toggle]:checked').count();
 console.log('prod-data priorities rows with checkbox:',n,'checked:',c);
 await p.evaluate(W=>{const w=document.querySelector(W);const s=w&&w.querySelector('.rows.prio');if(s)s.scrollIntoView({block:'start'});},W);await sleep(500);
 await p.locator(W).screenshot({path:OUT+'priorities-desktop-today.png'});await p.screenshot({path:OUT+'priorities-desktop-full.png'});
 await p.goto(B+'/');await sleep(3000);
 const daily=p.locator('button,a',{hasText:/^Daily$/}).first();if(await daily.count()){await daily.click();await sleep(3000);}
 await p.screenshot({path:OUT+'priorities-classic-daily.png'});
 console.log('writes:',JSON.stringify(writes));await b.close();})().catch(e=>{console.error(e);process.exit(2);});
