/* ================= phase 3: note editor =================
   Saves through the classic Knowledge page's endpoints only: PATCH /note/{id} {title?, content_markdown?}
   and PUT /note/{id}/tags {tags} (harness ops update_note / set_note_tags -> KnowledgeService, audited as
   HERMES/dashboard). Only changed fields are sent, after a confirm step that shows the changes. Before
   writing, the note's version (entities.updated_at) is re-read from GET /desktop/note/{id}/version; if it
   moved since the editor opened, nothing is written and the editor offers copy + reload. No deletes. */
const put=(p,b)=>send('PUT',p,b);
const nlNorm=s=>String(s==null?'':s).replace(/\r\n?/g,'\n');
const NOTE_DRAFT='metis.desktop.notedraft.';
const draftGet=id=>{try{return JSON.parse(localStorage.getItem(NOTE_DRAFT+id)||'null');}catch(e){return null;}};
const draftPut=(id,d)=>{try{localStorage.setItem(NOTE_DRAFT+id,JSON.stringify(d));}catch(e){}};
const draftDrop=id=>{try{localStorage.removeItem(NOTE_DRAFT+id);}catch(e){}};
function lineDiff(a,b){ // line diff for the confirm view (LCS on the changed middle; counts-only beyond ~600x600)
  const A=a.split('\n'),B=b.split('\n');let p=0;
  while(p<A.length&&p<B.length&&A[p]===B[p])p++;
  let s=0;while(s<A.length-p&&s<B.length-p&&A[A.length-1-s]===B[B.length-1-s])s++;
  const a2=A.slice(p,A.length-s),b2=B.slice(p,B.length-s),n=a2.length,m=b2.length,ops=[];
  if(n*m<=360000){
    const W=m+1,L=new Uint16Array((n+1)*W);
    for(let i=n-1;i>=0;i--)for(let j=m-1;j>=0;j--)L[i*W+j]=a2[i]===b2[j]?L[(i+1)*W+j+1]+1:Math.max(L[(i+1)*W+j],L[i*W+j+1]);
    let i=0,j=0;while(i<n||j<m){
      if(i<n&&j<m&&a2[i]===b2[j]){ops.push([' ',a2[i],p+i+1]);i++;j++;}
      else if(j<m&&(i>=n||L[i*W+j+1]>=L[(i+1)*W+j])){ops.push(['+',b2[j],p+j+1]);j++;}
      else{ops.push(['-',a2[i],p+i+1]);i++;}}
  }else{a2.forEach((l,i)=>ops.push(['-',l,p+i+1]));b2.forEach((l,j)=>ops.push(['+',l,p+j+1]));}
  return{ops,added:ops.filter(o=>o[0]==='+').length,removed:ops.filter(o=>o[0]==='-').length};
}
function diffHTML(d,max=80){
  const rows=d.ops.filter(o=>o[0]!==' ');
  return `<pre class="ndiff">${rows.slice(0,max).map(o=>`<span class="${o[0]==='+'?'dadd':'ddel'}">${o[0]} ${esc(String(o[2]).padStart(4))}  ${esc(o[1].length>220?o[1].slice(0,219)+'…':o[1])||' '}</span>`).join('\n')}${rows.length>max?`\n<span class="faint">… ${rows.length-max} more changed lines</span>`:''}</pre>`;
}
async function noteEditor(root,uuid,{onDone,onDirty}={},ctl={}){
  root.innerHTML=loadingHTML;
  const [snap]=await Promise.all([get('/desktop/note/'+uuid),loadTags().catch(()=>[])]);const n=snap.note;
  // o = the saved version this editor is editing against (moves forward after a successful save)
  const o={title:n.title||'',content:nlNorm(n.content_markdown),tags:(n.tags||[]).map(t=>String(t).toLowerCase()).sort(),updated_at:n.updated_at};
  let mode=localStorage.getItem('metis.desktop.notemode')||'write',busy=false,dead=false,lastDirty=false;
  root.innerHTML=`<form class="nedit" autocomplete="off" novalidate>
    <div class="meta">${badge('note')}<span class="faint">editing · ${esc(n.document_type||'NOTE')} · ${esc(shortId('note:'+uuid))} · saved ${esc(fmtWhen(o.updated_at))}</span><span class="ndirty" hidden>● unsaved</span></div>
    <div class="nbanner" hidden></div>
    <label>Title<input class="in" name="title" required></label>
    <div class="nbar"><span class="seg" role="tablist" aria-label="Editor mode">${['write','split','preview'].map(m=>`<button type="button" class="btn" data-mode="${m}" role="tab">${m}</button>`).join('')}</span><span class="faint ncount"></span></div>
    <div class="npanes"><textarea class="in nbody" name="content" spellcheck="true" aria-label="Note content (Markdown)"></textarea><div class="doc npre" aria-label="Preview"></div></div>
    <label>Tags<span class="tpslot"></span></label>
    <div class="faint nmeta">type <b>${esc(n.document_type||'NOTE')}</b> (not editable here: the notes API only edits title, text and tags)</div>
    <div class="faint nmsg" role="status" style="font-size:12px;min-height:16px"></div>
    <div class="acts"><button class="btn pri" type="submit" data-act="review">review &amp; save…</button><button class="btn ghost" type="button" data-act="cancel">cancel</button></div>
    <div class="nconfirm" hidden></div></form>`;
  const f=$('form',root),ti=f.elements.title,ta=f.elements.content,pre=$('.npre',f),msg=$('.nmsg',f),ban=$('.nbanner',f),cf=$('.nconfirm',f),cnt=$('.ncount',f);
  ti.value=o.title;ta.value=o.content;
  let tp=tagPicker(o.tags);$('.tpslot',f).appendChild(tp.el);
  const diff=(final)=>{const out={};const t=ti.value.trim();if(t!==o.title)out.title=t;
    const c=nlNorm(ta.value);if(c!==o.content)out.content_markdown=c;
    const tg=(final?tp.value():tp.peek()).slice().sort();if(tg.join('\n')!==o.tags.join('\n'))out.tags=tg;return out;};
  const dirty=()=>!dead&&(Object.keys(diff(false)).length>0||tp.pending());
  const keepDraft=()=>{const d=diff(false);if(Object.keys(d).length)draftPut(uuid,{base_updated_at:o.updated_at,title:ti.value,content:nlNorm(ta.value),tags:tp.peek(),saved_at:new Date().toISOString()});else draftDrop(uuid);};
  let dt=0,pt=0;
  const changed=()=>{const d=dirty();$('.ndirty',f).hidden=!d;if(d!==lastDirty){lastDirty=d;onDirty&&onDirty(d);}clearTimeout(dt);dt=setTimeout(keepDraft,400);
    cnt.textContent=nlNorm(ta.value).split('\n').length+' lines · '+ta.value.length.toLocaleString()+' chars';
    if(mode!=='write'){clearTimeout(pt);pt=setTimeout(()=>{pre.innerHTML=md(ta.value)||'<p class="faint">nothing to preview</p>';},150);}};
  const setMode=m=>{mode=m;try{localStorage.setItem('metis.desktop.notemode',m);}catch(e){}f.dataset.mode=m;
    f.querySelectorAll('[data-mode]').forEach(b=>{b.classList.toggle('on',b.dataset.mode===m);b.setAttribute('aria-selected',b.dataset.mode===m);});
    if(m!=='write')pre.innerHTML=md(ta.value)||'<p class="faint">nothing to preview</p>';};
  setMode(mode);
  f.addEventListener('input',changed);
  new MutationObserver(changed).observe($('.tpbox',f),{childList:true}); // tag chips added/removed
  const closeConfirm=()=>{cf.hidden=true;cf.innerHTML='';f.classList.remove('confirming');};
  // a draft left behind by a reload / sign-out
  const dr=draftGet(uuid);
  if(dr&&(dr.title!==o.title||dr.content!==o.content||(dr.tags||[]).slice().sort().join('\n')!==o.tags.join('\n'))){
    const stale=dr.base_updated_at!==o.updated_at;ban.hidden=false;
    ban.innerHTML=`<b>Unsaved draft</b> from ${esc(fmtWhen(dr.saved_at))} found for this note.${stale?' <span class="warn">The note has changed since that draft was started, so saving it will be refused as a conflict — copy what you need.</span>':''}
      <span class="acts"><button type="button" class="btn" data-act="restore">restore draft</button><button type="button" class="btn ghost" data-act="dropdraft">discard draft</button></span>`;
  }else if(dr)draftDrop(uuid);
  const conflict=v=>{cf.hidden=false;f.classList.add('confirming');
    cf.innerHTML=`<div class="ncbox nconflict" role="alertdialog" aria-label="Conflict"><h3>⚠ Not saved: this note changed since you opened it</h3>
      <p class="muted">You were editing the version saved ${esc(fmtWhen(o.updated_at))}. It was changed ${esc(fmtWhen(v.updated_at))}${v.title!==o.title?` (title now “${esc(trunc(v.title,80))}”)`:''}. Your edits were <b>not</b> written, so nothing was overwritten.</p>
      <p class="muted">Copy your text, then reload the latest version and re-apply your changes.</p>
      <div class="acts"><button type="button" class="btn" data-act="copy">copy my text</button><button type="button" class="btn pri" data-act="reload">reload latest (discard my edits)</button><button type="button" class="btn ghost" data-act="back">back to editing</button></div></div>`;};
  const review=()=>{
    if(busy)return;const d=diff(true);changed();
    if(!ti.value.trim()&&o.title){msg.textContent='A note needs a title (clearing it is not allowed here).';ti.focus();return;}
    if(!nlNorm(ta.value).trim()){msg.textContent='A note needs content (the API rejects an empty note).';ta.focus();return;}
    const keys=Object.keys(d);if(!keys.length){msg.textContent='nothing changed';return;}
    msg.textContent='';const rows=[];
    if('title' in d)rows.push(`<div class="ncrow"><b>Title</b><div><span class="ddel">${esc(o.title)||'<i>(none)</i>'}</span> → <span class="dadd">${esc(d.title)}</span></div></div>`);
    if('content_markdown' in d){const ld=lineDiff(o.content,d.content_markdown);
      rows.push(`<div class="ncrow"><b>Text</b><div>+${ld.added} / −${ld.removed} lines · ${o.content.length.toLocaleString()} → ${d.content_markdown.length.toLocaleString()} chars${diffHTML(ld)}</div></div>`);}
    if('tags' in d){const add=d.tags.filter(t=>!o.tags.includes(t)),rem=o.tags.filter(t=>!d.tags.includes(t));
      rows.push(`<div class="ncrow"><b>Tags</b><div>${add.map(t=>`<span class="chip dadd">+ #${esc(t)}</span>`).join(' ')} ${rem.map(t=>`<span class="chip ddel">− #${esc(t)}</span>`).join(' ')}</div></div>`);}
    cf.hidden=false;f.classList.add('confirming');
    cf.innerHTML=`<div class="ncbox" role="dialog" aria-label="Confirm changes"><h3>Save ${keys.length} change${keys.length>1?'s':''} to “${esc(trunc(o.title,70))}”?</h3>${rows.join('')}
      <p class="faint" style="font-size:11.5px">Only the fields above are sent (${'title' in d||'content_markdown' in d?'PATCH /note':''}${('title' in d||'content_markdown' in d)&&'tags' in d?' + ':''}${'tags' in d?'PUT /note/…/tags':''}). The save is refused if the note changed since ${esc(fmtWhen(o.updated_at))}.${'content_markdown' in d?' Edited text is re-chunked; the embedder re-indexes it for semantic search within a few minutes.':''}</p>
      <div class="acts"><button type="button" class="btn pri" data-act="confirm">confirm save</button><button type="button" class="btn ghost" data-act="back">back to editing</button></div></div>`;
    cf.scrollIntoView({block:'nearest'});cf.firstElementChild.scrollIntoView({block:'start'});$('[data-act="confirm"]',cf).focus({preventScroll:true});
    cf._diff=d;};
  const save=async d=>{busy=true;const b=$('[data-act="confirm"]',cf);if(b){b.disabled=true;b.textContent='saving…';}
    let textSaved=false;
    try{
      const v=(await get('/desktop/note/'+uuid+'/version')).version;
      if(v.updated_at!==o.updated_at){busy=false;conflict(v);return;}
      if('title' in d||'content_markdown' in d){const body={};if('title' in d)body.title=d.title;if('content_markdown' in d)body.content_markdown=d.content_markdown;
        await patch('/note/'+uuid,body);textSaved=true;if('title' in d)o.title=d.title;if('content_markdown' in d)o.content=d.content_markdown;}
      if('tags' in d){await put('/note/'+uuid+'/tags',{tags:d.tags});o.tags=d.tags.slice();}
      draftDrop(uuid);dead=true;onDirty&&onDirty(false);remember('note:'+uuid,'note',o.title);
      invalidate('notes','graph:','tags','counts','ent:');if('tags' in d)loadTags().catch(()=>{});emit('notes-changed',{id:uuid});
      toast('✓ note saved: '+trunc(o.title,60));busy=false;onDone&&onDone(true);
    }catch(err){busy=false;
      if(textSaved){ // title/text went in, tags did not: move the baseline so a retry only sends the tags
        try{o.updated_at=(await get('/desktop/note/'+uuid+'/version')).version.updated_at;}catch(e){}
        closeConfirm();msg.innerHTML=`<span class="warn">Title/text saved, but the tags were not: ${esc(err.message)}. Review &amp; save again to retry the tags.</span>`;changed();return;}
      if(b){b.disabled=false;b.textContent='confirm save';}
      const e=$('.ncerr',cf)||cf.firstElementChild.appendChild(h('<p class="ncerr warn"></p>'));e.textContent='Save failed, nothing changed: '+err.message;}};
  const reload=async()=>{dead=true;draftDrop(uuid);onDirty&&onDirty(false);try{await noteEditor(root,uuid,{onDone,onDirty},ctl);}catch(e){root.innerHTML=errHTML(e,true);}};
  f.addEventListener('click',async ev=>{const b=ev.target.closest('[data-act],[data-mode]');if(!b)return;
    if(b.dataset.mode){setMode(b.dataset.mode);return;}
    const a=b.dataset.act;
    if(a==='cancel'){if(dirty()&&!confirm('Discard your unsaved edits to this note?'))return;dead=true;draftDrop(uuid);onDirty&&onDirty(false);onDone&&onDone(false);}
    else if(a==='back')closeConfirm();
    else if(a==='confirm'){if(cf._diff)save(cf._diff);}
    else if(a==='copy'){const t=ti.value+'\n\n'+ta.value;try{await navigator.clipboard.writeText(t);toast('copied your title + text');}catch(e){ta.focus();ta.select();toast('select-all done — press Ctrl+C to copy','err');}}
    else if(a==='reload'){if(confirm('Reload the latest version? Your unsaved edits in this editor will be discarded.'))reload();}
    else if(a==='restore'){const d=draftGet(uuid);if(d){ti.value=d.title||'';ta.value=d.content||'';const old=tp.el;tp=tagPicker(d.tags||[]);old.replaceWith(tp.el);new MutationObserver(changed).observe($('.tpbox',f),{childList:true});o.updated_at=d.base_updated_at||o.updated_at;}ban.hidden=true;changed();}
    else if(a==='dropdraft'){draftDrop(uuid);ban.hidden=true;}
  });
  f.addEventListener('submit',ev=>{ev.preventDefault();review();});
  f.addEventListener('keydown',ev=>{if((ev.ctrlKey||ev.metaKey)&&ev.key.toLowerCase()==='s'){ev.preventDefault();if(!cf.hidden&&cf._diff&&!$('.nconflict',cf))save(cf._diff);else review();}
    else if(ev.key==='Escape'&&!cf.hidden){ev.stopPropagation();closeConfirm();}});
  changed();ta.focus();ta.setSelectionRange(0,0);ta.scrollTop=0;
  return Object.assign(ctl,{dirty,destroy:()=>{if(!dead){dead=true;clearTimeout(dt);draftDrop(uuid);}},flush:()=>{if(!dead){clearTimeout(dt);keepDraft();}}});
}
function anyDirty(){return [...WM.wins.values()].filter(w=>w.api&&w.api.dirty&&w.api.dirty());}
window.addEventListener('beforeunload',e=>{const d=anyDirty();if(d.length){d.forEach(w=>w.api.flush&&w.api.flush());e.preventDefault();e.returnValue='';}});
