// Secrets enter the bridge only on save. Existing credentials never enter the DOM.
let optionsEpoch=0
async function modelSettings(feedback=''){
 const n=++optionsEpoch
 const data=await rpc('modelOptions')
 if(n===optionsEpoch) drawModels(data, data.settings.provider, feedback)
}
function drawModels(data, name, feedback=''){
 const {settings:x,status:route}=data, provider=x.providers[name]
 const current=route.model?route.providerLabel+' · '+route.model:'未连接模型'
 const source=provider.source==='saved'?'已加密保存':provider.source==='env'?'来自环境变量':'未设置'
 const selected=route.model&&name===x.provider
 const env=name==='aliyun'?'DASHSCOPE_API_KEY':'DEEPSEEK_API_KEY / DSKEY'
 const disabled=x.isolated
 if(disabled){
  dialog('模型设置','<p>示例课仅在本地运行。请回到正式窗口配置 DeepSeek 或阿里云百炼。</p>')
  return
 }
 dialog('模型设置',`<div class="cloudState">${ico(route.model?'Cpu':'CloudOff',16)}<span>模型连接 · ${esc(current)}</span>
  </div>
  <div class="modelTabs" aria-label="模型服务">${Object.entries(x.providers).map(([id,p])=>
   `<button aria-pressed="${id===name}" data-provider="${id}">${esc(p.label)}${p.configured?ico('Check',14):''}</button>`).join('')}</div>
  <div><div class="spread"><label for="providerKey">API Key · ${esc(source)}</label>
  ${provider.configured||provider.error?'<button id="clearSecret" class="quietLink">清除密钥</button>':''}</div>
  <div class="secretLine"><input id="providerKey" type="password" maxlength="2048" autocomplete="new-password" spellcheck="false"
  placeholder="${provider.configured?'留空保留当前密钥':'粘贴 '+esc(provider.label)+' API Key'}">
  <button class="icon" aria-label="显示刚输入的密钥" id="peekSecret">${ico('Eye',17)}</button></div>
  <small>${name==='aliyun'?'使用百炼北京地域的 API Key。':'使用 DeepSeek 官方 API Key。'}<button class="quietLink" id="useEnv" title="${env}">使用环境变量</button></small></div>
  <div><label for="providerModel">模型</label><select id="providerModel">
   ${provider.models.map(m=>`<option ${m===provider.model?'selected':''}>${esc(m)}</option>`).join('')}
   <option value="" ${provider.models.includes(provider.model)?'':'selected'}>自定义模型名称</option></select>
   <input id="customModel" aria-label="自定义模型名称" placeholder="输入该服务支持的对话模型 ID" maxlength="128" autocomplete="off"
    ${provider.models.includes(provider.model)?'hidden':''} value="${provider.models.includes(provider.model)?'':esc(provider.model)}"></div>
  <small>启用后，Dot 会按需使用本课程的课件摘录、学习记录、近期对话和获准跨课使用的作答摘要。Mentor 使用各科进度摘要和日程。托盘运行时也会跟进到期任务，每天至多 6 轮，每轮最多 4 次请求，按用量计费。</small>
  <small class="securityCopy">${ico('ShieldCheck',16)}<span>密钥仅由本机 Windows 账户加密保存。保存不发送请求。测试只发送「请只回复 OK」，可能产生一次调用费用。</span></small>
  <div class="modelActions">${selected?'<button id="probeModel" class="outline">测试连接</button>':''}
   <button class="p" id="saveModel">保存并启用</button></div>
  <output id="modelResult" aria-live="polite">${esc(feedback)}</output>`)
 const box=$('providerKey'), select=$('providerModel'), modelInput=$('customModel')
 const n=++optionsEpoch
 if(provider.error||x.error)info(provider.error||x.error)
 const alive=()=>$('modal').open&&$('providerKey')===box&&optionsEpoch===n
 const discard=()=>!box.value||confirm('要放弃还没保存的密钥吗？')
 function markDirty(){
  if($('probeModel'))$('probeModel').disabled=!!box.value||select.value!==route.model&&!(select.value===''&&modelInput.value===route.model)
  $('modelResult').textContent=''
 }
 for(const tab of $('form').querySelectorAll('[data-provider]')){
  tab.onclick=()=>{if(tab.dataset.provider!==name&&discard())drawModels(data,tab.dataset.provider)}
 }
 $('peekSecret').onclick=function(){
  const show=box.type==='password'
  box.type=show?'text':'password'
  this.setAttribute('aria-label',show?'隐藏密钥':'显示刚输入的密钥')
  this.innerHTML=ico(show?'EyeOff':'Eye',17)
 }
 box.oninput=modelInput.oninput=markDirty
 select.onchange=()=>{modelInput.hidden=!!select.value;markDirty();if(!select.value)modelInput.focus()}
 async function submit(changes,success){
  const inputs=[...$('form').querySelectorAll('input,button,select')]
  inputs.forEach(el=>el.disabled=true)
  $('err').textContent=''
  try{
   if(!changes){
    $('modelResult').textContent='正在测试连接…'
    await rpc('probeModel',{revision:route.revision})
    if(alive())$('modelResult').textContent='连接正常 · '+current
    return
   }
   const result=await rpc('modelChange',{revision:route.revision,changes})
   box.value=''
   if(S){S.teachers=result.status.teachers;S.model=result.status.model;S.providerLabel=result.status.providerLabel;S.modelRevision=result.status.revision;stamp='';roster()}
   if(alive())drawModels(result,name,success)
  }catch(e){if(alive()){$('modelResult').textContent='';info(e.message)}}
  finally{if(alive())inputs.forEach(el=>el.disabled=false)}
 }
 $('saveModel').onclick=()=>{
  const model=select.value||modelInput.value.trim()
  if(!model)return info('请填入模型名称。')
  if(!box.value.trim()&&!provider.configured)return info('请先填写密钥或选择使用环境变量。')
  return submit({provider:name,apiKey:box.value.trim(),enabled:true,model},'模型已启用。')
 }
 if($('probeModel'))$('probeModel').onclick=()=>submit(null)
 if($('clearSecret'))$('clearSecret').onclick=()=>{
  if(confirm('清除本机保存的 '+provider.label+' 密钥并停用该服务？系统环境变量不会被删除。'))
   submit({provider:name,clearKey:true,enabled:false},'已清除该服务的密钥。')
 }
 $('useEnv').onclick=()=>{
  if(!confirm('改用 '+env+' 并启用服务？会移除此服务手动保存的密钥。'))return
  submit({provider:name,useEnv:true,enabled:true},'已使用环境变量，可以测试连接。')
 }
 markDirty()
 $('modelResult').textContent=feedback
}
$('modal').addEventListener('close',()=>{
 if(!$('modal').open&&$('providerKey')){$('providerKey').value='';$('form').replaceChildren();optionsEpoch++}
})


