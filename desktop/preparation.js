// One message per upload. The Python teacher owns progress even when a WebView is hidden.
function preparationCard(p){
 const summary=[p.added.length+' 份课件',p.pages+' 页',c.exam?c.exam.slice(5,10)+' 考试':''].filter(Boolean).join('　·　')
 const skipped=p.notes.length?`<details class="prepSkipped"><summary>${p.notes.length} 份课件未加入</summary>${p.notes.map(t=>`<small>${esc(t)}</small>`).join('')}</details>`:''
 if(p.phase==='running')return `<section id="preparationCard" class="teachingPlan" role="status" aria-live="polite">
  <div class="planHeading"><i class="planSpinner" aria-hidden="true"></i><strong>正在制定教学计划…</strong></div>
  <small>${esc(summary)}</small>
  <div class="currentStep">${esc(p.step==='正在制定教学计划'?'正在整理课件':p.step)}</div>
  <div class="planFoot"><small>可以先去其他对话，完成后回来查看。</small>${btn('停止','stopTeachingPlan()','','pill')}</div>${skipped}
 </section>`
 const proposed=S.proposal,rows=(proposed?.plan||S.plan).filter(t=>t.k===k)
 const minutes=rows.reduce((total,t)=>total+t.minutes,0),days=new Set(rows.map(t=>t.start.slice(0,10)))
 const gap=proposed?.gaps?.[k]||0, first=rows[0]
 const timing=first?(first.start.startsWith(S.today)?'今天':first.start.slice(5,10))+' '+first.start.slice(11,16):''
 const meta=[c.outline?.topics?c.outline.topics+(c.outline.mode==='wiki'?' 个知识点':' 条本地候选'):'',days.size?days.size+' 天':'',minutes?minutes+' 分钟':''].filter(Boolean)
 const canRetry=['failed','stopped'].includes(p.phase)&&S.model&&!S.sample
 const heading=proposed&&first?'教学计划已制定':proposed&&gap?'需要调整学习时间':first?'已安排学习时间':'课件已整理'
 const schedule=proposed?`<button id="quickSchedule" class="pill" onclick="review()">${ico('ListChecks',16)}查看课表</button>`:first?btn('查看课表','agenda()','ListChecks','pill'):btn('安排时间','draft()','ListChecks','pill')
 return `<section id="preparationCard" class="teachingPlan" aria-label="教学计划">
  <div class="planHeading">${ico('BookMarked',20)}<strong>${heading}</strong></div>
  <small>${esc(meta.join('　·　')||summary)}${p.phase==='local'?'　·　本地备课':''}</small>
  ${first?`<div class="firstClass"><small>${proposed?'建议':'已安排'} · ${esc(timing)}　${first.review?'复测':'第一步'} · ${first.minutes} 分钟</small><b>${esc(first.topicTitle||first.title)}</b>${first.goal?`<p>${esc(first.goal)}</p>`:''}</div>`:''}
  ${gap?`<p class="timeGap">截止前还有 ${gap} 分钟未排入，可在班主任处调整空档。</p>`:''}
  ${p.reason?`<small class="planFallback">${esc(p.reason)}</small>`:''}
  <div class="quick">${c.next&&!c.quiz?btn('开始学习','openFirstLesson()','Play','p'):''}${schedule}${btn('知识网络','courseMap()','','pill')}</div>
  ${proposed?`<small>${S.version?'已确认课表保持不变。':'可以直接学习。'}确认课表后，老师会按时间提醒。</small>`:''}
  ${canRetry?`<div class="planFoot"><small>重试将重新发送本次所选课件正文至 ${esc(S.providerLabel)} · ${esc(S.model)}，按量计费。</small>${btn('重试备课','retryTeachingPlan()','','pill')}</div>`:''}
  ${skipped}</section>`
}
function existingPlanAction(){
 const note=S.model?`将本课 ${c.ids.length} 份课件的正文发送给 ${esc(S.providerLabel)} · ${esc(S.model)}，按量计费。`:'按现有课件在本机安排学习。'
 return `<div class="quick">${btn('自动制定教学计划','prepareExisting()','ListChecks','p')}</div><small>${note}</small>`
}
function prepareExisting(){
 return run('prepareExisting',{ids:c.ids,revision:c.outline?.revision,cloud:!!S.model,modelRevision:S.modelRevision})
}
function openFirstLesson(){
 const first=(S.proposal?.plan||S.plan).find(t=>t.k===k)
 return first?run('startPrepared',{uid:first.uid}):run('lesson')
}
function stopTeachingPlan(){
 return run('stopPreparation',{job:c.preparation.id})
}
function retryTeachingPlan(){
 return run('retryPreparation',{job:c.preparation.id,modelRevision:S.modelRevision})
}
