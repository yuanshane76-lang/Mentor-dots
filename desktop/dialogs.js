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
 let x=S.settings
 dialog('安排全科时间',`<p>只填写可用的时间段，所有学科共用。已过去的时段不再使用。临时指定今天的分钟数可从当前空闲时刻重新计算。</p><div class="grid">${field('每天从','start',x.start,'time')}${field('可用分钟','minutes',x.minutes,'number')}</div>${field('仅今天可用分钟（可留空）','today','','number')}<label>指定日期替换每日空档，每行一条<textarea id="exceptions" placeholder="2027-01-02 20:00 30">${esc(x.exceptions)}</textarea></label><small>日期、开始时间、分钟数用空格分开。0 分钟代表休息日。确认前原课表保持不变。</small>${btn('生成待确认方案',"run('draft',{start:$('start').value,minutes:+$('minutes').value,today:$('today').value===''?null:+$('today').value,exceptions:$('exceptions').value}).then(review)",'ListChecks','p')}`)
}
function course(){if(k=='home')return;dialog(c.name+' · 学习节点',outlineEntry(true)+field('考试时间（可留空）','exam',c.exam,'datetime-local')+field('首轮完成日期','due',c.due,'date')+field('考试范围与学习目标（供老师讲解参考）','scope',c.scope) +`<label><input type="checkbox" id="combine" ${c.combine?'checked':''}> 合并排课中跨讲重复的纯文字页</label><small>仅合并正文、目标与任务一致的 PPTX 页面。不会代替勾选完成，也不会合并复测。</small><b>纳入排课的材料</b>`+c.ids.filter(i=>S.docs[i]).map(i=>'<label><input type="checkbox" name="scopeDoc" value="'+i+'" '+((c.excluded||[]).includes(i)?'':'checked')+'>'+esc(S.docs[i].name)+'</label>').join('')+'<small>保存会使待确认的旧方案失效，已确认安排保持不变。</small>'+btn('确认保存',"saveCourse(false)",'Check','p')+btn('保存并查看知识体系',"saveCourse(true)",'BookMarked'))}
async function saveCourse(open){
 const preview=$('previewMap')?.checked
 await run('course',{exam:$('exam').value,due:$('due').value,scope:$('scope').value,combine:$('combine').checked,excluded:Array.from(document.querySelectorAll('[name=scopeDoc]:not(:checked)'),x=>x.value)})
 if($('modal').open)return
 if(open||preview)await courseMap()
 if(preview)await openBuilder()
}
function pick(id){dialog('定位到课件页',field(esc(S.docs[id].name)+' · 共 '+S.docs[id].count+' 页','pn',c.next?.doc==id?c.next.page:1,'number')+btn('切换到这一页',"run('select',{doc:'"+id+"',page:+$('pn').value})",'Check','p')+btn('打开阅读',"run('visit',{doc:'"+id+"',page:+$('pn').value})",'BookOpen'))}
function read(){if(c.next)return run('visit',c.next);if(c.ids.find(i=>S.docs[i]))pick(c.ids.find(i=>S.docs[i]));else enroll(true)}
function more(){dialog('会话管理',btn('学习画像','openPortrait(k)','ChartNoAxesCombined')+btn('模型设置','modelSettings()','SlidersHorizontal')+btn('修改称呼和头像','editTeacher()','Pencil')+btn('材料与学习空间',"run('open',{mode:'study'})",'FolderOpen')+(k=='home'?'':btn('学习档案','profile()')+btn('考试节点','course()')+btn('跟我看窗口','follow()')+btn('知识点与复习','mastery()'))+btn(c.mute?'恢复老师消息':'静音这位老师',"run('mute')")+btn(S.silent==S.today?'恢复今日通知':'今天别催',"run('quiet')")+(k!='home'?btn('20 分钟后再提醒我',"run('later')")+btn('作答记录','evidence()')+btn(c.archive?'恢复课程':'归档课程',"run('archive')"):'')+btn('桌面与提醒','prefs()')+btn('清除本会话和作答记录',"if(confirm('清除本会话的消息、草稿、学习档案、作答及该科交互实验记录？保留课程材料和考试日期。'))run('clear')"))}

