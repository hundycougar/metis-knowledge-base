// Phase 2 checks on READ-ONLY staging (prod data, DB session forced read-only): 127.0.0.1:8788.
// Never saves anything: the task editor is opened and cancelled, terminal "new" is answered "n".
const {chromium}=require('playwright-core');const fs=require('fs');
const BASE=process.env.BASE||'http://127.0.0.1:8788';const OUT='/workspace/metis-desktop-prod/';
const PW=fs.readFileSync('/workspace/metis-desktop2-build/.stage.password','utf8').trim();
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:940}});const p=await ctx.newPage();
 const errs=[],writes=[],apiFail=[];
 p.on('console',m=>{if(m.type()==='error')errs.push(m.text());});p.on('pageerror',e=>errs.push('pageerror: '+e.message));
 p.on('request',r=>{if(r.method()!=='GET'&&r.url().includes('/api/'))writes.push(r.method()+' '+r.url());});
 p.on('response',r=>{if(r.url().includes('/api/')&&r.status()>=400)apiFail.push(r.status()+' '+r.url().replace(BASE,''));});
 // 1. open-redirect guard on POST /login (no redirects followed)
 for(const [nx,want] of [['/desktop','/desktop'],['https://evil.example/','/'],['//evil.example/x','/'],['/\\evil.example','/'],['/login','/'],['javascript:alert(1)','/'],['/desktop?x=1','/'],['/api/plugins/personal-assistant/tasks','/']]){
   const r=await ctx.request.post(BASE+'/login',{form:{username:'stage',password:PW,next:nx},maxRedirects:0});
   ok(r.status()===303&&r.headers()['location']===want,`login next=${JSON.stringify(nx)} -> ${r.status()} ${r.headers()['location']}`);
 }
 const bad=await ctx.request.post(BASE+'/login',{form:{username:'stage',password:'wrong-'+Date.now(),next:'/desktop'},maxRedirects:0});
 ok(bad.status()===401&&(await bad.text()).includes('name="next" id="metis-next" value="/desktop"'),'failed login keeps next ('+bad.status()+')');
 await ctx.clearCookies();
 // 2. signed-out redirects + login return
 let r=await ctx.request.get(BASE+'/',{headers:{Accept:'text/html'},maxRedirects:0});ok(r.headers()['location']==='/login','/ -> '+r.headers()['location']);
 r=await ctx.request.get(BASE+'/desktop',{headers:{Accept:'text/html'},maxRedirects:0});ok(r.headers()['location']==='/login?next=/desktop','/desktop -> '+r.headers()['location']);
 r=await ctx.request.get(BASE+'/api/plugins/personal-assistant/desktop/weather',{maxRedirects:0});ok(r.status()===401,'weather API signed out -> '+r.status());
 await p.goto(BASE+'/desktop');ok(p.url().endsWith('/login?next=/desktop'),'browser lands on '+p.url().replace(BASE,''));
 await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);ok(new URL(p.url()).pathname==='/desktop','login returns to the desktop');
 await sleep(4000);
 ok(await p.evaluate(()=>localStorage.getItem('metis.view.last'))==='desktop','desktop remembers itself as last view');
 // 3. classic is never force-redirected; its link offers the way back
 await p.goto(BASE+'/');await sleep(2500);ok(new URL(p.url()).pathname==='/','classic / is not redirected');
 const lt=(await p.textContent('#metis-desktop-link')).trim();ok(/Back to desktop/.test(lt),'classic link text: '+lt);
 ok((await p.evaluate(()=>document.body.innerText.length))>200,'classic renders');
 // 4. plain /login with the desktop preference returns to the desktop
 await ctx.clearCookies();await p.goto(BASE+'/login');ok(await p.inputValue('#metis-next')==='/desktop','plain /login prefills next=/desktop from the preference');
 await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);ok(new URL(p.url()).pathname==='/desktop','plain login -> '+new URL(p.url()).pathname);
 await p.evaluate(()=>localStorage.removeItem('metis.desktop.layout.v1'));await p.reload();await sleep(4500);
 // 5. weather
 const w=await p.evaluate(async()=>(await fetch('/api/plugins/personal-assistant/desktop/weather')).json());
 ok(w.available===true&&typeof w.current.temp_f==='number'&&w.location==='Pensacola, FL'&&w.timezone==='America/Chicago','weather API: '+(w.available?w.current.temp_f+'°F '+w.current.summary+' days='+w.days.length:w.reason));
 const w2=await p.evaluate(async()=>(await fetch('/api/plugins/personal-assistant/desktop/weather')).json());ok(w2.cached===true&&w2.fetched_at===w.fetched_at,'weather served from the 30-min cache');
 console.log('  windows:',JSON.stringify(await p.evaluate(()=>[...__metis.WM.wins.keys()])));await p.evaluate(()=>__metis.openWin('today'));await p.waitForSelector('.win[data-key="today"] .hero',{timeout:20000});
 const wx=await p.textContent('.win[data-key="today"] .hero');ok(/Pensacola \d+°F/.test(wx),'Today hero: '+wx.replace(/\s+/g,' ').trim().slice(0,140));
 // 6. jobs schedule
 const J=await p.evaluate(async()=>(await fetch('/api/plugins/personal-assistant/desktop/jobs')).json());
 const sc=J.schedule||{};ok(sc.available&&sc.timezone==='America/Chicago'&&sc.jobs.length>=15,'crontab schedule: '+(sc.available?sc.jobs.length+' jobs':sc.reason));
 const wd=(sc.jobs||[]).find(j=>j.name==='metis-stack-watchdog');ok(wd&&wd.entries[0].describe==='every 10 min (:06)'&&new Date(wd.next_run)-Date.now()<11*60e3&&new Date(wd.next_run)>Date.now(),'watchdog next run '+(wd&&wd.next_run));
 ok(!JSON.stringify(sc).includes('/home/box')&&!JSON.stringify(sc).includes('.sh'),'schedule exposes no command lines');
 await p.evaluate(()=>__metis.openWin('jobs'));await sleep(2500);
 const jt=await p.textContent('.win[data-key="jobs"]');ok(/schedule \(CT\)/.test(jt)&&/next run/.test(jt)&&/every 10 min/.test(jt)&&/daily 06:50/.test(jt),'jobs window shows schedules');
 ok(/suggestions/.test(jt)||!(J.grooming_runs||[]).length,'grooming runs show suggestion counts');
 ok((J.agent_jobs||[]).every(a=>jt.includes(a.kind)),'agent jobs show their kind ('+[...new Set((J.agent_jobs||[]).map(a=>a.kind))].join(',')+')');
 await p.screenshot({path:OUT+'phase2-jobs.png'});
 await p.evaluate(()=>__metis.closeWin(__metis.WM.wins.get('jobs')));
 // 7. mind map grouping at density
 const mm=()=>p.evaluate(()=>__metis.WM.wins.get('mindmap').api._state());
 const topTag=await p.evaluate(()=>TAGLIST[0]);
 await p.evaluate(t=>__metis.WM.wins.get('mindmap').api.onReopen('tag:'+t),topTag);await sleep(3500);
 let st=await mm();let groups=await p.evaluate(()=>__metis.WM.wins.get('mindmap').api._groups());
 ok(groups.length>0,`dense tag #${topTag}: ${st.count} nodes, groups ${groups.map(g=>g.split('|').pop()).join(',')}`);
 const glabel=await p.evaluate(g=>NODES.get(g).label,groups[0]);ok(/^\+\d+ more /.test(glabel),'group label '+glabel);
 const ov0=await p.evaluate(()=>__metis.WM.wins.get('mindmap').api._overlaps());
 await p.evaluate(g=>__metis.WM.wins.get('mindmap').api._click(g),groups[0]);await sleep(1500);
 const st2=await mm();ok(st2.count>st.count,'group expands '+st.count+' -> '+st2.count);
 // grow toward the cap
 for(const id of st2.ids.filter(i=>!i.startsWith('more:')&&i!==st2.center).slice(0,12)){await p.evaluate(id=>__metis.WM.wins.get('mindmap').api._click(id),id);await sleep(1400);}
 const st3=await mm();ok(st3.count<=150,'cap respected at '+st3.count+' nodes');
 const maxLab=await p.evaluate(()=>Math.max(...[...document.querySelectorAll('.win[data-key="mindmap"] text.lab')].map(t=>t.textContent.length)));ok(maxLab<=28,'labels truncated (longest '+maxLab+')');
 const titles=await p.evaluate(()=>document.querySelectorAll('.win[data-key="mindmap"] .node > title').length);console.log('  nodes with full-label tooltips:',titles,'overlaps at first render:',ov0);
 await p.evaluate(()=>__metis.WM.wins.get('mindmap').api.onReopen('tag:'+TAGLIST[0]));await sleep(3000);
 await p.screenshot({path:OUT+'phase2-mindmap-groups.png'});
 // 8. task editor (opened, inspected, cancelled — never saved on read-only staging)
 await p.evaluate(()=>__metis.openWin('tasks'));await sleep(3000);
 const ed=p.locator('.win[data-key="tasks"] [data-edit]').first();ok(await ed.count()>0,'tasks rows have an edit button');
 writes.length=0;await ed.click();await sleep(3000);
 const form=p.locator('.win[data-key^="item:task:"] form.tedit');ok(await form.count()===1,'task editor opens in the item window');
 const vals=await form.evaluate(f=>({title:f.elements.title.value,status:f.elements.status.value,imp:f.elements.imp.value,proj:f.elements.project.options.length,q:f.elements.area.options.length}));
 ok(vals.title.length>0&&vals.status&&vals.proj>1&&vals.q>1,'editor prefilled: '+JSON.stringify({...vals,title:vals.title.length+' chars'}));
 await form.locator('.tpin').click();await form.locator('.tpin').type(topTag.slice(0,Math.min(5,topTag.length)));await sleep(400);
 const optsT=await form.locator('.tpopt').allTextContents();ok(optsT.some(t=>t.includes('#'+topTag)),'tag autocomplete suggests #'+topTag+' ('+optsT.length+' options)');
 await form.locator('.tpin').fill('');await form.locator('.tpin').type('zzqx-new-tag');await sleep(300);
 ok((await form.locator('.tpopt').allTextContents()).some(t=>/Create new tag/.test(t)),'unknown tag needs explicit "Create new tag"');
 await form.locator('.tpin').fill('');
 await form.locator('[name=title]').fill(vals.title+' (edited)');await form.locator('[data-act="save"]').click();await sleep(300);
 ok(/save 1 change/.test(await form.locator('[data-act="save"]').textContent()),'save asks to confirm (1 change)');
 await p.screenshot({path:OUT+'phase2-task-edit.png'});
 await form.locator('[data-act="cancel"]').click();await sleep(1500);
 ok(writes.length===0,'no writes from the editor on read-only staging ('+writes.length+')');
 // 9. inbox discard buttons (not clicked here)
 const pr=await p.evaluate(async()=>(await fetch('/api/plugins/personal-assistant/proposals')).json());
 await p.evaluate(()=>__metis.openWin('inbox'));await sleep(3000);
 const nd=await p.locator('.win[data-key="inbox"] [data-act="discard"]').count();ok(nd===(pr.proposals||[]).length,'every proposal has a discard button ('+nd+')');
 ok(!/handled in the classic Review page/.test(await p.textContent('.win[data-key="inbox"]')),'no "use classic" note for discard');
 await p.evaluate(()=>__metis.closeWin(__metis.WM.wins.get('inbox')));
 // 10. terminal new task: asks, "n" cancels, nothing written
 const term='.win[data-key="terminal"]';
 const run=async c=>{await p.evaluate(()=>__metis.focusWin(__metis.WM.wins.get('terminal')));await sleep(150);await p.click(term+' .term',{position:{x:30,y:30}});await p.keyboard.type(c);await p.keyboard.press('Enter');
   for(let i=0;i<60;i++){await sleep(250);if(!(await p.$(term+' .ol.pending')))break;}
   return p.evaluate(s=>{const o=[...document.querySelectorAll(s+' .out .ol')];let i=-1;o.forEach((x,k)=>{if(x.querySelector('.cmdl'))i=k;});return o.slice(i+1).map(x=>x.textContent).join('\n');},term);};
 writes.length=0;
 let o=await run('new task desktop RO probe');ok(/type y to confirm/.test(o),'new task asks: '+o.slice(0,90));
 o=await run('n');ok(/cancelled/.test(o)&&writes.length===0,'n cancels, no write');
 o=await run('new note');ok(/usage/.test(o),'new without kind -> usage');
 o=await run('help');ok(/new task <title>/.test(o),'help lists new task');
 await p.screenshot({path:OUT+'phase2-desktop-today.png'});
 const real=errs.filter(e=>!/favicon/.test(e));ok(real.length===0,'no console errors'+(real.length?': '+real.slice(0,4).join(' | '):''));
 console.log('API >=400:',JSON.stringify(apiFail.slice(0,10)));
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);
})().catch(e=>{console.error('CRASH',e);process.exit(2);});
