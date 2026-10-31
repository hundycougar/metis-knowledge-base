
/* ================= background jobs indicator (real status from /desktop/jobs) ================= */
let JOBS=null;
async function refreshJobs(){
  try{JOBS=await get('/desktop/jobs');}catch(e){JOBS={error:e.message};}
  updateJobInd();emit('jobs');return JOBS;
}
function jobSummary(){
  if(!JOBS||JOBS.error||!JOBS.cron||!JOBS.cron.available)return null;
  const js=JOBS.cron.jobs.filter(j=>j.runs!==0);
  return{n:js.length,fail:js.filter(j=>j.last_rc!==0).length,late:js.filter(j=>j.stale).length,
    last:js.map(j=>j.last_start).sort().pop()};
}
function updateJobInd(){
  const s=jobSummary(),el=$('#jobInd');
  if(!s){el.innerHTML=`<span class="dot idle"></span><span class="lbl">jobs ${JOBS&&JOBS.error?'unavailable':'…'}</span>`;el.title='Background jobs';return;}
  const bad=s.fail+s.late;
  el.innerHTML=`<span class="dot${s.fail?' bad':s.late?' warn':''}"></span><span class="lbl">${s.n} jobs · ${bad?(s.fail?s.fail+' failing':'')+(s.fail&&s.late?' · ':'')+(s.late?s.late+' late':''):'ok'}</span>`;
  el.title=`Background jobs: ${s.n} cron jobs, last run ${ago(s.last)} — click for details`;
}
$('#jobInd').onclick=()=>openWin('jobs');
setInterval(()=>{if(!document.hidden&&!authLost)refreshJobs();},120000);
setInterval(()=>{if(!document.hidden&&!authLost){invalidate('counts');loadCounts().catch(()=>{});}},90000);
