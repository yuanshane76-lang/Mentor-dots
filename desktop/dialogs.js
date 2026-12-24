function list(rows){
 return rows.map(t=>{
  const label=t.review&&t.topicTitle?t.topicTitle:t.title
  const hint=[t.topicTitle&&!label.includes(t.topicTitle)?t.topicTitle:'',t.goal&&!label.includes(t.goal)?t.goal:''].filter(Boolean).join(' · ')
  return `<div class="task"><small>${t.start.slice(5).replace('T',' ')} – ${t.end.slice(-5)} · ${esc(S.rooms[t.k].name)}${t.topicTitle?' · 第 '+t.page+' 页':''}${t.step?' · '+esc(t.step):''}</small><b>${esc(label)}</b>${hint?`<small>${esc(hint)}</small>`:''}</div>`
 }).join('')||'<span class="sub">暂无任务</span>'
}
function dashboard(ids){
 let today=S.plan.filter(t=>t.start.startsWith(S.today))
 return `<div class="spread"><h2>学习日程</h2><span class="tag">${S.today.slice(5)}</span></div><div class="card tone"><small>今日待学</small><h2>${today.reduce((m,t)=>m+t.minutes,0)} 分钟　·　${today.length} 项</h2>${btn('安排全科时间','draft()','Plus','p')}</div><div class="card"><div class="spread"><b>今天</b>${btn('全部','agenda()','ChevronRight','pill')}</div>${list(today.slice(0,4))}</div>${receiptPanel()}${reviewSummary(ids)}<div class="card"><b>考试与节点</b>${ids.filter(i=>!S.rooms[i].archive).map(i=>{let r=S.rooms[i];return `<button onclick="selectRoom('${i}').then(course)">${esc(r.name)} · ${r.exam?r.exam.replace('T',' '):'设置考试'}</button>`}).join('')||'<small>添加课程后，在这里查看第一轮复习节点与考试日期。</small>'}</div>${S.history.length?btn('调整记录','historyView()','History'):''}`
}
function gap(p){return Object.entries(p.gaps).map(([i,m])=>`<div class="note">${esc(S.rooms[i].name)} · ${m} 分钟无法在节点或 90 天内排入</div>`).join('')}
function review(){compareProposal()}
function draft(){
 if(Object.keys(S.rooms).length==1)return enroll()
 if(productionLearning()&&!Object.values(S.rooms).some(r=>!r.archive&&r.outline?.mode==='wiki')){
  return dialog('安排时间','<p>完成至少一门课的 AI 备课后，就可以安排课表。</p>')
 }
 let x=S.settings
 dialog('安排全科时间',`<p>只填写可用的时间段，所有学科共用。已过去的时段不再使用。临时指定今天的分钟数可从当前空闲时刻重新计算。</p><div class="grid">${field('每天从','start',x.start,'time')}${field('可用分钟','minutes',x.minutes,'number')}</div>${field('仅今天可用分钟（可留空）','today','','number')}<label>指定日期替换每日空档，每行一条<textarea id="exceptions" placeholder="2027-01-02 20:00 30">${esc(x.exceptions)}</textarea></label><small>日期、开始时间、分钟数用空格分开。0 分钟代表休息日。确认前原课表保持不变。</small>${btn('生成待确认方案',"run('draft',{start:$('start').value,minutes:+$('minutes').value,today:$('today').value===''?null:+$('today').value,exceptions:$('exceptions').value}).then(review)",'ListChecks','p')}`)
}
function course(){if(k=='home')return;dialog(c.name+' · 学习节点',outlineEntry(true)+field('考试时间（可留空）','exam',c.exam,'datetime-local')+field('首轮完成日期','due',c.due,'date')+field('考试范围与学习目标（供 Dot 讲解参考）','scope',c.scope) +`<label><input type="checkbox" id="combine" ${c.combine?'checked':''}> 合并排课中跨讲重复的纯文字页</label><small>仅合并正文、目标与任务一致的 PPTX 页面。不会代替勾选完成，也不会合并复测。</small><b>纳入排课的材料</b>`+c.ids.filter(i=>S.docs[i]).map(i=>'<label><input type="checkbox" name="scopeDoc" value="'+i+'" '+((c.excluded||[]).includes(i)?'':'checked')+'>'+esc(S.docs[i].name)+'</label>').join('')+'<small>保存会使待确认的旧方案失效，已确认安排保持不变。</small>'+btn('确认保存',"saveCourse(false)",'Check','p')+btn('保存并查看课程本体',"saveCourse(true)",'BookMarked'))}
async function saveCourse(open){
 const preview=$('previewMap')?.checked
 await run('course',{exam:$('exam').value,due:$('due').value,scope:$('scope').value,combine:$('combine').checked,excluded:Array.from(document.querySelectorAll('[name=scopeDoc]:not(:checked)'),x=>x.value)})
 if($('modal').open)return
 if(open||preview)await courseMap()
 if(preview)await openBuilder()
}
function pick(id){dialog('定位到课件页',field(esc(S.docs[id].name)+' · 共 '+S.docs[id].count+' 页','pn',c.next?.doc==id?c.next.page:1,'number')+btn('切换到这一页',"run('select',{doc:'"+id+"',page:+$('pn').value})",'Check','p')+btn('打开阅读',"readSource({doc:'"+id+"',page:+$('pn').value})",'BookOpen'))}
function read(){
 if(c.next)return readSource(c.next)
 const doc=c.ids.find(id=>S.docs[id])
 if(doc)return readSource({doc,page:1})
 enroll(true)
}
function more(){
 const subject=k!=='home'
 dialog('会话管理',
  btn('学习画像','openPortrait(k)','ChartNoAxesCombined')+btn('模型设置','modelSettings()','SlidersHorizontal')+
  btn('修改称呼和头像','editTeacher()','Pencil')+btn('材料与学习空间',"run('open',{mode:'study'})",'FolderOpen')+
  (subject?btn('学习档案','profile()')+btn('考试节点','course()')+btn('跟我看窗口','follow()')+
   btn('知识点与复习','mastery()'):'')+
  btn(c.mute?'取消会话静音':'静音此会话',"run('mute')")+
  btn(S.silent==S.today?'恢复今日通知':'今天别催',"run('quiet')")+
  (subject?btn('20 分钟后再提醒我',"run('later')")+btn('作答记录','evidence()')+
   btn(c.archive?'恢复课程':'归档课程',"run('archive')"):'')+
  btn('桌面与提醒','prefs()')+
  btn('清除本会话和作答记录',"if(confirm('清除本会话的消息、草稿、学习档案、作答及该科交互实验记录？保留课程材料和考试日期。'))run('clear')")+
  (subject?`<div class="resetOptions">${btn('删除课程…','confirmCourseRemoval()','Trash2')}</div>`:''))
}
function confirmCourseRemoval(){
 if(k==='home')return
 const target=k
 dialog('删除课程',`<p>「${esc(c.name)}」及其 Dot、聊天、学习记录和课表任务将被删除，无法撤销。</p>
  <p>课件仍保存在「材料与学习空间」，可以重新关联到课程。</p>
  <div class="quick">${btn('取消','more()','','pill')}
  <button class="resetConfirm" id="confirmCourseRemoval" type="button">${ico('Trash2',17)}确认删除</button></div>`)
 const button=$('confirmCourseRemoval')
 button.onclick=async()=>{
  button.disabled=true
  try{
   if(await run('deleteCourse',{k:target})){
    info('课程已删除')
    $('msg').focus({preventScroll:true})
   }
  }catch(error){info(error.message)}
  finally{button.disabled=false}
 }
}