function goalFields(selectId,detailId,preset='auto',detail=''){
 const selection=preset||'custom'
 const option=(value,label)=>'<option value="'+esc(value)+'"'+(selection===value?' selected':'')+'>'+esc(label)+'</option>'
 return `<div class="goalFields">
  <select id="${selectId}" class="goalPreset" aria-label="学习目标">
   ${option('auto','按材料推荐')}
   ${Object.entries(S.goalPresets).map(([value,goal])=>option(value,goal.label)).join('')}
   ${option('custom','自己写')}
  </select>
  <small class="goalHint" aria-live="polite"></small>
  <details class="goalExtra"${selection==='custom'||detail?' open':''}>
   <summary></summary>
   <textarea id="${detailId}" maxlength="400" rows="2"></textarea>
  </details>
 </div>`
}

function bindGoalFields(container,text=''){
 const preset=container.querySelector('.goalPreset')
 const details=container.querySelector('.goalExtra')
 const detail=details.querySelector('textarea')
 detail.value=text
 const render=()=>{
  const custom=preset.value==='custom'
  const label=custom?'自己的学习目标':'补充要求（选填）'
  details.querySelector('summary').textContent=label
  detail.setAttribute('aria-label',label)
  detail.placeholder=custom?'例如，周五面试前能讲清这篇论文的方法和取舍。':
   '例如，只看第 3 章，优先复习我容易做错的题。'
  container.querySelector('.goalHint').textContent=S.goalPresets[preset.value]?.strategy||
   (custom?'可以写想学到的程度、时间或材料范围。':'根据课件和论文的类型推荐学习方式。')
 }
 preset.addEventListener('change',()=>{
  render()
  if(preset.value==='custom'){
   details.open=true
   detail.focus()
  }
 })
 render()
 return {
  preset, detail,
  selection:()=>({preset:preset.value==='custom'?'':preset.value,detail:detail.value.trim()}),
  focus:()=>{details.open=true;detail.focus()},
 }
}