function prefs(){
 let x=S.settings;dialog('桌面与提醒',btn('模型设置','modelSettings()','SlidersHorizontal')+`<small>${S.background?'托盘已就绪':'托盘准备中'} · ${esc(S.shortcut)} · ${esc(S.model||'离线学习')}</small><p>关闭窗口后 Mentor-dots 留在系统托盘。完全退出或关机期间不会发送消息。</p>${S.startup===undefined?'':btn(S.startup?'关闭开机启动':'开机启动并最小化到托盘',"run('startup',{value:!S.startup})",'House')}<div class="grid">${field('静默开始','quiet',x.quiet,'time')}${field('静默结束','wake',x.wake,'time')}${field('每日通知上限','limit',x.limit,'number')}${field('小窗快捷键 Ctrl + Alt +','key',x.hotkey)}</div><label><input type="checkbox" id="enabled" ${x.enabled?'checked':''}> 老师主动检查</label><label><input type="checkbox" id="alerts" ${x.alerts?'checked':''}> 桌面通知（需系统允许，间隔至少 60 分钟）</label>${btn('保存设置',"run('settings',{enabled:$('enabled').checked,alerts:$('alerts').checked,quiet:$('quiet').value,wake:$('wake').value,limit:+$('limit').value,hotkey:$('key').value.toUpperCase()})",'Check','p')}${btn('完全退出 Mentor-dots',"rpc('quit')")}`)
}
function enroll(append=false,files=[]){
 if(busy||pending)return
 batch=[]
 const used=new Set(Object.values(S.rooms).flatMap(r=>r.ids))
 const available=Object.keys(S.docs).filter(id=>!used.has(id))
 const identity=append?'':`<label>课程名称<input id="subject" maxlength="40" placeholder="根据文件名自动填写" oninput="quickSummary()"></label>
  <label>老师称呼<input id="teacherName" maxlength="12" placeholder="自动分配"></label>
  ${avatarPicker(1+(Object.keys(S.rooms).length-1)%4)}`
 const existing=available.length?`<div class="quickExisting"><b>关联已有材料</b>${available.map(i=>`<label><input type="checkbox" name="existing" value="${esc(i)}" onchange="addFiles([])"> ${esc(S.docs[i].name)}</label>`).join('')}</div>`:''
 dialog(append?'追加到 '+c.name:'上传课件',`<div id="quickImport">
  <label class="quickDrop" for="file" ondragover="event.preventDefault()" ondrop="event.preventDefault();addFiles(event.dataTransfer.files)">
   ${ico('FolderOpen',25)}<b>拖入课件，或点击选择</b><small>同一门课可多选 PDF、PPTX</small>
   <input type="file" id="file" multiple accept=".pptx,.pdf" onchange="addFiles(this.files)" aria-label="选择课件">
  </label>
  <div id="queue" aria-live="polite"></div>
  ${field('考试时间（选填）','quickExam',append?c.exam||'':'','datetime-local')}
  <details id="quickMore"><summary>更多选项<span id="quickSummary" class="cut"></span></summary>
   <div class="quickOptions">${existing}${identity}
    <label>学习目标<select id="goal" onchange="$('custom').hidden=this.value!=='custom'"><option value="auto">自动 · 课件逐点 / 论文速览</option><option value="points">逐点学习</option><option value="overview">论文速览</option><option value="exam">考前自测</option><option value="custom">自定义</option></select></label>
    <input id="custom" hidden maxlength="400" placeholder="输入学习目标" aria-label="自定义学习目标">
   </div>
  </details>
  <div class="quickActions">
   <div class="quickRoute"><small id="quickNotice"></small><label for="quickLocal"><input type="checkbox" id="quickLocal">仅本地</label></div>
   <button class="p" id="quickSubmit" onclick="upload(${append})" aria-describedby="quickNotice">上传并制定教学计划</button>
  </div>
 </div>`)
 const form=$('quickImport')
 form.owner=append?k:'home'
 form.originRoom=k
 form.appending=append
 function setRoute(current){
  const {model,providerLabel}=current,online=!!model&&!current.sample
  form.online=online
  form.modelRevision=current.modelRevision
  $('quickLocal').checked=!online
  $('quickLocal').disabled=!online
  $('quickLocal').onchange=()=>{
   $('quickNotice').textContent=$('quickLocal').checked?'仅在本机解析和排课。':`本次所选课件正文将发送给 ${providerLabel} · ${model}，按量计费。`
  }
  $('quickLocal').onchange()
 }
 form.setRoute=setRoute
 setRoute(S)
 addFiles(files)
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
 const used=new Set(Object.values(rooms).map(r=>r.name))
 let name=base.join('')
 for(let i=2;used.has(name);i++){
  const suffix=`（${i}）`
  name=base.slice(0,40-suffix.length).join('')+suffix
 }
 return name
}
function quickSummary(){
 const selected=document.querySelectorAll('#quickImport [name=existing]:checked').length
 $('quickSummary').textContent=[$('subject')?.value.trim(),selected?'已关联 '+selected+' 份':''].filter(Boolean).join(' · ')
 $('quickSubmit').disabled=!batch.length&&!selected
}
function addFiles(fs){
 if(busy||!$('quickImport'))return
 batch.push(...Array.from(fs).sort((a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true,sensitivity:'base'})))
 $('file').value=''
 const subject=$('subject')
 if(subject&&(!subject.value.trim()||subject.value===subject.dataset.suggested)){
  const names=batch.map(f=>f.name).concat(Array.from(document.querySelectorAll('[name=existing]:checked'),el=>S.docs[el.value].name))
  subject.value=subject.dataset.suggested=courseNameFromFiles(names,S.rooms)
 }
 quickSummary()
 $('queue').innerHTML=(batch.length>1?`<small>${batch.length} 份课件</small>`:'')+batch.map((f,i)=>`<div class="batchRow"><span class="cut" title="${esc(f.name)}">${i+1}　${esc(f.name)}</span>${i?btn('上移','moveDeck('+i+',-1)','','pill'):''}${i<batch.length-1?btn('下移','moveDeck('+i+',1)','','pill'):''}${btn('移除','batch.splice('+i+',1);addFiles([])','','pill')}</div>`).join('')
}
function moveDeck(i,step){
 if(busy)return
 batch.splice(i+step,0,batch.splice(i,1)[0]);addFiles([])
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
 const opts={goal:$('goal').value,custom:$('custom').value.trim(),minutes:30,start:S.today}
 if(opts.goal==='custom'&&!opts.custom){
  $('quickMore').open=true;$('custom').hidden=false;$('custom').focus()
  return info('请填写自定义学习目标，或选择自动。')
 }
 const args={k:owner,ids,nickname:$('teacherName')?.value.trim()||'',avatar:+($('avatarIndex')?.value||0),
             quick:true,cloud:form.online&&!$('quickLocal').checked,modelRevision:form.modelRevision}
 if(date&&(!append||date!==exam.defaultValue))args.exam=date
 const elements=Array.from($('modal').querySelectorAll('button:enabled,select:enabled,input:enabled'))
 const spinner=msg=>{$('err').textContent='';$('queue').innerHTML=`<div id="uploadStatus" role="status">${esc(msg)}</div>`}
 busy=true;status()
 elements.forEach(x=>x.disabled=true)
 try{
  if(!(await flushDraft()))return
  const current=await rpc('get')
  if(args.cloud&&current.modelRevision!==args.modelRevision){
   form.setRoute(current)
   return info('模型已切换，请核对上方服务后再上传。')
  }
  const owners=new Map(Object.entries(current.rooms).flatMap(([room,r])=>r.ids.map(id=>[id,room])))
  if(ids.some(id=>!current.docs[id]||owners.has(id)))return info('所选材料已变更，请重新打开上传窗口。')
  const associated=ids.map(id=>current.docs[id].name)
  if(!append){
   args.name=name
   if(!autoName&&(Array.from(name).length>40||Object.values(current.rooms).some(r=>r.name===name))){
    $('quickMore').open=true
    return info('请在更多选项里修改课程名称，或在同名课程中追加。')
   }
  }
  $('quickMore').open=false
  for(const [i,f] of batch.entries()){
   let transfer=''
   try{
    if(!f.size||f.size>104857600)throw Error('文件为空或超过 100 MB')
    if(!/\.(pdf|pptx)$/i.test(f.name))throw Error('请另存为 PDF 或 PPTX。')
    const prefix=`${i+1} / ${batch.length}　${f.name}`
    for(let n=0;n<f.size;n+=524288){
     if(n%4194304===0)spinner(prefix+' · 读取 '+Math.floor(100*n/f.size)+'%')
     const str=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result.split(',')[1]);r.onerror=()=>no(Error('无法读取文件'));r.readAsDataURL(f.slice(n,n+524288))})
     transfer=await lib('chunk',{segment:str,first:!n,transfer,offset:n})
    }
    spinner(prefix+' · 正在读取课件')
    const r=await lib('import',{name:f.name,opts,transfer,size:f.size})
    const assigned=owners.get(r.id)
    if(assigned||ids.includes(r.id)){
     omitted.push(f.name+' · '+(assigned?'已归入「'+current.rooms[assigned].name+'」':'本批重复文件'))
     continue
    }
    loaded.push(f.name)
    ids.push(r.id)
   }catch(e){
    if(transfer)await lib('discardUpload',{transfer}).catch(()=>{})
    errors.push(f.name+' · '+e.message)
   }
  }
  if(!ids.length){info([...omitted,...errors].join('；')||'请选择材料');return}
  if(!form.isConnected||form.originRoom!==k||!$('modal').open)return
  if(autoName)args.name=courseNameFromFiles([...loaded,...associated],current.rooms)
  spinner('课件已接收，正在交给老师…')
  await run('enroll',{...args,notes:[...omitted,...errors]})
  if(!$('modal').open)batch=[]
 }finally{
  busy=false;status();elements.forEach(x=>x.disabled=false)
  if(form.isConnected&&$('modal').open){
   $('quickLocal').disabled=!form.online
   addFiles([])
  }
 }
}

async function follow(){
 let x=await rpc('windows')
 dialog('跟我看窗口',`<p>仅在本机识别所选演示窗口中的文字并持续匹配页码，不保存画面，不发送给模型。请使用独立演示窗口；标题变化会中止授权。</p><label>关联材料<select id="wd">${c.ids.filter(i=>S.docs[i]).map(i=>`<option value="${i}" ${i==c.next?.doc?'selected':''}>${esc(S.docs[i].name)}</option>`).join('')}</select></label>${x.items.length?'<label>指定 PowerPoint 或 WPS 演示窗口<select id="wi">'+x.items.map((t,i)=>`<option value="${i}">${esc(t)}</option>`).join('')+'</select></label>'+btn('授权本次跟课',"run('followStart',{grant:'"+x.grant+"',index:+$('wi').value,doc:$('wd').value})",'Eye','p'):'<div class="note">未找到支持的演示窗口。请打开课件后刷新。</div>'}${btn('重新查找','follow()','RefreshCw')}`)
}