function confirmLocalReset(){
 dialog('删除所有本地数据',`<p>课程、导入的材料副本、聊天、学习记录、课表、保存的密钥和设置将移入 Windows 回收站。原始课件文件会保留。</p>
  <p>删除后 Mentor-dots 会重新打开，回到首次启动界面。</p>
  <div class="quick">${btn('取消','prefs()','','pill')}${btn('删除并重新打开','deleteLocalData()','Trash2','resetConfirm')}</div>`)
}
async function deleteLocalData(){
 const button=$('form').querySelector('.resetConfirm')
 if(button.disabled)return
 button.disabled=true
 button.textContent='正在准备重启…'
 try{await rpc('resetLocalData')}
 catch(e){button.disabled=false;button.textContent='删除并重新打开';info(e.message)}
}
function prefs(){
 let x=S.settings;dialog('桌面与提醒',btn('模型设置','modelSettings()','SlidersHorizontal')+`<small>${S.background?'托盘已就绪':'托盘准备中'} · ${esc(S.shortcut)} · ${esc(S.model||'未连接模型')}</small><p>关闭窗口后 Mentor-dots 留在系统托盘。完全退出或关机期间不会发送消息。</p>${S.startup===undefined?'':btn(S.startup?'关闭开机启动':'开机启动并最小化到托盘',"run('startup',{value:!S.startup})",'House')}<div class="grid">${field('静默开始','quiet',x.quiet,'time')}${field('静默结束','wake',x.wake,'time')}${field('每日通知上限','limit',x.limit,'number')}${field('小窗快捷键 Ctrl + Alt +','key',x.hotkey)}</div><label><input type="checkbox" id="enabled" ${x.enabled?'checked':''}> 主动跟进学习进度</label><label><input type="checkbox" id="alerts" ${x.alerts?'checked':''}> 桌面通知（需系统允许，间隔至少 60 分钟）</label>${btn('保存设置',"run('settings',{enabled:$('enabled').checked,alerts:$('alerts').checked,quiet:$('quiet').value,wake:$('wake').value,limit:+$('limit').value,hotkey:$('key').value.toUpperCase()})",'Check','p')}${btn('完全退出 Mentor-dots',"rpc('quit')")}
 ${S.canResetLocalData?`<div class="resetOptions">${btn('删除所有本地数据…','confirmLocalReset()','Trash2','outline')}</div>`:''}`)
}
function enroll(append=false,files=[],linkedDoc=''){
 if(busy||pending)return
 batch=[]
 const used=new Set(Object.values(S.rooms).flatMap(r=>r.ids))
 const available=Object.keys(S.docs).filter(id=>!used.has(id))
 const identity=append?'':`<label>课程名称<input id="subject" maxlength="40" placeholder="根据文件名自动填写" oninput="quickSummary()"></label>
  <label>Dot 称呼（选填）<input id="teacherName" maxlength="12" placeholder="默认使用「课程名 Dot」"></label>
  ${avatarPicker(1+(Object.keys(S.rooms).length-1)%4)}`
 const existing=available.length?`<div class="quickExisting"><b>关联已有材料</b>${available.map(i=>`<label><input type="checkbox" name="existing" value="${esc(i)}" onchange="addFiles([])" ${i===linkedDoc?'checked':''}> ${esc(S.docs[i].name)}</label>`).join('')}</div>`:''
 dialog(append?'追加到 '+c.name:'上传课件',`<div id="quickImport">
  <label class="quickDrop" for="file" ondragover="event.preventDefault()" ondrop="event.preventDefault();addFiles(event.dataTransfer.files)">
   ${ico('FolderOpen',25)}<b>拖入课件，或点击选择</b><small>同一门课可多选 PDF、PPTX，单份 ≤ 100 MB</small>
   <input type="file" id="file" multiple accept=".pptx,.pdf" onchange="addFiles(this.files)" aria-label="选择课件">
  </label>
  <div id="queue" aria-live="polite"></div>
  <details id="uploadGoal">
   <summary>这次想学到哪？<span id="uploadGoalSummary" class="cut"></span></summary>
   ${goalFields('goal','custom')}
  </details>
  ${field('考试时间（选填）','quickExam',append?c.exam||'':'','datetime-local')}
  <details id="quickMore"><summary>更多选项<span id="quickSummary" class="cut"></span></summary>
   <div class="quickOptions">${existing}${identity}</div>
  </details>
  <div class="quickActions">
   <div class="quickRoute"><small id="quickNotice" aria-live="polite"></small><button class="pill" id="quickModel" onclick="modelSettings()" hidden>模型设置</button></div>
   <button class="p" id="quickSubmit" onclick="upload(${append})" aria-describedby="quickNotice">上传并制定学习计划</button>
  </div>
  <div id="quickProgress" hidden tabindex="-1">
   <div role="status" aria-atomic="true"><b id="uploadStatus"></b><span class="cut" id="uploadName"></span><small id="uploadNext"></small></div>
   <button id="stopUpload" class="pill">停止导入</button>
  </div>
 </div>`)
 const form=$('quickImport')
 form.owner=append?k:'home'
 form.originRoom=k
 form.appending=append
 form.issues=new Map()
 form.goalFields=bindGoalFields($('uploadGoal'))
 form.goalFields.preset.addEventListener('change',quickSummary)
 form.oninput=()=>{
  $('err').textContent=''
  form.classList.remove('stopped')
  quickSummary()
 }
 if(append&&c.due)$('quickExam').min=c.due+'T00:00'
 function setRoute(current){
  const {model,providerLabel}=current,online=!!model&&!current.sample
  form.online=online
  form.shareLearningEvidence=online&&!!current.requiresAI
  form.modelRevision=current.modelRevision
  $('quickModel').hidden=online||!productionLearning()
  $('quickNotice').textContent=online
    ?`Dot 会把所选课件正文、页码和你的学习要求发给 ${providerLabel} · ${model} 来备课，按量计费。${form.shareLearningEvidence?'获准跨课使用的作答摘要也可发送给模型，帮助 Dot 接着讲。你可在学习画像中调整授权。':'模型会用学习进度摘要制定计划。'}原件、图片、跨课原题、答案和私聊留在本机。`
    :productionLearning()?'连接模型后即可上传并备课。':''
  quickSummary()
 }
 form.setRoute=setRoute
 setRoute(S)
 addFiles(files)
 $(batch.length&&!$('quickSubmit').disabled?'quickSubmit':'file').focus({preventScroll:true})
}
function courseNameFromFiles(names,rooms){
 if(!names.length)return ''
 const stems=names.map(n=>n.replace(/\.[^.]+$/,'').trim()||'新课程')
 const clean=s=>s.replace(/^[-_.\s、]+|[-_.\s、]+$/g,'')
 const titles=stems.map(s=>clean(s.replace(/^(?:第\s*)?\d+\s*[章节讲](?:\s*[-_.、])?|^\d+[-_.、\s]+/u,'')))
 let shared=titles[0]
 for(const title of titles.slice(1)){
  let n=0
  while(n<shared.length&&shared[n]===title[n])n++
  shared=shared.slice(0,n)
 }
 const common=clean(shared.replace(/(?:第\s*\d*|\d+)[章节讲]?\s*$/u,''))
 const title=clean(titles[0].replace(/(?:第\s*\d+\s*[章节讲]|[-_\s]+\d+).*$/u,''))
 const base=Array.from(common.length>=2&&titles.length>1?common:title||titles[0]||stems[0]).slice(0,40)
 const used=new Set(Object.entries(rooms).filter(([id])=>id!=='home').map(([,r])=>r.name))
 let name=base.join('')
 for(let i=2;used.has(name);i++){
  const suffix=`（${i}）`
  name=base.slice(0,40-suffix.length).join('')+suffix
 }
 return name
}
function quickSummary(){
 const linked=Array.from(document.querySelectorAll('#quickImport [name=existing]:checked'),el=>S.docs[el.value])
 const selected=linked.length
 $('quickSummary').textContent=[$('subject')?.value.trim(),selected?'已关联 '+selected+' 份':''].filter(Boolean).join(' · ')
 const form=$('quickImport'), goal=form.goalFields.selection()
 const linkedPresets=linked.map(doc=>doc?.goal)
 const recommended=batch.length
  ?(batch.every(f=>/\.pptx$/i.test(f.name))&&linkedPresets.every(preset=>preset==='points')?'points':null)
  :(selected&&S.goalPresets[linkedPresets[0]]&&linkedPresets.every(preset=>preset===linkedPresets[0])?linkedPresets[0]:null)
 const auto=recommended?'推荐 · '+S.goalPresets[recommended].label:'按材料推荐'
 form.goalFields.preset.options[0].textContent=auto
 $('uploadGoalSummary').textContent=(goal.preset==='auto'?auto:S.goalPresets[goal.preset]?.label||'自己写')+
  (goal.detail&&goal.preset?' · 已补充':'')
 $('quickSubmit').disabled=(!batch.length&&!selected)||(productionLearning()&&!$('quickImport').online)
}
function addFiles(fs){
 if(busy||!$('quickImport'))return
 if(fs.length)$('err').textContent=''
 batch.push(...Array.from(fs).sort((a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true,sensitivity:'base'})))
 $('file').value=''
 const subject=$('subject')
 if(subject&&(!subject.value.trim()||subject.value===subject.dataset.suggested)){
  const names=batch.map(f=>f.name).concat(Array.from(document.querySelectorAll('[name=existing]:checked'),el=>S.docs[el.value].name))
  subject.value=subject.dataset.suggested=courseNameFromFiles(names,S.rooms)
 }
 quickSummary()
 $('queue').innerHTML=(batch.length>1?`<small>${batch.length} 份课件</small>`:'')+batch.map((f,i)=>{
  const issue=$('quickImport').issues.get(f)
  const move=(label,step)=>`<button class="pill" aria-label="${label}第 ${i+1} 份课件" data-step="${step}" onclick="moveDeck(${i},${step})">${label}</button>`
  return `<div class="batchRow"><span class="cut" title="${esc(f.name)}">${i+1}　${esc(f.name)}</span>${i?move('上移',-1):''}${i<batch.length-1?move('下移',1):''}${move('移除',0)}</div>${issue?`<small class="quickIssue">${esc(issue)}</small>`:''}`
 }).join('')
}
function moveDeck(i,step){
 if(busy)return
 const [file]=batch.splice(i,1)
 if(step)batch.splice(i+step,0,file)
 else $('quickImport').issues.delete(file)
 $('err').textContent=''
 addFiles([])
 const row=$('queue').querySelectorAll('.batchRow')[Math.min(i+step,batch.length-1)]
 const target=row?.querySelector(`[data-step="${step}"]`)||row?.querySelector('button')||$('file')
 target.focus()
}
async function lib(op,a){let r=await pywebview.api.library(op,a);if(r.error)throw Error(r.error);return r.value}
async function upload(append){
 const form=$('quickImport')
 if(busy||pending||!form||!$('modal').open||form.appending!==append||form.originRoom!==k)return
 const owner=form.owner,subject=$('subject'),ids=Array.from(form.querySelectorAll('[name=existing]:checked'),x=>x.value)
 const errors=[],omitted=[],loaded=[]
 if(!batch.length&&!ids.length)return info('请选择课件。')
 const autoName=subject&&(!subject.value.trim()||subject.value===subject.dataset.suggested)
 const name=subject?.value.trim()
 const exam=$('quickExam'),date=exam.value
 if(!exam.reportValidity())return
 const goal=form.goalFields.selection()
 if(!goal.preset&&!goal.detail){
  $('uploadGoal').open=true
  form.goalFields.focus()
  return info('请写下自己的学习目标，或选择一个预设。')
 }
 const opts={goal:goal.preset||'custom',custom:goal.preset?'':goal.detail,
             goal_detail:goal.preset?goal.detail:'',minutes:30,start:S.today}
 const args={k:owner,ids,nickname:$('teacherName')?.value.trim()||'',avatar:+($('avatarIndex')?.value||0),
             quick:true,cloud:form.online,modelRevision:form.modelRevision,
             shareLearningEvidence:form.shareLearningEvidence,learningGoal:goal}
 if(date&&(!append||date!==exam.defaultValue))args.exam=date
 const progress=$('quickProgress'),stop=$('stopUpload')
 const elements=Array.from($('modal').querySelectorAll('button:enabled:not(#stopUpload),select:enabled,input:enabled,textarea:enabled'))
 let stopped=false,retryFocus=$('quickSubmit')
 const stage=(msg,file='',next='导入后，Dot 会在对话中更新学习计划的进度。扫描页可能需要较长时间。')=>{
  $('uploadStatus').textContent=msg
  $('uploadName').textContent=$('uploadName').title=file
  $('uploadNext').textContent=next
 }
 stop.onclick=()=>{
  stopped=stop.disabled=true
  stage('等待当前文件处理完毕后停止','', '不会继续处理其他文件，也不会发送给模型。')
 }
 progress.onkeydown=e=>{
  if(e.key==='Escape'&&!stop.hidden){e.preventDefault();stop.click()}
 }
 form.issues.clear()
 form.classList.remove('stopped')
 $('err').textContent=''
 busy=true;status()
 elements.forEach(x=>x.disabled=true)
 try{
  if(!(await flushDraft()))return
  const current=await rpc('get')
  if((args.cloud&&current.modelRevision!==args.modelRevision)||(productionLearning()&&!current.model)){
   form.setRoute(current)
   return info('模型设置已变化，请核对下方说明后再提交。')
  }
  const owners=new Map(Object.entries(current.rooms).flatMap(([room,r])=>r.ids.map(id=>[id,room])))
  if(ids.some(id=>!current.docs[id]||owners.has(id)))return info('所选材料已变更，请重新打开上传窗口。')
  const associated=ids.map(id=>current.docs[id].name)
  if(!append){
   args.name=name
   if(!autoName&&(Array.from(name).length>40||Object.entries(current.rooms).some(([id,r])=>id!=='home'&&r.name===name))){
    $('quickMore').open=true
    retryFocus=subject
    return info('请在更多选项里修改课程名称，或在同名课程中追加。')
   }
  }
  $('quickMore').open=false
  progress.hidden=stop.hidden=stop.disabled=false
  progress.focus()
  for(const [i,f] of batch.entries()){
   let transfer=''
   try{
    if(!f.size||f.size>104857600)throw Error('文件为空或超过 100 MB')
    if(!/\.(pdf|pptx)$/i.test(f.name))throw Error('请另存为 PDF 或 PPTX。')
    const counter=`${i+1} / ${batch.length}`
    for(let n=0;n<f.size;n+=524288){
     if(n%4194304===0)stage('读取文件 · '+counter+(f.size>4194304?' · '+Math.floor(100*n/f.size)+'%':''),f.name)
     const str=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result.split(',')[1]);r.onerror=()=>no(Error('无法读取文件'));r.readAsDataURL(f.slice(n,n+524288))})
     if(stopped)break
     transfer=await lib('chunk',{segment:str,first:!n,transfer,offset:n})
     if(stopped)break
    }
    if(stopped)break
    stage('正在本机解析 · '+counter,f.name)
    const r=await lib('import',{name:f.name,opts,transfer,size:f.size})
    transfer=''
    const assigned=owners.get(r.id)
    if(assigned||ids.includes(r.id)){
     const reason=assigned?'已归入「'+current.rooms[assigned].name+'」，可在原课程继续学习。':'本批重复文件'
     form.issues.set(f,reason)
     omitted.push(f.name+' · '+reason)
    }else{
     loaded.push(f.name)
     ids.push(r.id)
    }
   }catch(e){
    const reason=e.message?.startsWith('文件内容与扩展名不符')?'文件内容与扩展名不符，请另存为 PDF 或 PPTX。':e.message||'无法读取文件。'
    form.issues.set(f,reason)
    errors.push(f.name+' · '+reason)
   }finally{
    if(transfer)await lib('discardUpload',{transfer}).catch(()=>{})
   }
   if(stopped)break
  }
  if(stopped){
   form.classList.add('stopped')
   const kept=loaded.length?`已解析的 ${loaded.length} 份课件留在本机材料库。`:''
   return info('已停止，未发送给模型。'+kept+'可直接重新提交。')
  }
  if(!ids.length){
   retryFocus=$('file')
   return info('没有新增课件，请移除或重新选择。')
  }
  if(!form.isConnected||form.originRoom!==k||!$('modal').open)return
  if(autoName)args.name=courseNameFromFiles([...loaded,...associated],current.rooms)
  stop.hidden=true
  stage('正在为课程添加课件','',`${ids.length} 份课件已就绪。即将在对话中显示备课进度。`)
  await run('enroll',{...args,notes:[...omitted,...errors]})
  if(!$('modal').open){
   batch=[]
   form.issues.clear()
   const card=$('preparationCard')
   if(card){card.tabIndex=-1;card.focus({preventScroll:true})}
  }
 }catch(e){
  info((e.message||'导入未完成。')+(loaded.length?' 已解析的课件留在本机材料库，处理后可再次提交。':''))
 }finally{
  progress.hidden=true
  busy=false;status();elements.forEach(x=>x.disabled=false)
  if(form.isConnected&&$('modal').open){
   addFiles([])
   retryFocus.focus({preventScroll:retryFocus===$('quickSubmit')})
  }
 }
}

async function follow(){
 let x=await rpc('windows')
 dialog('跟我看窗口',`<p>仅在本机识别所选演示窗口中的文字并持续匹配页码，不保存画面，不发送给模型。请使用独立演示窗口；标题变化会中止授权。</p><label>关联材料<select id="wd">${c.ids.filter(i=>S.docs[i]).map(i=>`<option value="${i}" ${i==c.next?.doc?'selected':''}>${esc(S.docs[i].name)}</option>`).join('')}</select></label>${x.items.length?'<label>指定 PowerPoint 或 WPS 演示窗口<select id="wi">'+x.items.map((t,i)=>`<option value="${i}">${esc(t)}</option>`).join('')+'</select></label>'+btn('授权本次跟课',"run('followStart',{grant:'"+x.grant+"',index:+$('wi').value,doc:$('wd').value})",'Eye','p'):'<div class="note">未找到支持的演示窗口。请打开课件后刷新。</div>'}${btn('重新查找','follow()','RefreshCw')}`)
}
