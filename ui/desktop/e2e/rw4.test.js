// Phase 3 note-editor write tests: ONLY against the scratch-DB staging container (127.0.0.1:8789 -> assistant_groomtest).
const {chromium}=require('playwright-core');const fs=require('fs');const {execSync}=require('child_process');
const BASE='http://127.0.0.1:8789';const PW=fs.readFileSync('/workspace/metis-desktop3-build/.stage.password','utf8').trim();
const SHOT='/workspace/metis-desktop-prod/';
let fails=0;const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails++;};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const q=sql=>execSync(`ssh metis /home/box/metis/grooming-20261030/tq.sh assistant_groomtest`,{input:sql}).toString().trim();
(async()=>{
 if(!q('select current_database();').includes('assistant_groomtest'))throw new Error('not the scratch DB');
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
 const ctx=await b.newContext({viewport:{width:1500,height:940}});const p=await ctx.newPage();const errs=[],writes=[],reads=[];const dialogs=[];
 let dialogAnswer=true;p.on('dialog',async d=>{dialogs.push(d.type()+': '+d.message());await (dialogAnswer?d.accept():d.dismiss());});
 p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error'&&!/status of 40[49]/.test(m.text()))errs.push(m.text());});
 const strip=u=>u.replace(BASE+'/api/plugins/personal-assistant','');
 p.on('request',r=>{if(!r.url().includes('/api/'))return;if(r.method()!=='GET')writes.push(r.method()+' '+strip(r.url())+' '+(r.postData()||''));else reads.push(strip(r.url()));});
 await p.goto(BASE+'/login?next=/desktop');await p.fill('input[name=username]','stage');await p.fill('input[name=password]',PW);
 await Promise.all([p.waitForNavigation(),p.click('form button')]);ok(p.url().endsWith('/desktop'),'login lands on /desktop');await sleep(3000);
 const api=(m,path,body)=>p.evaluate(async([m,path,body])=>{const r=await fetch('/api/plugins/personal-assistant'+path,{method:m,credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});let j=null;try{j=await r.json();}catch(e){}return {s:r.status,j};},[m,path,body]);
 const st=Date.now(),T0='[desktop-test] note edit '+st;
 const body0=`# ${T0}\n\nfirst line\nsecond line ${st}\nthird line\n\n- item one\n- item two\n`;
 const c=await api('POST','/notes',{title:T0,content_markdown:body0,tags:['desktop-test']});const nid=c.j&&c.j.id;ok(c.s<300&&nid,'scratch note created '+nid);
 const dbNote=()=>q(`select k.title||'|'||md5(k.content_markdown)||'|'||coalesce((select string_agg(g.name,',' order by g.name) from entity_tags et join tags g on g.id=et.tag_id where et.entity_id=k.id),'') from knowledge_documents k where k.id='${nid}';`);
 const md5=s=>require('crypto').createHash('md5').update(s).digest('hex');
 // ---- open from the Notes window, edit in place
 await p.evaluate(()=>__metis.openWin('notes'));await sleep(1500);const NW='.win[data-key="notes"]';
 await p.evaluate(()=>{const w=__metis.WM.wins.get('notes');__metis.toggleMax(w);});await sleep(500);
 await p.fill(NW+' .list input','note edit '+st);await sleep(300);
 let li=p.locator(NW+' .li',{hasText:T0});if(!(await li.count())){await p.evaluate(()=>{});} // list is cached 60s; fall back to search
 if(!(await li.count())){await p.press(NW+' .list input','Enter');await sleep(2500);li=p.locator(NW+' .li',{hasText:T0});}
 ok(await li.count()>=1,'note listed in Notes window');await li.first().click();await sleep(2000);
 const eb=p.locator(NW+' [data-editnote]');ok(await eb.count()===1,'✎ edit note button in the reading pane');
 reads.length=0;writes.length=0;await eb.click();await p.waitForSelector(NW+' form.nedit');await sleep(500);
 ok(reads.some(r=>r.startsWith('/desktop/note/'+nid)),'editor loads GET /desktop/note/{id}');ok(writes.length===0,'opening the editor writes nothing');
 const ta=NW+' textarea.nbody';ok(md5(await p.inputValue(ta))===md5(body0),'editor holds the full note text');
 ok(await p.inputValue(NW+' input[name=title]')===T0,'title field filled');
 // preview modes
 await p.click(NW+' [data-mode="split"]');await sleep(300);ok(await p.locator(NW+' .npre h1').count()===1,'split mode renders markdown preview');
 // edit title, body, tags
 const T1='[desktop-test] note edited '+st;await p.fill(NW+' input[name=title]',T1);
 const body1=body0.replace('second line '+st,'second line CHANGED '+st)+'added line\n';await p.fill(ta,body1);
 await p.fill(NW+' .tpin','desktop-test-note-'+st);await sleep(400);const cr=p.locator(NW+' .tpopt',{hasText:'Create new tag'});ok(await cr.count()===1,'tag picker offers create');await cr.click();await sleep(300);
 ok(await p.locator(NW+' .ndirty').isVisible(),'unsaved marker shown');ok(await p.locator(NW+'.dirty').count()===1,'window title marked dirty');
 await sleep(600);await p.screenshot({path:SHOT+'phase3-editor.png'});
 writes.length=0;await p.click(NW+' [data-act="review"]');await sleep(400);
 ok(await p.locator(NW+' .nconfirm:not([hidden]) .ncbox').count()===1,'confirm dialog shown');ok(writes.length===0,'review alone writes nothing');
 const ctext=await p.locator(NW+' .ncbox').innerText();ok(/Save 3 changes/.test(ctext),'confirm names 3 changes');
 ok(ctext.includes('CHANGED')&&/\+2 \/ −1 lines/.test(ctext),'confirm shows line diff: '+(ctext.match(/\+\d+ \/ −\d+ lines/)||[''])[0]);ok(ctext.includes('#desktop-test-note-'+st),'confirm shows added tag');
 await p.screenshot({path:SHOT+'phase3-confirm.png'});
 reads.length=0;await p.click(NW+' [data-act="confirm"]');await sleep(3000);
 ok(reads.some(r=>r==='/desktop/note/'+nid+'/version'),'version re-checked before writing');
 const pw=writes.filter(w=>w.startsWith('PATCH'));ok(pw.length===1&&pw[0].startsWith('PATCH /note/'+nid),'one PATCH /note/{id}: '+JSON.stringify(pw.map(w=>w.slice(0,60))));
 const pb=pw[0]?JSON.parse(pw[0].slice(pw[0].indexOf('{'))):{};ok(JSON.stringify(Object.keys(pb).sort())==='["content_markdown","title"]','PATCH sends title+content only');
 const tw=writes.filter(w=>w.startsWith('PUT'));ok(tw.length===1&&tw[0].includes('/note/'+nid+'/tags')&&tw[0].includes('desktop-test-note-'+st),'PUT /note/{id}/tags with new tag set');
 ok(writes.length===2,'exactly 2 writes: '+writes.length);
 ok(dbNote()===`${T1}|${md5(body1)}|desktop-test,desktop-test-note-${st}`,'DB updated: '+dbNote());
 const aud=q(`select string_agg(action||'/'||actor_type||'/'||actor_id,',' order by created_at) from audit_events where entity_id='${nid}';`);console.log('  audit:',aud);
 ok(/knowledge_document\.updated\/HERMES\/dashboard/.test(aud)&&/entity\.tags_set\/HERMES\/dashboard/.test(aud),'audit events with HERMES/dashboard actor');
 ok(!(await p.locator(NW+' form.nedit').count())&&/added line/.test(await p.locator(NW+' .view .doc').innerText()),'viewer re-rendered with saved note');
 ok(await p.locator(NW+'.dirty').count()===0,'dirty marker cleared');
 // ---- body-only and tags-only edits send only that
 await p.click(NW+' [data-editnote]');await p.waitForSelector(NW+' form.nedit');writes.length=0;
 const body2=body1+'body only\n';await p.fill(ta,body2);await p.click(NW+' [data-act="review"]');await sleep(300);await p.click(NW+' [data-act="confirm"]');await sleep(2500);
 ok(writes.length===1&&/^PATCH \/note\/\S+ \{"content_markdown":/.test(writes[0])&&!writes[0].includes('"title"'),'body-only edit: one PATCH with content only');
 await p.click(NW+' [data-editnote]');await p.waitForSelector(NW+' form.nedit');writes.length=0;
 await p.click(NW+` .tpchip:has-text("desktop-test-note-${st}") .tpx`);await sleep(200);await p.click(NW+' [data-act="review"]');await sleep(300);
 ok(/tags/i.test(await p.locator(NW+' .ncbox').innerText()),'tags-only confirm');await p.click(NW+' [data-act="confirm"]');await sleep(2500);
 ok(writes.length===1&&writes[0].startsWith('PUT /note/'+nid+'/tags')&&!writes[0].includes('desktop-test-note-'),'tags-only edit: one PUT, no PATCH');
 ok(dbNote()===`${T1}|${md5(body2)}|desktop-test`,'DB after body/tags-only edits');
 // ---- validation: empty body never sent
 await p.click(NW+' [data-editnote]');await p.waitForSelector(NW+' form.nedit');writes.length=0;await p.fill(ta,'   ');await p.click(NW+' [data-act="review"]');await sleep(300);
 ok(/needs content/.test(await p.locator(NW+' .nmsg').innerText())&&writes.length===0,'empty body blocked client-side');
 // nothing changed -> no write
 await p.fill(ta,body2);await p.click(NW+' [data-act="review"]');await sleep(200);ok(/nothing changed/.test(await p.locator(NW+' .nmsg').innerText()),'no-op review says nothing changed');
 // ---- unsaved guard: switching notes in the Notes window
 await p.fill(ta,body2+'unsaved\n');const other=p.locator(NW+' .li').filter({hasNotText:'note edited '+st}).first();
 await p.fill(NW+' .list input','');await sleep(300);dialogAnswer=false;dialogs.length=0;
 await p.locator(NW+' .li').filter({hasNotText:st}).first().click();await sleep(500);
 ok(dialogs.length===1&&/unsaved edits/.test(dialogs[0]),'switching note asks first: '+dialogs[0]);ok(await p.locator(NW+' form.nedit').count()===1,'editor kept after dismiss');
 // ---- unsaved guard: closing the window
 dialogs.length=0;await p.click(NW+' .tbtn.x');await sleep(400);
 ok(dialogs.length===1&&/unsaved edits/.test(dialogs[0]),'close asks first: '+dialogs[0]);ok(await p.locator(NW).count()===1,'window stays open after dismiss');
 await p.screenshot({path:SHOT+'phase3-unsaved.png'});
 // ---- draft survives a reload (beforeunload) and can be restored
 const draftKey='metis.desktop.notedraft.'+nid;await sleep(600);
 ok(await p.evaluate(k=>!!localStorage.getItem(k),draftKey),'local draft kept while dirty');
 dialogAnswer=true;dialogs.length=0;await p.close({runBeforeUnload:true});await sleep(1000);
 ok(dialogs.some(d=>d.startsWith('beforeunload')),'leaving the page with unsaved edits triggers beforeunload: '+JSON.stringify(dialogs));
 const p2=await ctx.newPage();p2.on('dialog',async d=>{dialogs.push(d.type()+': '+d.message());await (dialogAnswer?d.accept():d.dismiss());});
 p2.on('pageerror',e=>errs.push(e.message));p2.on('request',r=>{if(!r.url().includes('/api/'))return;if(r.method()!=='GET')writes.push(r.method()+' '+strip(r.url())+' '+(r.postData()||''));else reads.push(strip(r.url()));});
 await p2.goto(BASE+'/desktop');await sleep(3000);
 await p2.evaluate(id=>{__metis.NODES.set('note:'+id,{id:'note:'+id,type:'note',label:'scratch'});__metis.openWin('item','note:'+id);},nid);await sleep(2500);
 const IW=`.win[data-key="item:note:${nid}"]`;ok(/unsaved draft/.test(await p2.locator(IW+' [data-editnote]').innerText()),'viewer flags the unsaved draft');
 await p2.click(IW+' [data-editnote]');await p2.waitForSelector(IW+' form.nedit');
 ok(await p2.locator(IW+' .nbanner:not([hidden])').count()===1,'draft banner offered');await p2.click(IW+' [data-act="restore"]');await sleep(300);
 ok((await p2.inputValue(IW+' textarea.nbody')).endsWith('unsaved\n'),'draft restored into editor');
 // ---- conflict: the note changes elsewhere while this editor is open -> refuse, offer reload
 const api2=(m,path,body)=>p2.evaluate(async([m,path,body])=>{const r=await fetch('/api/plugins/personal-assistant'+path,{method:m,credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});return r.status;},[m,path,body]);
 const ext=body2+'changed by someone else\n';ok(await api2('PATCH','/note/'+nid,{content_markdown:ext})<300,'external edit (simulating another client)');
 writes.length=0;await p2.click(IW+' [data-act="review"]');await sleep(300);await p2.click(IW+' [data-act="confirm"]');await sleep(1500);
 ok(await p2.locator(IW+' .nconflict').count()===1,'conflict dialog shown');ok(writes.length===0,'conflict: nothing written');
 ok(dbNote()===`${T1}|${md5(ext)}|desktop-test`,'DB keeps the external edit (no overwrite)');
 await p2.screenshot({path:SHOT+'phase3-conflict.png'});
 await p2.click(IW+' [data-act="reload"]');await sleep(2000);
 ok((await p2.inputValue(IW+' textarea.nbody')).endsWith('changed by someone else\n'),'reload shows the latest version');ok(await p2.locator(IW+' .nconflict').count()===0,'conflict cleared after reload');
 ok(await p2.evaluate(k=>!localStorage.getItem(k),draftKey),'draft dropped after reload');
 // after reload, a save works again
 writes.length=0;await p2.fill(IW+' input[name=title]',T1+' v2');await p2.click(IW+' [data-act="review"]');await sleep(300);await p2.click(IW+' [data-act="confirm"]');await sleep(2500);
 ok(writes.length===1&&writes[0].includes('"title":"'+T1+' v2"')&&!writes[0].includes('content_markdown'),'title-only save after reload');
 ok(dbNote()===`${T1} v2|${md5(ext)}|desktop-test`,'DB final state');
 // cancel with no changes closes without prompting; close with no edits doesn't prompt
 dialogs.length=0;await p2.click(IW+' [data-editnote]');await p2.waitForSelector(IW+' form.nedit');await p2.click(IW+' [data-act="cancel"]');await sleep(500);
 ok(dialogs.length===0&&await p2.locator(IW+' form.nedit').count()===0,'cancel without edits: no prompt');
 await p2.click(IW+' .tbtn.x');await sleep(400);ok(dialogs.length===0&&await p2.locator(IW).count()===0,'clean window closes without prompt');
 ok(errs.length===0,'no console errors '+errs.join('|'));
 await b.close();console.log(fails?`${fails} FAILED`:'ALL PASS');process.exit(fails?1:0);
})().catch(e=>{console.error('CRASH',e);process.exit(2);});