let goalRequest=0
async function learningGoal(course=k){
 if(course==='home'||!S.rooms[course]||S.rooms[course].archive||S.sample||busy||pending)return
 const n=++goalRequest, origin=k, roomTag=tag, previous=$('form').firstChild
 const wasOpen=$('modal').open
 const data=await rpc('learningContext',{k:course})
 if(n!==goalRequest||k!==origin||tag!==roomTag||$('form').firstChild!==previous||$('modal').open!==wasOpen)return
 const intent=data.intent||{}, finished=!!intent.finished, saved=intent.mode==='course'
 dialog('这次想学到哪',`<div id="learningGoalEditor">
  <div class="goalInputs">
   ${finished?'<div class="goalDone">这次学习已结束。</div>':''}
   ${goalFields('intentPreset','intentText',intent.selection,intent.detail)}
   <label for="intentMode">应用范围</label>
   <select id="intentMode"><option value="session">这次学习</option><option value="course" ${saved?'selected':''}>以后学习这门课</option></select>
  </div>
  <div class="quick goalActions">
   ${intent.mode!=='material'?'<button id="clearIntent" class="pill">'+(intent.mode==='session'?'恢复课程目标':'恢复材料目标')+'</button>':''}
   <button id="finishIntent" class="pill">${finished?'继续这个目标':'这次学到这里'}</button>
   <button id="saveIntent" class="p">保存目标</button>
  </div></div>`)
 const editor=$('learningGoalEditor')
 const fields=bindGoalFields(editor,intent.detail)
 async function submit(mode){
  if(busy||pending)return info('请等本次回复完成。')
  const goal=fields.selection()
  const saving=mode==='session'||mode==='course'
  if(saving&&!goal.preset&&!goal.detail){
   fields.focus()
   return info('请写下你想学到哪一步。')
  }
  const buttons=[...editor.querySelectorAll('button')]
  const editingTag=tag
  buttons.forEach(button=>button.disabled=true)
  try{
   const state=await rpc('setLearningIntent',{k:course,mode,revision:intent.revision??0,
    ...(saving?{text:goal.detail,preset:goal.preset}:{})})
   if($('learningGoalEditor')===editor&&$('modal').open){
    $('modal').close()
    info(({finish:'已结束这次学习',resume:'继续这个目标',restore:'已恢复课程目标',default:'已恢复材料目标'})[mode]||'已更新学习目标')
   }
   if(k===course&&tag===editingTag&&!busy&&!pending&&!$('modal').open){
    S=state
    paint(true)
   }else await refresh()
  }catch(e){
   if($('learningGoalEditor')===editor&&$('modal').open)info(e.message)
  }finally{buttons.forEach(button=>button.disabled=false)}
 }
 $('saveIntent').onclick=()=>submit($('intentMode').value)
 $('finishIntent').onclick=()=>submit(finished?'resume':'finish')
 if($('clearIntent'))$('clearIntent').onclick=()=>submit(intent.mode==='session'?'restore':'default')
}

function goalProgressCard(){
 const goal=c.goalBrief
 if(goal.finished)return `<div class="goalProgress"><b>这次学习已结束</b><div class="quick">
  ${btn('调整目标','learningGoal()','Target','pill')}</div></div>`
 const review=goal.preset==='exam'&&c.reviews[0]
 const opening=c.opening
 let step=goal.strategy||'请 Dot 按你的目标继续讲解。',action=''
 if(c.quiz){
  step='先完成当前练习，后面的讲解会沿用新目标。'
 }else if(c.preparation?.phase==='running'||!c.next){
  step=c.preparation?.phase==='running'?'备课完成后，Dot 会按这个目标继续。':'添加材料后，Dot 可以据此安排下一步。'
 }else if(review){
  step='先复测「'+review.concept+'」，看看这次能否独立做对。'
  action=lessonButton('开始复测','reviewPoint',{concept:review.concept},'p')
 }else if(goal.preset==='exam'){
  step='先用一道题找出最值得复习的地方。'
  action=lessonButton('做一道摸底题','quiz',{},'p')
 }else if(opening&&!opening.missing){
  action=lessonButton('按目标开始','startPrepared',{uid:opening.uid,job:c.preparation.id},'p')
 }else{
  action=lessonButton('按目标继续','lesson',{},'p')
 }
 return `<div class="goalProgress" aria-label="更新后的学习目标">
  <b>${esc(goal.text||'按材料推荐')}</b>
  <div><small>接下来</small><p>${esc(step)}</p></div>
  <div><small>学到什么程度就够</small><p>${esc(goal.finish_condition)}</p></div>
  ${action?`<div class="quick">${action}</div>`:''}
 </div>`
}

