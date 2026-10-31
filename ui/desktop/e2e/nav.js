const {chromium}=require('playwright-core');const fs=require('fs');
const BASE='http://127.0.0.1:8788';const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
(async()=>{const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});const p=await b.newPage();
await p.goto(BASE+'/login');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
await Promise.all([p.waitForNavigation(),p.click('form button')]);await p.waitForTimeout(2500);
console.log(JSON.stringify(await p.$$eval('button',bs=>bs.map(b=>b.textContent.trim().slice(0,30)).filter(Boolean).slice(0,40))));await b.close();})();
