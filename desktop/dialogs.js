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
 batch=[]
 const used=Object.values(S.rooms).flatMap(r=>r.ids),available=Object.keys(S.docs).filter(id=>!used.includes(id))
 dialog(append?'追加到 '+c.name:'创建学科老师',`${append?'':field('课程名称','subject')+field('老师称呼（留空自动分配）','teacherName')+avatarPicker(1+(Object.keys(S.rooms).length-1)%4)}<div class="card tone" ondragover="event.preventDefault()" ondrop="event.preventDefault();addFiles(event.dataTransfer.files)">拖入同科课件或选择文件<input type="file" id="file" multiple accept=".pptx,.pdf" onchange="addFiles(this.files)"><small>支持多份 PPTX、PDF。自动按文件名排序，建立可回查原页的中英知识体系。图片页会先尝试本机 OCR。</small></div><div id="queue"></div>${available.length?'<b>关联已有材料</b>'+available.map(i=>`<label><input type="checkbox" name="existing" value="${i}"> ${esc(S.docs[i].name)}</label>`).join(''):''}<select id="goal"><option value="auto">自动 · 课件逐点 / 论文速览</option><option value="points">逐点学习</option><option value="overview">论文速览</option><option value="exam">考前自测</option><option value="custom">自定义</option></select><input id="custom" placeholder="自定义目标时填写"><small>已有材料保留原目标和进度。追加后重新核对术语与引用，来源变化的 AI 校订需重做。</small>${btn(append?'确认追加':'创建老师','upload('+append+')','Plus','p')}`)
 addFiles(files)
}
function addFiles(fs){
 if(busy)return
 batch.push(...Array.from(fs).sort((a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true,sensitivity:'base'})))
 if($('file'))$('file').value=''
 if($('subject')&&!$('subject').value&&batch.length)$('subject').value=batch[0].name.replace(/\.[^.]+$/,'').replace(/[-_ ]*第?\d+[章节讲]?.*$/,'').trim()||batch[0].name.split('.')[0]
 $('queue').innerHTML=(batch.length?`<small>${batch.length} 份文件 · 可调整讲次顺序</small>`:'')+batch.map((f,i)=>`<div class="batchRow"><span class="cut" title="${esc(f.name)}">${i+1}　${esc(f.name)}</span>${i?btn('上移','moveDeck('+i+',-1)','','pill'):''}${i<batch.length-1?btn('下移','moveDeck('+i+',1)','','pill'):''}${btn('移除','batch.splice('+i+',1);addFiles([])','','pill')}</div>`).join('')
}
function moveDeck(i,step){
 if(busy)return
 batch.splice(i+step,0,batch.splice(i,1)[0]);addFiles([])
}
async function lib(op,a){let r=await pywebview.api.library(op,a);if(r.error)throw Error(r.error);return r.value}
async function upload(append){
 if(busy||pending)return
 const owner=append?k:'home',name=$('subject')?.value.trim(),ids=Array.from(document.querySelectorAll('[name=existing]:checked'),x=>x.value)
 const errors=[],omitted=[],reused=[],failed=[]
 if(!append&&(!name||name.length>40||Object.values(S.rooms).some(r=>r.name===name)))return info('请填写 40 字以内且未使用的课程名，或在原课程中追加。')
 const opts={goal:$('goal').value,custom:$('custom').value.trim(),minutes:30,start:S.today}
 if(opts.goal==='custom'&&!opts.custom)return info('请先填写自定义学习目标。')
 busy=true
 const elements=$('modal').querySelectorAll('button,select,input')
 elements.forEach(x=>x.disabled=true)
 const spinner=msg=>{$('err').textContent='';$('queue').innerHTML=`<div id="uploadStatus" role="status">${esc(msg)}</div>`}
 try{
  if(!(await flushDraft()))return
  const current=await rpc('get')
  const owners=new Map(Object.entries(current.rooms).flatMap(([room,r])=>r.ids.map(id=>[id,room])))
  for(const [i,f] of batch.entries()){
   let transfer=''
   try{
    if(!f.size||f.size>104857600)throw Error('文件为空或超过 100 MB')
    if(!/\.(pdf|pptx)$/i.test(f.name))throw Error('请到学习空间用云解析导入旧版 PPT，或另存为 PPTX。')
    const prefix=`${i+1} / ${batch.length}　${f.name}`
    for(let n=0;n<f.size;n+=524288){
     if(n%4194304===0)spinner(prefix+' · 读取 '+Math.floor(100*n/f.size)+'%')
     const str=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result.split(',')[1]);r.onerror=()=>no(Error('无法读取文件'));r.readAsDataURL(f.slice(n,n+524288))})
     transfer=await lib('chunk',{segment:str,first:!n,transfer,offset:n})
    }
    spinner(prefix+' · 提取正文，检查图片页')
    const r=await lib('import',{name:f.name,opts,transfer,size:f.size})
    const assigned=owners.get(r.id)
    if(assigned||ids.includes(r.id)){
     omitted.push(f.name+' · '+(assigned?'已归入「'+current.rooms[assigned].name+'」':'本批重复文件'))
     continue
    }
    if(r.duplicate)reused.push(f.name+' · 复用库内计划与原目标，未重新解析')
    ids.push(r.id)
   }catch(e){
    if(transfer)await lib('discardUpload',{transfer}).catch(()=>{})
    errors.push(f.name+' · '+e.message);failed.push(f)
   }
  }
  if(!ids.length){info([...omitted,...errors].join('；')||'请选择材料');return}
  spinner('整理 '+ids.length+' 份材料的知识点、别名与原页…')
  await run('enroll',{k:owner,name,ids,nickname:$('teacherName')?.value||'',avatar:+($('avatarIndex')?.value||0)})
  if($('modal').open&&$('queue'))return
  batch=[]
  if(errors.length||omitted.length||reused.length){
   batch=failed
   dialog('导入结果',`<b>已关联 ${ids.length} 份 · 跳过 ${omitted.length} 份 · 失败 ${errors.length} 份</b>${[...errors,...omitted,...reused].map(t=>'<small>'+esc(t)+'</small>').join('')}${failed.length?btn('仅重试失败文件','enroll(true,batch)'):''}${btn('课程知识体系','courseMap()','BookOpen','p')}${btn('设置学习节点','course()')}`)
  }else if(!append)course()
  else await courseMap()
 }finally{
  busy=false;status();elements.forEach(x=>x.disabled=false)
  if($('queue'))addFiles([])
 }
}

async function follow(){
 let x=await rpc('windows')
 dialog('跟我看窗口',`<p>仅在本机识别所选演示窗口中的文字并持续匹配页码，不保存画面，不发送给模型。请使用独立演示窗口；标题变化会中止授权。</p><label>关联材料<select id="wd">${c.ids.filter(i=>S.docs[i]).map(i=>`<option value="${i}" ${i==c.next?.doc?'selected':''}>${esc(S.docs[i].name)}</option>`).join('')}</select></label>${x.items.length?'<label>指定 PowerPoint 或 WPS 演示窗口<select id="wi">'+x.items.map((t,i)=>`<option value="${i}">${esc(t)}</option>`).join('')+'</select></label>'+btn('授权本次跟课',"run('followStart',{grant:'"+x.grant+"',index:+$('wi').value,doc:$('wd').value})",'Eye','p'):'<div class="note">未找到支持的演示窗口。请打开课件后刷新。</div>'}${btn('重新查找','follow()','RefreshCw')}`)
}
