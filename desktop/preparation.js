function preparationCoverage(sources){
 if(!sources?.length)return ''
 const files=sources.map(({doc,ranges,reason})=>`<div class="coverageFile"><small>${esc(S.docs[doc].name)} · ${esc(reason||'旧记录未保存具体原因')}</small>
   <div class="coveragePages">${ranges.map(([first,last])=>btn(
    first===last?'第 '+first+' 页':'第 '+first+'–'+last+' 页',
    'readSource('+JSON.stringify({doc,page:first})+')','BookOpen','pill')).join('')}</div></div>`).join('')
 return `<details class="planCoverage">
  <summary>部分片段未生成知识点 · 查看原因和页码</summary>
  <small>这些页的原文已读到，其中部分片段未通过核对。已核对的内容可以继续学，点页码可打开原页。</small>
  ${files}
 </details>`
}

// One message per upload. The Python teacher owns progress even when a WebView is hidden.
function preparationCard(p){
 const summary=[p.added.length+' 份课件',p.pages+' 页',c.exam?c.exam.slice(5,10)+' 考试':''].filter(Boolean).join('　·　')
 const skipped=p.notes.length?`<details class="prepSkipped"><summary>${p.notes.length} 份课件未加入</summary>${p.notes.map(t=>`<small>${esc(t)}</small>`).join('')}<small>成功的课件已保留。修复后只需追加未加入的文件。</small>${p.phase==='running'?'':btn('追加课件','enroll(true)','Plus','pill')}</details>`:''
 if(p.phase==='running')return `<section id="preparationCard" class="teachingPlan" role="status" aria-live="polite">
  <div class="planHeading"><i class="planSpinner" aria-hidden="true"></i><strong>Dot 正在制定学习计划…</strong></div>
  <small>${esc(summary)}</small>
  <div class="currentStep">${esc(p.step==='正在制定学习计划'?'正在整理课件':p.step)}</div>
  <div class="planFoot"><small>可以先去其他对话，完成后回来查看。</small>${btn('停止','stopTeachingPlan()','','pill')}</div>${skipped}
 </section>`
 if(productionLearning()&&p.phase!=='ready'){
  const retry=['failed','stopped'].includes(p.phase)
  const reason=p.reason&&!/本地.{0,4}(计划|安排)|本机/.test(p.reason)?p.reason:'课件已保留，可以重新备课。'
  const next=retry
   ?(lessonOnline()?btn('重试备课','retryTeachingPlan()','RotateCcw','p'):btn('连接模型','modelSettings()','SlidersHorizontal','p'))
   :existingPlanAction()
  return `<section id="preparationCard" class="teachingPlan" aria-label="备课状态">
   <div class="planHeading">${ico('BookMarked',20)}<strong>${p.phase==='failed'?'AI 备课未完成':p.phase==='stopped'?'备课已停止':'等待 AI 备课'}</strong></div>
   <small>${esc(summary)}</small><small class="planFallback">${esc(reason)}</small>
   <div class="quick">${next}${btn('查看课件','readerFile()','BookOpen','pill')}</div>
   ${retry&&lessonOnline()?`<small>重试会复用已有的核验结果，并向 ${esc(S.providerLabel)} · ${esc(S.model)} 发送剩余批次，按量计费。</small>`:''}${skipped}</section>`
 }
 const proposed=S.proposal,rows=(proposed?.plan||S.plan).filter(t=>t.k===k)
 const minutes=rows.reduce((total,t)=>total+t.minutes,0),days=new Set(rows.map(t=>t.start.slice(0,10)))
 const gap=proposed?.gaps?.[k]||0, first=rows[0]
 const start=c.opening
 const timing=first?(first.start.startsWith(S.today)?'今天':first.start.slice(5,10))+' '+first.start.slice(11,16):''
 const meta=[summary,c.outline?.mode==='wiki'&&c.outline.topics?c.outline.topics+' 个知识点':'',days.size?days.size+' 天':'',minutes?'共 '+minutes+' 分钟':''].filter(Boolean)
 const canRetry=['failed','stopped'].includes(p.phase)&&S.model&&!S.sample
 const heading=p.phase==='failed'?'在线备课未完成':proposed&&first?'学习计划已生成':proposed&&gap?'需要调整学习时间':first?'已安排学习时间':'课件已整理'
 let opening='',primary=''
 if(start){
  const source=(S.docs[start.doc]?.name||'课件')+' · 第 '+start.page+' 页'
  const reason=start.review?'根据上次作答，先用一道新题复测。':productionLearning()?start.goal||'':
   start.target?'从第一条可核对的正文开始。':first?.goal||'按课件顺序，从这里开始。'
  const question=start.review?start.concept:productionLearning()?start.title||'开始这一节':start.question
  opening=`<div class="firstClass"><small>${esc(source)}</small>
   <b>${esc(start.missing?'本段缺少可核对的正文，请先看原页。':question)}</b>
   ${start.missing?'':`${reason?`<p>${esc(reason)}</p>`:''}<small>${start.review?'复测':'本节'}约 ${start.minutes} 分钟${timing&&!start.target?'　·　'+(proposed?'建议 ':'已安排 ')+esc(timing):''}</small>`}</div>`
  primary=start.missing?btn('打开原页','readSource('+JSON.stringify({doc:start.doc,page:start.page})+')','BookOpen','p'):
    (start.review?opBtn:lessonButton)(start.review?'开始复测':'开始学习','startPrepared',{uid:start.uid,job:p.id},'p')
 }
 const schedule=proposed?`<button id="quickSchedule" class="pill" onclick="review()">${ico('ListChecks',16)}查看课表</button>`:first?btn('查看课表','agenda()','ListChecks','pill'):btn('安排时间','draft()','ListChecks','pill')
 return `<section id="preparationCard" class="teachingPlan" aria-label="学习计划">
  <div class="planHeading">${ico('BookMarked',20)}<strong>${heading}</strong></div>
  <small>${esc(meta.join('　·　'))}</small>
  ${p.summary&&(p.goalRevision??0)===(c.goalBrief?.revision??0)?`<p class="bodyText">${lessonMarkup(p.summary)}</p>`:''}
  ${c.goalBrief?.text?`<section class="planGoal"><b>${esc(c.goalBrief.text)}</b><small>${esc(c.goalBrief.finish_condition)}</small></section>`:''}
  ${opening}
  ${gap?`<p class="timeGap">截止前还有 ${gap} 分钟未排入，可请 Mentor 调整学习时间。</p>`:''}
  ${p.reason?`<small class="planFallback">${esc(p.reason)}</small>`:''}
  ${preparationCoverage(p.coverage)}
  <div class="quick">${primary}${productionLearning()&&!first&&!proposed?'':schedule}${btn('课程本体','courseMap()','','pill')}${!S.sample&&!c.archive?btn('调整学习目标','learningGoal()','Target','pill'):''}</div>
  ${proposed&&start?`<small>${S.version?'已确认课表保持不变。':'可以直接学习。'}确认安排后，你会按时收到提醒。</small>`:''}
  ${canRetry?`<div class="planFoot"><small>重试将重新发送本次所选课件正文至 ${esc(S.providerLabel)} · ${esc(S.model)}，按量计费。</small>${btn('重试备课','retryTeachingPlan()','','pill')}</div>`:''}
  ${skipped}</section>`
}
function existingPlanAction(){
 if(!lessonOnline()&&productionLearning())return btn('连接模型','modelSettings()','SlidersHorizontal','p')
 const note=S.model?`将本课 ${c.ids.length} 份课件的正文发送给 ${esc(S.providerLabel)} · ${esc(S.model)}，按量计费。`:''
 return `<div class="quick">${btn('制定学习计划','prepareExisting()','ListChecks','p')}</div><small>${note}</small>`
}
function prepareExisting(){
 return run('prepareExisting',{ids:c.ids,revision:c.outline?.revision,cloud:!!S.model,modelRevision:S.modelRevision})
}
function stopTeachingPlan(){
 return run('stopPreparation',{job:c.preparation.id})
}
function retryTeachingPlan(){
 return run('retryPreparation',{job:c.preparation.id,modelRevision:S.modelRevision})
}
