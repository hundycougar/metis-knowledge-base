// Read-only staging (prod data, DB session forced read-only, staging-only login): 127.0.0.1:8788
const {chromium}=require('playwright-core');const fs=require('fs');
const BASE=process.env.BASE||'http://127.0.0.1:8788';const OUT='/workspace/metis-desktop-prod/';
const PW=fs.readFileSync('/workspace/metis-desktop2-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:940}});
 const p=await ctx.newPage();const errs=[],apiFail=[];
 p.on('console',m=>{if(m.type()==='error')errs.push(m.text());});
 p.on('pageerror',e=>errs.push('pageerror: '+e.message));
 p.on('response',r=>{if(r.url().includes('/api/')&&r.status()>=400)apiFail.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,''));});
 // 1. login redirect
 await p.goto(BASE+'/desktop');ok(new URL(p.url()).pathname==='/login'&&new URL(p.url()).search==='?next=/desktop','unauthenticated /desktop -> '+new URL(p.url()).pathname+new URL(p.url()).search);
 await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button, form [type=submit]')]);
 ok(new URL(p.url()).pathname==='/desktop','login returns to /desktop (next)');
 await p.evaluate(()=>localStorage.removeItem('metis.view.last'));await p.goto(BASE+'/');ok(new URL(p.url()).pathname==='/','classic / loads');
 await p.waitForTimeout(2500);
 // 2. classic pages still load + desktop link
 const link=await p.$('a[href="/desktop"]');ok(!!link,'classic topbar has Desktop view link');
 console.log('classic nav buttons:',JSON.stringify(await p.$$eval('nav button, header button, aside button',bs=>bs.map(b=>b.textContent.trim()).filter(Boolean).slice(0,30))));
 for(const t of ['Daily','Today','Tasks','Knowledge','Review','People','Map']){
   const btn=p.locator('button',{hasText:new RegExp('^\\s*'+t)}).first();
   const n=await btn.count();if(!n){ok(false,'classic nav '+t+' not found');continue;}
   await btn.click();await p.waitForTimeout(1500);
   const txt=await p.evaluate(()=>document.body.innerText.length);ok(txt>200,'classic '+t+' renders ('+txt+' chars)');
 }
 const btnG=p.locator('button',{hasText:/^\s*Grooming/}).first();if(await btnG.count()){await btnG.click();await p.waitForTimeout(1500);ok(true,'classic Review > Grooming opens');}
 const classicErr=errs.length;
 // 3. desktop
 await p.evaluate(()=>localStorage.removeItem('metis.desktop.layout.v1'));
 await link.click().catch(async()=>{await p.goto(BASE+'/desktop');});
 await p.waitForURL(/\/desktop/);await p.waitForTimeout(4000);
 const keys=await p.evaluate(()=>[...__metis.WM.wins.keys()]);ok(keys.includes('mindmap')&&keys.includes('today')&&keys.includes('terminal'),'default windows: '+keys.join(','));
 const badge=await p.textContent('#betaBadge');ok(badge.trim()==='beta','beta badge');
 ok(!(await p.content()).includes('MOCKUP'),'no MOCKUP text');
 const today=await p.textContent('.win[data-key="today"]');ok(/Due today · \d+/.test(today)&&/open tasks/.test(today),'Today shows real data');
 let st=await p.evaluate(()=>__metis.WM.wins.get('mindmap').api._state());ok(st.center&&st.count>1,'mind map centered on '+st.center+' with '+st.count+' nodes');
 await p.screenshot({path:OUT+'01-desktop-default.png'});
 // 4. terminal commands
 const term='.win[data-key="terminal"]';
 const run=async c=>{await p.evaluate(()=>__metis.focusWin(__metis.WM.wins.get('terminal')));await sleep(150);await p.click(term+' .term',{position:{x:30,y:30}});await p.keyboard.type(c);await p.keyboard.press('Enter');
   for(let i=0;i<60;i++){await sleep(250);if(!(await p.$(term+' .ol.pending')))break;}
   const out=await p.evaluate(s=>{const o=[...document.querySelectorAll(s+' .out .ol')];let i=-1;o.forEach((x,k)=>{if(x.querySelector('.cmdl'))i=k;});return o.slice(i+1).map(x=>x.textContent).join('\n');},term);return out;};
 const cmds={help:/hybrid knowledge search/,'search metis':/result/,tags:/tags · most used/,today:/due today/,tasks:/open task/,'tasks done':/done task/,inbox:/inbox zero|awaiting review/,groom:/pending suggestions|no pending/,jobs:/rc=|not available/};
 for(const [c,re] of Object.entries(cmds)){const o=await run(c);ok(re.test(o)&&!/^error:|command not found/m.test(o),'terminal '+c+' -> '+o.split('\n').slice(0,2).join(' | ').slice(0,140));}
 const topTag=await p.evaluate(()=>TAGLIST[0]);
 let o=await run('tag '+topTag);ok(/items/.test(o),'terminal tag '+topTag+' -> '+o.split('\n')[0].slice(0,120));
 o=await run('map #'+topTag);await sleep(2500);st=await p.evaluate(()=>__metis.WM.wins.get('mindmap').api._state());ok(st.center==='tag:'+topTag&&st.count>1,'map recentered '+st.center+' nodes='+st.count);
 o=await run('open tasks');ok(await p.evaluate(()=>__metis.WM.wins.has('tasks')),'open tasks app');
 o=await run('search meeting');const firstId=await p.evaluate(s=>{const l=[...document.querySelectorAll(s+' .lnk[data-open]')].pop();return l&&l.dataset.open;},term);
 // 5. mind map expand (a non-center node)
 const mm=()=>p.evaluate(()=>__metis.WM.wins.get('mindmap').api._state());
 st=await mm();const kid=st.ids.find(i=>i!==st.center&&!i.startsWith('more:'));
 await p.evaluate(id=>__metis.WM.wins.get('mindmap').api._click(id),kid);await sleep(3000);
 const st2=await mm();ok(st2.count>st.count||await p.evaluate(id=>__metis.WM.wins.get('mindmap').api._loaded(id),kid),'mind map expand '+kid+': '+st.count+' -> '+st2.count);
 ok(st2.count<=150,'node cap respected');
 await p.screenshot({path:OUT+'02-mindmap-terminal.png'});
 // 6. other windows
 for(const a of ['inbox','tasks','notes','grooming','jobs']){
   await p.evaluate(a=>__metis.openWin(a),a);await sleep(3500);
   const t=await p.textContent(`.win[data-key="${a}"] .wbody`);
   ok(!/couldn't load/.test(t)&&!/loading…$/.test(t.trim()),a+' window loaded ('+t.trim().slice(0,90).replace(/\s+/g,' ')+')');
 }
 const jobsT=await p.textContent('.win[data-key="jobs"]');ok(/scheduled jobs/.test(jobsT),'jobs window shows cron status');
 // close notes before screenshot (note bodies may contain mail text)
 await p.evaluate(()=>{const w=__metis.WM.wins.get('notes');if(w)__metis.closeWin(w);});
 await p.evaluate(()=>{const w=__metis.WM.wins.get('inbox');if(w)__metis.closeWin(w);});await sleep(500);
 await p.evaluate(()=>__metis.WM.wins.get('grooming')&&__metis.focusWin(__metis.WM.wins.get('grooming')));
 await p.screenshot({path:OUT+'03-grooming-tasks.png'});
 await p.evaluate(()=>__metis.focusWin(__metis.WM.wins.get('jobs')));await sleep(300);
 await p.screenshot({path:OUT+'04-jobs.png'});
 // 7. item window from the tag
 await p.evaluate(t=>__metis.openWin('item','tag:'+t),topTag);await sleep(2500);
 const it=await p.textContent(`.win[data-key="item:tag:${topTag}"]`);ok(/tagged items/.test(it),'tag item window');
 if(firstId){await p.evaluate(id=>__metis.openWin('item',id),firstId);await sleep(3000);const t=await p.textContent(`.win[data-key="item:${firstId}"]`);ok(!/couldn't load/.test(t),'item window '+firstId.split(':')[0]);}
 // 8. launcher + classic link, themes, layout persistence
 await p.keyboard.press('Escape');await p.click('#startBtn');await sleep(400);
 ok(!!(await p.$('#launcher a.classic[href="/"]')),'launcher has Classic view link');
 await p.fill('#lsearch',topTag.slice(0,4));await sleep(1500);ok((await p.$$('#launcher [data-item]')).length>0,'launcher search returns items');
 await p.screenshot({path:OUT+'05-launcher.png'});
 await p.keyboard.press('Escape');
 await p.evaluate(()=>__metis.setTheme('ember'));await sleep(300);await p.screenshot({path:OUT+'06-ember.png'});await p.evaluate(()=>__metis.setTheme('hub'));
 const before=await p.evaluate(()=>[...__metis.WM.wins.keys()].sort().join(','));await sleep(800);
 await p.reload();await sleep(4500);const after=await p.evaluate(()=>[...__metis.WM.wins.keys()].sort().join(','));ok(before===after,'layout restored after reload');
 // 9. mobile
 const m=await ctx.newPage();await m.setViewportSize({width:390,height:800});await m.goto(BASE+'/desktop');await sleep(4000);
 ok(await m.evaluate(()=>document.body.classList.contains('mobile')),'mobile fallback active');await m.screenshot({path:OUT+'07-mobile.png'});
 const real=errs.filter(e=>!/favicon/.test(e));
 ok(real.length===0,'no console errors ('+real.length+')'+(real.length?': '+real.slice(0,5).join(' || '):''));
 console.log('classic-phase console errors:',classicErr,'| API >=400 responses:',JSON.stringify(apiFail.slice(0,15)));
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);
})().catch(e=>{console.error('CRASH',e);process.exit(2);});