// The notebook reads local evidence on demand. Sending it to a model has its own scope.
let folioData=null, folioIndex=-1, folioEpoch=0, folioLimit=40
const folioTime=t=>esc((t||'').replace('T',' '))
const folioTotal=(verified,total)=>!total?'<b aria-label="暂无记录">—</b>':`<b>${verified}</b><span> / ${total}</span>`
const folioBar=summary=>`<div class="coverage" role="img" aria-label="${summary.topics} 个课内知识点，${summary.verified} 个已独立验证">
 <i style="width:${100*summary.mastered/(summary.topics||1)}%"></i>
 <i style="width:${100*(summary.verified-summary.mastered)/(summary.topics||1)}%"></i></div>`
const folioName=p=>esc(p.name.replace(/^(专项|原文回忆) · /,''))
async function openPortrait(course='home',conceptId='',learningFocus=false){
 const n=++folioEpoch
 if(pending||busy)return info('请等待本次操作完成。')
 const data=await rpc('portrait')
 if(n!==folioEpoch)return
 folioData=data
 dialog('学习画像',`<div class="folio">
  <nav id="folioNav" aria-label="课程掌握目录"></nav><article id="folioPage"></article></div>`)
 const nav=$('folioNav')
 nav.innerHTML=`<button data-course="-1">${ico('Layers3',16)}全科概览</button><small>我的课程 · ${data.courses.length}</small>`+
 data.courses.map((v,i)=>`<button data-course="${i}">${S.rooms[v.k]?av(v.k,22):ico('BookOpen',17)}<span class="cut" title="${esc(v.name)}">${esc(v.name)}</span>
  ${v.summary.reviewDue?`<em>${v.summary.reviewDue} 到期</em>`:''}</button>`).join('')
 for(const el of nav.querySelectorAll('button'))el.onclick=()=>folioPage(+el.dataset.course)
 const index=data.courses.findIndex(v=>v.k===course)
 folioPage(index,learningFocus)
 if(!conceptId||index<0)return
 const point=data.courses[index].points.findIndex(p=>p.graphId===conceptId)
 if(point<0)return
 $('folioSearch').value=data.courses[index].points[point].name
 folioPoints(false,conceptId)
 const entry=$('folioPoints').querySelector('.pointEntry')
 entry.open=true
 entry.querySelector('summary').focus()
}
$('modal').addEventListener('close',()=>{
 if(!$('modal').open&&$('folioPage')){folioEpoch++;folioData=null;$('form').replaceChildren()}
})
function folioPage(index,learningFocus=false){
 const data=folioData, subject=data.courses[index], group=subject||data
 folioIndex=index
 const page=$('folioPage'), summary=group.summary
 for(const el of $('folioNav').querySelectorAll('button'))el.setAttribute('aria-current',String(+el.dataset.course===index))
 const refresh=iconBtn('刷新学习画像','openPortrait(folioData.courses[folioIndex]?.k)','RefreshCw')
 const title=subject?esc(subject.name):'全科概览'
 const desc=subject?`${subject.documents} 份材料${subject.exam?'　·　'+folioTime(subject.exam)+' 考试':''}`:
 `${data.summary.courses} 门在学课程　·　${summary.documents} 份材料`
 const heading=`<div class="spread"><h1>${title}</h1><div class="row">${subject?btn('编辑偏好','folioEdit()','Pencil','pill'):''}${refresh}</div></div>
 <small>${desc}　·　${S.sample?'示例记录':'本机记录'}</small>`
 if(!data.courses.length){
  page.innerHTML=heading+`<div class="noNotes">${ico('NotebookPen',32)}<h2>从第一门课开始</h2>
   <p>导入 PDF 或 PPTX 后，在这里查看每门课的知识点。完成小测后，可以回看你的答案、提示和复测时间。</p>
   ${btn('导入课件','enroll()','Plus','p')}</div>`
  return
 }
 page.innerHTML=heading+`<div class="figures">
 <div>${folioTotal(summary.classroom.verified,summary.classroom.topics)}<small>课内独立验证</small></div>
 <div>${folioTotal(summary.special.verified,summary.special.topics)}<small>专项独立验证</small></div>
 <div><b>${summary.mastered}</b><small>间隔复测通过</small></div>
 <div><b>${summary.reviewDue}</b><small>到期复测</small></div></div>`+
 (subject?'<div id="folioLearning"></div>'+folioProfile(subject)+folioNotes(subject):folioOverview(data))+
 `<section class="folioSection"><h3>从作答看学习情况</h3>${folioObservations(subject)}
 <p>${summary.attempts?`课内和专项累计作答 <b>${summary.attempts}</b> 次，其中独立答对 <b>${summary.independent}</b> 次，借助提示作答 <b>${summary.helped}</b> 次。`:'还没有课内或专项作答记录。完成一道题后，这里会记录是否借助提示。'}
 ${summary.reading.attempts?`另有 ${summary.reading.attempts} 次原文回忆，单独记录。`:''}</p></section>`+
 folioAdvice(group.advice,subject)+
 (subject?`<section class="folioSection"><div class="spread"><h3>概念掌握与作答证据</h3>${btn('去练习','folioPractice()','Pencil','pill')}</div>
 <div class="folioTools"><input type="search" id="folioSearch" placeholder="查找知识点" aria-label="查找知识点">
 <select id="folioFilter" aria-label="筛选记录"><option value="all">全部记录</option><option value="due">复测到期</option>
 <option value="retry">待独立验证</option><option value="pass">已独立通过</option><option value="class">课内知识点</option>
 <option value="special">专项练习</option><option value="recall">原文回忆</option></select></div>
 <div id="folioPoints"></div></section>`:'')+
 `<details class="folioExplain"><summary>掌握等级怎么算？</summary>
 <p>M0 未验证　·　M1 已讲或需订正　·　M2 借助提示完成<br>M3 独立通过　·　M4 变式迁移通过　·　M5 间隔复测通过</p>
 <p>独立验证统计当前达到 M3 至 M5 的知识点，包含间隔复测通过的项目。每科分别统计，专项练习单列。完成阅读、勾选任务和原文回忆都不代表独立掌握。归档课程不在本页汇总。</p></details>`
 if(subject){
  $('folioSearch').oninput=$('folioFilter').onchange=()=>folioPoints()
  folioPoints()
  if(!S.sample)void folioLearning(subject,$('folioLearning'),learningFocus)
 }
 page.scrollTop=0
}
async function folioLearning(subject,box,focus=false){
 const epoch=folioEpoch
 const live=()=>folioEpoch===epoch&&$('modal').open&&$('folioLearning')===box
 let data
 try{data=await rpc('learningContext',{k:subject.k})}
 catch(e){
  if(live())box.textContent=e.message
  return
 }
 if(!live())return
 const goal=data.intent||{}
 const claims=(data.claims||[]).filter(row=>row.state!=='forgotten')
 const related=data.related||[]
 const sharing=data.sharing||[]
 box.innerHTML=`<section class="folioSection">
  <div class="spread"><h3>这次的学习目标</h3>${btn('调整目标','learningGoal('+JSON.stringify(subject.k)+')','Target','pill')}</div>
  <p>${esc(goal.text||'沿用材料的学习目标')}${goal.finished?' · 已结束这次学习':''}</p>
  ${goal.mode==='session'?'<small>仅应用于这次学习。</small>':''}
  ${data.target&&data.target!==goal.text?`<small>当前关注 · ${esc(data.target)}</small>`:''}
  ${goal.finish_condition?`<small>这次学到哪 · ${esc(goal.finish_condition)}</small>`:''}
 </section>
 ${related.length?`<section class="folioSection lessonExperience"><h3>可参考的学习经历</h3>${related.map(row=>{
  const src=[row.sourceTitle,row.page?'第 '+row.page+' 页':'',row.at?.replace('T',' ')].filter(Boolean)
  const origin=row.course&&S.rooms[row.course]&&row.course!==subject.k
   ?btn('查看该课作答','openPortrait('+JSON.stringify(row.course)+','+JSON.stringify(row.graphId||'')+')','BookOpen','link'):''
  return `<div class="folioItem"><b>${esc(row.label||row.observed)}</b>
   <small>${esc(row.status||'曾独立完成')}${src.length?' · '+src.map(s=>esc(s)).join(' · '):''}</small>${origin}</div>`
 }).join('')}</section>`:''}
 ${claims.length?`<section class="folioSection"><h3>Dot 的判断</h3>
  ${claims.map((row,i)=>`<details class="studyNote learningClaim" data-index="${i}">
   <summary>${({withdrawn:'已撤回',superseded:'已修正',corrected:'已由你更正',outdated:'依据已有变化'})[row.state]||'待核实'} · ${esc(row.text)}</summary>
   ${row.basis?`<p class="claimBasis">${esc(row.basis)}</p>`:''}
   ${['active','corrected'].includes(row.state)?`<textarea rows="2" maxlength="220" aria-label="修正 Dot 的判断"></textarea>
   <div class="quick"><button class="p" data-action="edit">保存修正</button>
    <button class="pill" data-action="withdraw">撤回判断</button><button class="pill" data-action="forget">忘记判断</button></div>`:
    '<div class="quick"><button class="pill" data-action="forget">忘记判断</button></div>'}
  </details>`).join('')}</section>`:''}
 ${sharing.length?`<details class="folioSection lessonSharing"><summary>跨课程使用学习经历</summary>
  <small>允许 Dot 将这些课件上的相关作答摘要发给模型。</small>
  ${sharing.map((row,i)=>`<label><input type="checkbox" data-sharing="${i}" ${row.enabled?'checked':''}> <span>${esc(row.title)}</span></label>`).join('')}
 </details>`:''}`
 for(const details of box.querySelectorAll('.learningClaim')){
  const row=claims[Number(details.dataset.index)]
  if(focus===row.id){details.open=true;details.scrollIntoView({block:'center'});details.querySelector('summary').focus()}
  for(const button of details.querySelectorAll('[data-action]')){
   button.onclick=async()=>{
    if(busy||pending)return info('请等本次回复完成。')
    const action=button.dataset.action, text=details.querySelector('textarea')?.value.trim()
    if(action==='edit'&&!text)return info('写下你希望 Dot 采用的理解。')
    const actions=[...details.querySelectorAll('button')]
    actions.forEach(el=>el.disabled=true)
    try{
     await rpc('correctLearningClaim',{k:subject.k,id:row.id,revision:row.revision,action,...(action==='edit'?{text}:{})})
     if(live())await folioLearning(subject,box)
    }catch(e){if(live())info(e.message)}
    finally{actions.forEach(el=>el.disabled=false)}
   }
  }
 }
 for(const input of box.querySelectorAll('[data-sharing]')){
  const row=sharing[Number(input.dataset.sharing)]
  input.onchange=async()=>{
   const enabled=input.checked
   input.disabled=true
   try{await rpc('setLearningSharing',{k:subject.k,doc:row.doc,enabled})}
   catch(e){input.checked=!enabled;if(live())info(e.message)}
   finally{input.disabled=false}
  }
 }
 if(focus===true)box.querySelector('.lessonExperience')?.scrollIntoView({block:'start'})
}
function folioObservations(subject){
 const courses=subject?[subject]:folioData.courses
 const points=courses.flatMap(v=>v.points.filter(p=>!p.recall).map(p=>({p,v})))
 const batches=[
  ['间隔复测通过',p=>p.level===5],
  ['已能举一反三',p=>p.level===4],
  ['已独立答对，待验证迁移',p=>p.level===3],
  ['借助提示完成，待独立作答',p=>p.level===2],
  ['还需要订正',p=>p.level<=1&&p.risk],
  ['自评已懂，待独立作答',p=>p.level<=1&&p.selfReport&&!p.risk],
 ]
 return batches.map(([label,match])=>{
  const rows=points.filter(({p})=>match(p))
  if(!rows.length)return ''
  return `<div class="observation"><span>${esc(label)}</span><div>${rows.slice(0,3).map(({v,p})=>
   `<button onclick="locatePoint(${folioData.courses.indexOf(v)},${v.points.indexOf(p)})">${subject?'':esc(v.name)+' / '}${folioName(p)}</button>`).join('、')}${rows.length>3?' 等 '+rows.length+' 项':''}</div></div>`
 }).join('')
}
function locatePoint(i,j){
 folioPage(i)
 $('folioSearch').value=folioData.courses[i].points[j].name
 folioPoints()
 const entry=$('folioPoints').querySelector('[data-index="'+j+'"]')
 if(entry){entry.open=true;entry.scrollIntoView({block:'center'})}
}
function folioOverview(data){
 return `<section class="folioSection"><div class="spread"><h3>分科进度</h3><small>课内独立验证 / 课内知识点</small></div>`+
 data.courses.map((v,i)=>{
  const c=v.summary.classroom
  return `<button class="courseLine" onclick="folioPage(${i})">
   <div><strong>${esc(v.name)}</strong><small>${v.exam?folioTime(v.exam.slice(5))+' 考试':'未设考试时间'} · ${v.summary.reviewDue} 项到期</small></div>
   <div>${folioBar(c)}</div><div>${folioTotal(c.verified,c.topics)}</div>${ico('ChevronRight',15)}</button>`
 }).join('')+`<small class="folioLegend">深色为间隔复测通过，浅色为其余独立通过。点击课程查看原始作答。</small></section>`
}
function folioNotes(v){
 if(!v.notes?.length)return ''
 return '<section class="folioSection"><h3>Dot 记下的学习难点</h3><small>仅供后续讲解参考。修订或忘记后，会重新建立本课对话上下文，聊天记录和成绩保留。</small>'+
 v.notes.map((r,i)=>`<details class="studyNote"><summary>${esc(r.kind)} · ${esc(r.text)}</summary>
 <small>${esc(r.name)} · 第 ${r.page} 页 · ${folioTime(r.at)}</small>
 <p>${esc(r.point)}</p><textarea maxlength="220" aria-label="修订教学记录" id="note-${i}">${esc(r.text)}</textarea>
 <div class="quick">${btn('保存修订','reviseNote('+i+',false)','','pill')}${btn('忘记这条','reviseNote('+i+',true)','','pill')}</div></details>`).join('')+'</section>'
}
async function reviseNote(i,forget){
 const v=folioData.courses[folioIndex], n=folioEpoch
 const text=forget?'':$('note-'+i).value.trim()
 if(!forget&&!text)return info('请写下要保留的记录。')
 await rpc('reviseNote',{k:v.k,id:v.notes[i].id,text})
 if(n===folioEpoch&&$('modal').open)await openPortrait(v.k)
}
function folioProfile(v){
 const p=v.profile
 const fields=[['课程偏好',p.goal],['现有基础',p.background],['讲解偏好',p.style],['讲解深度',p.depth],['考试范围',v.scope]]
 return `<section class="folioSection"><h3>我的学习偏好</h3><dl>`+
 fields.map(([name,text])=>`<dt>${name}</dt><dd>${esc(text)||'<span>尚未填写</span>'}</dd>`).join('')+'</dl></section>'
}
function folioAdvice(advice,subject){
 if(!advice.length)return ''
 return `<section class="folioSection"><h3>下一步建议</h3>`+
 advice.slice(0,subject?3:4).map(a=>{
  let i=subject?folioIndex:folioData.courses.findIndex(v=>v.k===a.k)
  if(i<0)return ''
  const v=folioData.courses[i]
  const point=v.points.findIndex(p=>p.name===a.concept&&p.canReview)
  const jump=point<0?'folioPractice('+i+')':'folioReview('+i+','+point+')'
  const action=point<0?(v.documents?'去练习':'添加材料'):a.kind==='due'?'开始复测':a.kind==='verify'?'独立练习':'换题验证'
  return `<div class="folioAdvice"><div><b>${subject?'':esc(v.name)+'　'}${esc(a.title)}</b>
   <p>${a.concept?esc(a.concept)+' · ':''}${esc(a.reason)}</p></div>${btn(action,jump,'ArrowRight','pill')}</div>`
 }).join('')+'</section>'
}
function folioPoints(more=false,conceptId=''){
 const subject=folioData.courses[folioIndex], box=$('folioPoints')
 const term=$('folioSearch').value.trim().toLowerCase(), filter=$('folioFilter').value
 const rows=[]
 subject.points.forEach((p,i)=>{
  if(conceptId&&p.graphId!==conceptId)return
  if(term&&!p.name.toLowerCase().includes(term))return
  if(!({all:true,due:p.reviewDue,retry:!p.recall&&p.level<3,pass:!p.recall&&p.level>=3,
   class:!p.special&&!p.recall,special:p.special,recall:p.recall})[filter])return
  rows.push(i)
 })
 const priority=p=>p.reviewDue?0:p.risk?1:p.attempts?2:p.level?3:4
 rows.sort((a,b)=>priority(subject.points[a])-priority(subject.points[b]))
 if(!more){folioLimit=0;box.innerHTML=`<small>${rows.length?'共 '+rows.length+' 项 · 展开可查看最近 6 条证据':'没有匹配的知识点'}</small>`}
 $('folioMore')?.remove()
 const fragment=document.createDocumentFragment()
 for(const i of rows.slice(folioLimit,folioLimit+40)){
  const p=subject.points[i], row=document.createElement('details')
  row.dataset.index=i
  row.className='pointEntry'
  row.innerHTML=`<summary><span>${folioName(p)}</span><small>${p.reviewDue?'到期 · ':''}${p.special?'专项':p.recall?'回忆':'课内'}</small>
   <b class="${p.level>=3?'verified':''}">${p.recall?'':'M'+p.level+'　'}${esc(p.label)}</b>${ico('ChevronDown',15)}</summary>`
  row.ontoggle=()=>{if(row.open&&row.children.length===1)row.insertAdjacentHTML('beforeend',folioEvidence(p,i))}
  fragment.append(row)
 }
 box.append(fragment)
 folioLimit+=40
 if(folioLimit<rows.length)box.insertAdjacentHTML('beforeend','<button id="folioMore" class="outline" onclick="folioPoints(true)">显示更多</button>')
}
function folioEvidence(p,index){
 const history=p.evidence.map(item=>`<div class="folioItem">
  <small>${folioTime(item.at)} · ${esc(item.status)} · ${['基础题','变式题','复测题'][['basic','transfer','review'].indexOf(item.kind)]||'练习'}${item.helped?' · 使用提示':''}</small>
  <p>${esc(item.q)}</p>${item.answer?`<p>我的答案　${esc(item.answer)}</p>`:''}
  ${item.reason?`<p>我的依据　${esc(item.reason)}</p>`:''}</div>`).join('')
 return `<div class="pointBody">
  <small>${p.attempts} 次作答${p.recall?' · 不计入掌握':' · '+p.independent+' 次独立答对'}${p.hintStage?' · 当前提示 L'+p.hintStage:''}${p.selfReport?' · 自评已懂':''}</small>
  ${p.focus?`<p>重点核对　${esc(p.focus)}</p>`:''}
  ${p.confirmed?.quote?`<p>已确认的错因　${esc(p.confirmed.quote)}</p>`:''}
  ${p.due?`<p>复测时间　${folioTime(p.due)}</p>`:''}
  ${p.intervalAt&&p.intervalAt!==p.due?`<p>最早间隔验证　${folioTime(p.intervalAt)}</p>`:''}
  ${history||'<p>暂无作答证据。</p>'}
  ${p.refs.length?'<small>课件出处</small>':''}
  ${p.refs.map((r,j)=>btn((S.docs[r.doc]?.name||'课件')+' · 第 '+r.page+' 页','folioSource('+index+','+j+')','FileText','link folioRef')).join('')}
  ${p.refCount>p.refs.length?`<small>共 ${p.refCount} 个出处，列出前 ${p.refs.length} 个。</small>`:''}
  ${p.canReview?btn('换题验证','folioReview('+folioIndex+','+index+')','Repeat2','outline'):''}</div>`
}
async function folioEdit(){
 const id=folioData.courses[folioIndex].k
 await selectRoom(id)
 if(k===id)profile()
}
async function folioPractice(index=folioIndex){
 const v=folioData.courses[index]
 await selectRoom(v.k)
 if(k===v.k)v.documents?practice():enroll(true)
}
function folioReview(index,point){
 const v=folioData.courses[index]
 return run('reviewPoint',{k:v.k,concept:v.points[point].name})
}
async function folioSource(i,j){
 const v=folioData.courses[folioIndex], ref=v.points[i].refs[j]
 if(k!==v.k)await selectRoom(v.k)
 if(k===v.k)return readSource({doc:ref.doc,page:ref.page})
}
