const $=id=>document.getElementById(id), mini=document.body.classList.contains('mini')
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
const ico=(n,size=18)=>`<svg width="${size}" height="${size}" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">${icons[n]||''}</svg>`
const btn=(label,fn,icon='',style='')=>`<button class="${style||'outline'}" onclick="${esc(fn)}">${icon?ico(icon,17):''}${esc(label)}</button>`
const iconBtn=(label,fn,icon,id='',n=18)=>`<button ${id?'id="'+id+'"':''} class="icon" title="${label}" aria-label="${label}" onclick="${esc(fn)}">${ico(icon,n)}</button>`
const field=(title,id,v='',type='text')=>`<label>${title}<input type="${type}" id="${id}" value="${esc(v)}"></label>`
const blank='<span class="spacer"></span>'
let S,k='home',c,stamp='',timer,busy=false,batch=[],tag=0,panel='',pending=''
let activeTurn=null
const officeUploads=new Map(), openTimelines=new Map()
function info(t){
 clearTimeout(timer)
 if($('modal').open)$('err').textContent=t
 else{$('toast').textContent=t;timer=setTimeout(()=>$('toast').textContent='',3500)}
}
window.onunhandledrejection=e=>info(e.reason?.message||'操作未完成，请重试')
function dialog(title,html){
 $('title').textContent=title;$('form').innerHTML=html;$('err').textContent=''
 $('modal').classList.toggle('wide',title==='调整前后对比'||title==='看图判断')
 if(!$('modal').open)$('modal').showModal()
 $('modal').scrollTop=0
}
const teacherOperations=new Set(['chat','lesson','startPrepared','teachPoint','reflect','quiz','hint','answer','reveal'])
const modelOperations=new Set([...teacherOperations,'reviewPoint','draft','other','enroll','prepareExisting','retryPreparation'])
function productionLearning(){return !!S?.requiresAI}
function ensureTeacherModel(){
 if(!productionLearning()||lessonOnline())return true
 void modelSettings('连接模型后，就可以开始学习。')
 return false
}
function userBubble(text, files=[]){
 return '<div class="mine">'+esc(text)+fileBadges(files)+'</div>'
}
function liveTurn(text='',files=[]){
 const id=Array.from(crypto.getRandomValues(new Uint32Array(4)),n=>n.toString(16).padStart(8,'0')).join('')
 const template=document.createElement('template')
 template.innerHTML=(text?userBubble(text,files):'')+
  message('<div class="liveFocus"></div><div class="liveTimeline"></div><div class="liveVisual"></div><div class="bodyText liveReply" hidden></div><small class="liveStatus" role="status">正在等待回复…</small>')
 const node=template.content.lastElementChild
 const user=text?template.content.firstElementChild:null
 const welcome=user&&$('messages').querySelector('.welcome')
 node.classList.add('liveTurn')
 if(user)user.dataset.sending=''
 if(welcome)welcome.hidden=true
 $('messages').append(template.content)
 const stream=$('stream')
 if(user)stream.scrollTop=stream.scrollHeight
 return {id,node,reply:node.querySelector('.liveReply'),status:node.querySelector('.liveStatus'),
  focus:node.querySelector('.liveFocus'),timeline:node.querySelector('.liveTimeline'),visual:node.querySelector('.liveVisual'),
  text:'',focusKey:'',timelineKey:'',visualKey:'',room:k,
  remove(){user?.remove();node.remove();if(welcome)welcome.hidden=false}}
}
function showTeacherProgress(turn, snapshot){
 if(!turn.node.isConnected||!snapshot.active)return
 if(!turn.active){turn.active=true;status()}
 if(snapshot.stale||snapshot.stopped){
  turn.reply.replaceChildren()
  turn.focus.replaceChildren()
  turn.visual.replaceChildren()
  turn.reply.hidden=true
  turn.status.hidden=false
  turn.status.textContent=snapshot.stale?'学习依据已更新，正在结束这次回复…':'正在停止…'
  return
 }
 const text=snapshot.text||'', label=snapshot.status||'正在回复'
 const box=$('stream'),atEnd=box.scrollHeight-box.scrollTop-box.clientHeight<70
 if(turn.text!==text){turn.reply.innerHTML=lessonBody(text);turn.text=text}
 turn.reply.hidden=!text
 const topic=snapshot.lessonTopic||snapshot.presentation?.topic
 const focusKey=JSON.stringify([topic,snapshot.lessonSource])
 if(turn.focusKey!==focusKey){
  turn.focus.innerHTML=topic?lessonFocus(topic,snapshot.lessonSource):''
  turn.focusKey=focusKey
 }
 const rows=snapshot.timeline||[], approach=snapshot.presentation?.approach
 const timelineKey=JSON.stringify([rows,approach],(key,value)=>key==='reasoning'?undefined:value)
 const reading=thinkingPositions(turn.timeline)
 if(turn.timelineKey!==timelineKey){
  const focus=turn.timeline.contains(document.activeElement)?document.activeElement.closest('details')?.dataset.turn:null
  turn.timeline.querySelectorAll('details[data-turn]').forEach(rememberTimeline)
  turn.timeline.innerHTML=timelineMarkup(rows,turn.id,true,approach)
  if(focus)[...turn.timeline.querySelectorAll('details[data-turn]')].find(el=>el.dataset.turn===focus)
   ?.querySelector('summary')?.focus({preventScroll:true})
  turn.timelineKey=timelineKey
 }
 for(const node of turn.timeline.querySelectorAll('.reasoningText')){
  const item=rows[Number(node.dataset.index)]
  if(item?.status!=='running')continue
  const value=thinkingText(item)
  if(node.textContent!==value)node.textContent=value
 }
 restoreThinkingPositions(turn.timeline,reading)
 const visualKey=JSON.stringify(snapshot.presentation?.figure)
 if(turn.visualKey!==visualKey){
  turn.visual.innerHTML=teachingVisual(snapshot.presentation?.figure)
  turn.visualKey=visualKey
 }
 turn.status.hidden=!!text||rows.some(row=>row.status==='running')
 if(turn.status.textContent!==label+'…')turn.status.textContent=label+'…'
 if(atEnd)box.scrollTop=box.scrollHeight
}
async function stopReply(){
 const turn=activeTurn
 if(!turn?.active||turn.stopping)return
 turn.stopping=true;status()
 try{
  if(!(await rpc('stopTeacher',{k:turn.room,clientTurn:turn.id})).stopped)turn.stopping=false
 }catch(error){turn.stopping=false;info(error.message)}
 finally{status()}
}
const rpc=async(op,a={})=>{
 let r=await pywebview.api.desk(op,{k,...a})
 if(r.error)throw Error(r.error)
 return r
}
function resizeInput(){
 const el=$('msg')
 el.style.height='auto';el.style.height=el.scrollHeight+'px'
 if($('send'))$('send').disabled=(!el.value.trim()&&!officeUploads.get(k)?.length)||busy||!!pending
}
function status(){
 $('app').classList.toggle('waiting',!!pending)
 $('chat').setAttribute('aria-busy',String(!!pending))
 const live=!!activeTurn
 if($('modeStatus'))$('modeStatus').textContent=pending&&!live?(pending==='chat'?'正在发送…':'处理中…'):''
 if($('stopReply')){$('stopReply').hidden=!activeTurn?.active;$('stopReply').disabled=!!activeTurn?.stopping}
 if($('send'))$('send').hidden=!!activeTurn?.active
 resizeInput()
}
async function run(op,a={},close=true,turn=null){
 if(pending)throw Error('上一项操作正在处理，请稍候。')
 if(modelOperations.has(op)&&!ensureTeacherModel())return
 pending=op
 const n=++tag, notify=setTimeout(status,180)
 const streaming=lessonOnline()&&teacherOperations.has(op)
 const room=k
 let activity
 if(streaming){
  turn=turn||liveTurn(op==='lesson'&&!c.quiz?a.text:'')
  activeTurn=turn
  a={...a,clientTurn:turn.id}
  const poll=async()=>{
   if(n!==tag||!pending)return
   try{
    const snapshot=await rpc('teacherActivity',{k:a.k||room,clientTurn:turn.id})
    if(n===tag&&pending)showTeacherProgress(turn,snapshot)
   }catch{}
   if(n===tag&&pending)activity=setTimeout(poll,110)
  }
  activity=setTimeout(poll,110)
 }
 try{
  if(op!=='deleteCourse'&&!(await flushAnswer()))return
  if(op==='answer'&&a.typed!=null&&answerEditor?.id===a.id)a.inputRevision=answerEditor.revision
  if(op!=='chat'&&op!=='clear'&&op!=='deleteCourse'&&!(await flushDraft()))return
  const r=await rpc(op,a)
  if(n!==tag)return
  if(r.interrupted)return false
  if(close)$('modal').close()
  switchRoom(r)
  if(['quiz','reviewPoint','visit','select','resume','lesson','startPrepared','teachPoint','reflect','draft','approve','reject'].includes(op))dismiss()
  if(op==='answer'&&a.id)discardAnswer(a.id)
  if(op==='chat'||op==='clear')syncComposer(r.rooms[k],true)
  turn?.timeline.querySelectorAll('details[data-turn]').forEach(rememberTimeline)
  S=r;paint(true)
  if(op==='archive'&&c.archive)closeLearningPane()
  if(op==='visit')void readSource({...a,task:r.readingTask})
  if(op==='lab')void showWorkspace('lab')
  if(op==='open'&&a.mode==='study')void showWorkspace('library')
  if(['quiz','resume','reviewPoint','answer','hint'].includes(op)&&$('blank'))$('blank').focus({preventScroll:true})
  return true
 }finally{
  clearTimeout(activity);clearTimeout(notify);pending='';activeTurn=null;turn?.remove();status()
 }
}
function switchRoom(state){
 if(k===state.selected)return
 if(!state.rooms[k]){
  officeUploads.delete(k)
  if(answerEditor?.room===k)discardAnswer(answerEditor.id)
 }
 closeLearningPane(false);attachedPage=null
 k=state.selected;syncComposer(state.rooms[k],true)
 dismiss()
}
async function selectRoom(id){
 if(busy||pending)return
 dismiss();$('search').value=''
 await run('seen',{k:id});($('blank')||$('msg')).focus({preventScroll:true})
}
function sign(s){return JSON.stringify([s.revision,s.activity,s.docs,s.watch,s.shortcut,s.background,s.today,s.model,s.modelRevision,s.startup])}
async function pollRooms(){
 try{await refresh()}finally{
  const running=S&&Object.values(S.rooms).some(r=>r.preparation?.phase==='running')
  setTimeout(pollRooms,running?900:2600)
 }
}
async function refresh(){
 if(busy||pending||$('modal').open)return
 let id=tag, r=await rpc('get')
 if(id!==tag||busy||pending||$('modal').open)return
 if(r.rooms[k]&&(dirty||answerEditing()))return
 if(sign(r)!==stamp){
  const first=!S
  if(first){
   if(r.sample)k=r.sample
   splitWidths=r.splitWidths||{}
  }
  if(!r.rooms[k])switchRoom(r)
  S=r;syncComposer(S.rooms[k]);paint(false)
  if(first&&!mini)($(r.sample?'blank':'msg')||$('msg')).focus()
 }
 if(document.hasFocus()&&S?.rooms[k]?.unread)await rpc('seen')
}
function identity(id){
 const r=S.rooms[id],index=Object.keys(S.rooms).indexOf(id)
 const avatar=r.avatar??(id==='home'?0:1+(index-1)%4)
 return {avatar,name:r.displayName,role:id==='home'?'学习管理助手':r.nickname?r.name:''}
}
const av=(id,size=37)=>face(identity(id).avatar,size)
function stateOf(id){
 const r=S.rooms[id]
 if(r.archive)return '已归档'
 if(S.activity?.[id])return S.activity[id]+'…'
 if(r.preparation?.phase==='running')return '正在制定学习计划…'
 if(r.mute)return '已静音'
 if(S.watch?.k===id)return S.watch.paused?'跟课已暂停':'正在跟课'
 if(id==='home')return S.proposal&&!S.proposal.automatic?'有一份学习安排建议':'跟进目标与学习进度'
 if(r.quiz)return r.quiz.stage?'等你再试一次':'等你独立作答'
 if(r.reviews.length)return r.reviews.length+' 项待复测'
 return r.ids.length+' 份材料'+(r.exam?' · '+r.exam.slice(5,10)+' 考试':'')
}
function visibleMessages(room){
 if(!productionLearning())return room.messages
 return room.messages.filter(m=>{
  if(m.mine||m.botReply||(m.preparation&&m.preparation===room.preparation?.id))return true
  return !m.reason?.startsWith('本机提示')&&!m.reason?.startsWith('本机提醒')&&
         !(m.preparation&&['已改用本地教学计划','已按课件制定学习计划'].includes(m.text))&&
         (m.action!=='review'||!!S.proposal)
 })
}
function person(id){
 const r=S.rooms[id],last=visibleMessages(r).at(-1),{name,role}=identity(id),state=stateOf(id)
 const time=last?(last.at.startsWith(S.today)?last.at.slice(11,16):last.at.slice(5,10)):''
 const phase=r.preparation?.phase
 const preparationLabel=last?.preparation&&last.preparation===r.preparation?.id&&productionLearning()
   ?({failed:'AI 备课未完成',stopped:'备课已停止',local:'等待 AI 备课'}[phase]||last.text):last?.text
 const snippet=S.activity?.[id]?state:phase==='running'?'正在制定学习计划…':r.quiz?r.quiz.q:preparationLabel||state
 return `<button class="person ${r.preparation?.phase==='running'?'planning':''} ${id===k?'active':''} ${r.unread&&id!==k?'new':''}" aria-current="${id===k}" onclick="selectRoom('${id}')" title="${esc([name,role,state].filter(Boolean).join(' · '))}">
  ${av(id,49)}<span class="pinfo"><span class="pname"><b>${esc(name)}</b>${role?'<span>'+esc(role)+'</span>':''}<time>${time}</time></span>
  <span class="subline"><span class="state">${esc(state)}</span><span class="snip">${esc(snippet)}</span></span></span></button>`
}
function roster(){
 if(!S)return
 const term=$('search').value.trim().toLowerCase()
 const ids=Object.keys(S.rooms).filter(id=>{
  const r=S.rooms[id]
  return !term||[r.name,identity(id).name,r.quiz?.q,...r.messages.map(m=>m.text),...r.ids.map(i=>S.docs[i]?.name)].some(s=>s?.toLowerCase().includes(term))
 })
 const closed=ids.filter(i=>S.rooms[i].archive),opened=$('archives')?.open||term
 $('roster').innerHTML=ids.filter(i=>!S.rooms[i].archive).map(person).join('')+
 (closed.length?`<details id="archives" ${opened?'open':''}><summary>归档课程 · ${closed.length}</summary>${closed.map(person).join('')}</details>`:'')+
 (ids.length?'':'<p class="note center">没有匹配的会话或消息</p>')
 $('nav').innerHTML=`<button class="nav" onclick="togglePanel('plan')">${ico('ListChecks',20)}学习计划<span>${S.proposal&&!S.proposal.automatic?'有安排建议':''}</span></button>
  ${btn('学习画像',"openPortrait()",'ChartNoAxesCombined','nav')}
  ${btn('学习记录',"togglePanel('records')",'BookMarked','nav')}
  ${btn('材料与学习空间',"run('open',{mode:'study'})",'FolderOpen','nav')}
  <div class="accountRow"><button class="me" onclick="prefs()">${portrait}我的空间</button>
   <button class="modelLink" onclick="modelSettings()" aria-label="模型设置" title="模型设置 · ${esc(S.model||'未连接')}">${ico('SlidersHorizontal',15)}模型设置<i aria-hidden="true" class="${S.model?'online':''}"></i></button></div>`
}
function head(){
 const home=k==='home',w=S.watch,{name,role}=identity(k)
 const starting=showWelcome()
 const switchSize=iconBtn(mini?'打开主窗口':'打开私聊小窗',"run('open',{mode:'"+(mini?'main':'mini')+"'})",'Expand')
 const map=!home&&c.ids.length
  ?`<button id="courseMapEntry" class="plain" aria-haspopup="dialog" onclick="courseMap()">${ico('Waypoints',17)}学习地图</button>`:''
 $('top').innerHTML=iconBtn('展开会话列表','fold()','PanelLeft','show',19)+
  `<button class="name" onclick="togglePanel('profile')" title="会话资料">${av(k,38)}<strong>${esc(name)}</strong>${role?'<span>'+esc(role)+'</span>':''}${ico('ChevronDown',15)}</button>${blank}
  ${map}
  <button class="plain" onclick="${home?"togglePanel('plan')":"readerFile()"}" title="${home?'学习计划':'课件'}">${ico(home?'ListChecks':'FolderOpen')}<span>${home?'学习计划':'课件'}</span></button>
  <span class="vline"></span>${iconBtn('学习记录',"togglePanel('records')",'PanelRight')}${switchSize}${iconBtn('更多','more()','Ellipsis','',20)}`
 $('bar').innerHTML=w?`${esc(S.rooms[w.k].name)} · ${esc(w.paused?'暂停中':w.status)} ${btn(w.paused?'恢复':'暂停',"run('hold')",'','pill')}${btn('停止',"run('stop')",'','pill')}`:S.silent===S.today?'今日免打扰中  '+btn('恢复通知',"run('quiet')",'','pill'):''
 if(S.sample){
  $('bar').innerHTML=sampleBanner()
  document.body.classList.add('sampling')
 }
 $('msg').disabled=false;$('msg').placeholder=starting?'想学什么？也可以先告诉 Mentor 你的目标…':'发消息给'+name+'…'
 paintAttachedPage()
 $('tools').innerHTML=iconBtn('添加','composerPlus()','Plus','',21)+
 `${home?(starting?'':btn('推荐下一步','askMentor()','Target','plain')):`<button class="plain" onclick="learnMenu()">${ico('BookOpen',16)}引导学习${ico('ChevronDown',14)}</button>`}
 ${home?'':btn('小测','practice()','Pencil','plain')}${blank}<small id="modeStatus" role="status"></small>${iconBtn('发送','send()','ArrowUp','send',21)}
 <button id="stopReply" class="icon" aria-label="停止回复" title="停止回复" onclick="stopReply()" hidden><span></span></button>`
 paintOfficeUploads()
 resizeInput()
}
async function askMentor(){
 if(busy||pending)return
 const topic=k==='home'?'':c.name
 $('modal').close()
 if(topic)await selectRoom('home')
 if(k!=='home')return
 dismiss()
 const input=$('msg')
 input.focus({preventScroll:true})
 if(input.value.trim()||officeUploads.get(k)?.length)return
 input.value=topic?`我想推进「${topic}」，现在先做什么？`:'结合我的学习目标和进度，我现在先做什么？'
 return send()
}
function learnMenu(){
 const goal=!S.sample&&!c.archive?btn('调整学习目标','learningGoal()','Target'):''
 dialog('引导学习',lessonButton('继续讲下一点','lesson',{},'p')+goal+btn('看课件','read()','BookOpen')+btn('小测与交互实验','practice()','Pencil')+btn('学习地图','courseMap()','Waypoints')+btn('知识点与复习','mastery()','History')+btn('本课学习画像','openPortrait(k)','ChartNoAxesCombined')+btn('学习档案','profile()','NotebookPen')+btn('跟我看窗口','follow()','Eye')+btn('考试节点','course()','Target')+'<small>'+(lessonOnline()?'Dot 会根据你卡住的地方和近期作答调整讲解。':'连接模型后，就可以开始学习。')+'</small>')
}

function composerPlus(){
 const current=k==='home'?btn('新建学习主题','enroll()','BookOpen'):btn('材料与原页',"$('modal').close();togglePanel('docs')",'FolderOpen')
 const lookup=!S.sample&&!officeUploads.get(k)?.length&&attachedPage?.room!==k
  ?btn('联网检索','insertSearch()','Search')+'<small>公开关键词会发给 Exa、arXiv 或 GitHub。Exa 限流时改用 Bing 搜索，Jina Reader 读取结果页。</small>':''
 dialog('添加',(S.sample?'':btn('添加对话附件','pickOfficeUploads()','Paperclip','p'))+lookup+current)
}
function insertSearch(){
 $('modal').close()
 const input=$('msg'),prefix='联网检索 '
 if(!input.value.startsWith(prefix)){
  if(input.value.length+prefix.length>input.maxLength){info('请先缩短要检索的内容。');return}
  input.value=prefix+input.value
  markDraft()
 }
 input.focus()
 input.setSelectionRange(input.value.length,input.value.length)
}
function pickOfficeUploads(){
 $('modal').close()
 $('officePicker').click()
}
function addOfficeUploads(selected){
 const files=[...selected]
 $('officePicker').value=''
 if(!files.length||busy||pending)return
 const combined=[...(officeUploads.get(k)||[]),...files]
 if(combined.length>4||combined.reduce((size,file)=>size+file.size,0)>20*1024*1024){
  info('每条消息最多可添加 4 个附件，总大小不超过 20 MB。');return
 }
 if(files.some(file=>!file.size||!/[.](pptx|docx|xlsx|pdf|png|jpe?g)$/i.test(file.name))){
  info('请选择 PPTX、DOCX、XLSX、PDF 或 PNG、JPG 文件。');return
 }
 officeUploads.set(k,combined)
 paintOfficeUploads();resizeInput();$('msg').focus({preventScroll:true})
}
function removeOfficeUpload(index){
 if(busy||pending)return
 officeUploads.set(k,(officeUploads.get(k)||[]).filter((_,i)=>i!==index))
 paintOfficeUploads();resizeInput()
}
function paintOfficeUploads(){
 const files=officeUploads.get(k)||[], box=$('officeAttachments')
 box.hidden=!files.length
 box.innerHTML=files.map((file,i)=>`<span class="fileBadge">${ico('FileText',15)}<span title="${esc(file.name)}">${esc(file.name)}</span>
  <button type="button" aria-label="移除 ${esc(file.name)}" onclick="removeOfficeUpload(${i})">${ico('X',14)}</button></span>`).join('')
}
function encodeOfficeUpload(file){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader()
  reader.onload=()=>resolve({name:file.name,data:String(reader.result).split(',',2)[1]})
  reader.onerror=()=>reject(Error('无法读取附件，请重新添加。'))
  reader.readAsDataURL(file)
 })
}
function fileBadges(files){
 return files?.length?`<div class="userFiles">${files.map(file=>`<span class="fileBadge">${ico('FileText',15)}${esc(file.name)}</span>`).join('')}</div>`:''
}
function artifactMarkup(files){
 if(!files?.length)return ''
 return `<div class="artifactList">${files.map(file=>{
  const id=JSON.stringify(file.id), size=file.size<1024?'小于 1 KB':Math.ceil(file.size/1024)+' KB'
  return `<div class="officeArtifact">${ico('FileText',20)}<div><b title="${esc(file.name)}">${esc(file.name)}</b><small>${size}</small></div>
   ${btn('打开','officeFile("openOfficeFile",'+id+')','ExternalLink','plain')}
   ${btn('另存为','officeFile("saveOfficeFile",'+id+')','Download','plain')}</div>`
 }).join('')}</div>`
}
async function officeFile(action,id){
 try{await rpc(action,{id,mini})}catch(error){info(error.message)}
}
function thoughtMarkup(approach,id){
 if(!approach)return ''
 const key=id?id+':thought':''
 return `<details class="thoughtDetail" data-turn="${esc(key)}" ${openTimelines.get(key)?'open':''} ontoggle="rememberTimeline(this)">
  <summary>讲解思路</summary><p>${lessonMarkup(approach)}</p></details>`
}
function thinkingText(item){
 if(item.reasoning)return item.reasoning
 if(item.truncated)return ''
 if(item.status==='running')return '正在等待模型返回思考内容…'
 return item.reasoning==null?'这条历史消息只记录了耗时，未保存思考内容。':'模型本次没有返回可显示的思考内容。'
}
function thinkingPositions(root){
 const positions=new Map()
 for(const node of root.querySelectorAll('.modelThinking[open] .reasoningText')){
  if(!node.clientHeight)continue
  const follow=node.scrollHeight-node.clientHeight-node.scrollTop<8
  positions.set(node.parentElement.dataset.turn,follow?'end':node.scrollTop)
 }
 return positions
}
function restoreThinkingPositions(root,positions){
 if(!positions.size)return
 for(const node of root.querySelectorAll('.modelThinking[open] .reasoningText')){
  const pos=positions.get(node.parentElement.dataset.turn)
  if(pos!==undefined)node.scrollTop=pos==='end'?node.scrollHeight:pos
 }
}
function timelineMarkup(items,id,live=false,approach){
 if(!items?.length)return thoughtMarkup(approach,id)
 const states={running:'进行中',done:'完成',failed:'失败',staged:'已登记'}
 const open=openTimelines.get(id)??live
 const calls=items.filter(item=>item.kind!=='thinking'&&item.kind!=='plan').length
 const phase=items.some(item=>item.kind==='thinking'&&item.status==='running')?'思考中':
  items.some(item=>item.status==='running')?'执行中':items.some(item=>item.status==='failed')?'有工具未完成':''
 const heading=[calls?calls+' 次工具调用':'',phase].filter(Boolean).join(' · ')
 const thinkingIndex=items.findIndex(item=>item.kind==='thinking')
 const thoughtIndex=thinkingIndex<0?items.findIndex(item=>item.tool==='present_lesson'):thinkingIndex
 const rows=items.map((item,index)=>{
  const thinking=item.kind==='thinking',running=item.status==='running'
  const status=thinking?(running?'思考中':'已思考'):states[item.status]||'完成'
  const time=typeof item.seconds==='number'&&(thinking||item.seconds>=1)
   ?' · '+(item.seconds>0?item.seconds+' 秒':'不到 1 秒'):''
  const label=`<span class="toolDot"></span><b title="${esc(item.tool||item.label)}">${esc(item.label)}</b>
    ${item.subject?`<span class="toolSubject">${esc(item.subject)}</span>`:''}<small>${status}${time}</small>`
  const key=id?id+':thinking:'+index:''
  const row=thinking?`<details class="modelThinking" data-turn="${esc(key)}" ${openTimelines.get(key)?'open':''} ontoggle="rememberTimeline(this)">
    <summary>${label}${ico('ChevronRight',15)}</summary>
    <div class="reasoningText" data-index="${index}" tabindex="0">${esc(thinkingText(item))}</div>
    ${item.truncated?'<small>本轮思考内容较长，仅保留前 32,000 个字符。</small>':''}
   </details>`:`<div>${label}</div>`
  return `<li class="toolRow ${thinking?'thinkingRow':''} ${running?'toolRunning':item.status==='failed'?'toolFailed':''}">
   ${row}
   ${index===thoughtIndex?thoughtMarkup(approach,id):''}
   ${item.summary&&item.summary!==item.subject?`<p>${esc(item.summary)}</p>`:''}
   ${item.steps?.length?`<ol>${item.steps.map(step=>'<li>'+esc(step)+'</li>').join('')}</ol>`:''}</li>`
 }).join('')
 return `<details class="turnTimeline" data-turn="${esc(id||'')}" ${open?'open':''} ontoggle="rememberTimeline(this)">
  <summary>思考与执行 ${heading?`<small>${heading}</small>`:''}</summary>
  <ul>${rows}${thoughtIndex<0&&approach?`<li class="toolRow">${thoughtMarkup(approach,id)}</li>`:''}</ul></details>`
}
function rememberTimeline(details){
 if(!details.isConnected||!details.dataset.turn)return
 if(openTimelines.size>200)openTimelines.delete(openTimelines.keys().next().value)
 openTimelines.set(details.dataset.turn,details.open)
}


function stampFor(at){return `<div class="stamp">${at.startsWith(S.today)?'今天':at.slice(0,10)}　${at.slice(11,16)}</div>`}
const message=(body,extra='')=>`<div class="msg">${av(k)}<div class="words">${body}${extra}</div></div>`
const jump=act=>({review:['查看安排建议','review()'],agenda:['查看学习安排','agenda()'],reviews:['查看复测','mastery()'],read:['继续学习',"run('lesson')"],create:['导入学习材料','enroll()'],quiz:['再来一题',"run('quiz')"],draft:['问 Mentor','askMentor()'],ai:['模型设置','modelSettings()']}[act])

async function followStudyReview(id){
 try{
  const next=await rpc('reviewTarget',{k:'home',id})
  await selectRoom(next.course)
  if(k!==next.course)return
  await run('select',{doc:next.doc,page:next.page},false)
  await readSource(next)
  if(next.action==='practice'&&!c.quiz){
   if(next.concept)await run('reviewPoint',{concept:next.concept})
   else await run('quiz')
  }
 }catch(error){info(error.message)}
}
function showWelcome(){
 return k==='home'&&!S.sample&&Object.keys(S.rooms).length===1&&!c.messages.some(m=>m.mine||m.botReply)
}
const welcomeGoalExample='我想在一周内读懂一篇论文，每天有 30 分钟。'
function useWelcomeGoal(){
 if(busy||pending)return
 const input=$('msg')
 if(!input.value.trim()){
  input.value=welcomeGoalExample
  markDraft()
 }
 input.focus({preventScroll:true})
 input.setSelectionRange(input.value.length,input.value.length)
}
function pickFirstMaterial(){
 if(busy||pending)return
 enroll()
 $('file')?.click()
}
function welcome(){
 return `<section class="hero sheet welcome" aria-labelledby="welcomeTitle"
  ondragover="event.preventDefault();this.classList.add('dragging')"
  ondragleave="if(!this.contains(event.relatedTarget))this.classList.remove('dragging')"
  ondrop="event.preventDefault();this.classList.remove('dragging');if(event.dataTransfer.files.length)enroll(false,event.dataTransfer.files)">
  <div class="welcomeLead">${av('home',48)}<div>
   <h2 id="welcomeTitle">从一份材料开始学</h2>
   <p>Dot 陪你读材料、做练习，Mentor 帮你跟进进度。</p>
  </div></div>
  <ol class="welcomeSteps" aria-label="开始学习的步骤">
   <li><span aria-hidden="true">1</span><div><b>选材料</b><small>论文或课件</small></div></li>
   <li><span aria-hidden="true">2</span><div><b>选目标</b><small>用预设，或自己写</small></div></li>
   <li><span aria-hidden="true">3</span><div><b>开始学</b><small>跟 Dot 学第一点</small></div></li>
  </ol>
  <div class="welcomeStart">${btn('导入学习材料','pickFirstMaterial()','Plus','p')}
   <small>可拖入 PDF 或 PPTX</small>
   ${Object.keys(S.docs).length?btn('打开已有材料',"run('open',{mode:'study'})",'FolderOpen','link'):''}
  </div>
  <div class="welcomeGoal"><div><b>手边没有材料？先聊聊目标</b><small>「${esc(welcomeGoalExample)}」</small></div>
   ${btn('试填示例','useWelcomeGoal()','MessageCircle','outline')}</div>
 </section>`
}
function proposal(p){
 const rows=p.plan.slice(0,3).map(t=>`<div class="line">${av(t.k,30)}<b class="cut" title="${esc(t.title)}">${esc(S.rooms[t.k].name)} · ${esc(t.title)}</b>${blank}<span class="when">${t.start.slice(5,10)===S.today.slice(5)?'今天':t.start.slice(5,10)} ${t.start.slice(-5)} – ${t.end.slice(-5)}</span></div>`).join('')
 return `<div class="sheet"><div class="minor">${ico('Clock3',16)}<b>学习安排建议 · ${p.plan.length} 项</b>${blank}等你确认</div>
 ${proposalSummary(p)}
 ${rows||'<p class="note">这份建议暂无待学任务。</p>'}${p.plan.length>3?'<small>还有 '+(p.plan.length-3)+' 项，可展开查看。</small>':''}${gap(p)}
 <div class="quick">${btn('对比并确认','review()','ListChecks','p')}${opBtn('保留原计划','reject',{id:p.id})}</div></div>`
}
function thread(scroll){
 const home=k==='home',q=c.quiz
 const p=home&&!S.proposal?.automatic?S.proposal:null
 const first=showWelcome(), wasWelcome=!!$('welcomeTitle')
 let prev='',html=''
 const messages=visibleMessages(c).filter(m=>!home||!m.welcome)
 for(const [i,m] of messages.entries()){
  const action=m.action==='review'&&(!S.proposal||home&&S.proposal.automatic)?undefined:m.practiceConcept?['再来一题','run("reviewPoint",{concept:'+JSON.stringify(m.practiceConcept)+'})']:jump(m.action)
  const last=i===messages.length-1
  if(!prev||prev.slice(0,10)!==m.at.slice(0,10)||Date.parse(m.at)-Date.parse(prev)>1800000) html+=stampFor(m.at)
  prev=m.at
  if(m.preparation&&m.preparation===c.preparation?.id){
   html+=message(preparationCard(c.preparation))
   continue
  }
  if(last&&!home&&!c.archive&&m.goalUpdate&&c.goalBrief){
   html+=message(goalProgressCard())
   continue
  }
  if(m.mine){html+=userBubble(m.text,m.attachments);continue}
  let extra=m.reason?`<small>${esc(m.reason)}</small>`:''
  if(home&&m.studyReview){
   const id=JSON.stringify(m.studyReview.id)
   extra+=`<div class="quick">${btn(m.studyReview.action==='practice'?'去练习':'打开学习位置',`followStudyReview(${id})`,'ArrowRight','pill')}
    ${btn('稍后',`run('dismissReview',{id:${id},later:true})`,'Clock3','pill')}
    ${btn('忽略',`run('dismissReview',{id:${id}})`,'X','pill')}</div>`
  }
  if(!home&&!c.archive&&m.learning){
   const claimId=m.learning.claims?.[0]
   if(claimId||m.learning.related?.length){
    const open='openPortrait(k, "", '+JSON.stringify(claimId||true)+')'
    extra+=`<div class="lessonBasis">${btn(claimId?'查看 Dot 的判断':'查看可参考的经历',open,'BookOpen','link')}</div>`
   }
  }
  if(last&&!q&&!p&&!first&&action&&!m.lessonStep&&!m.lessonEnd&&!(c.reviews.length&&(m.practiceConcept||m.action==='reviews')))extra+=`<div class="quick">${btn(...action,'ArrowRight','pill')}${m.action==='read'?btn('打开原页','read()','BookOpen','pill')+(c.ids.length>1?btn('学习地图','courseMap()','Waypoints','pill'):''):''}</div>`
  if(last&&!home&&!q&&!c.archive&&!c.preparation&&c.ids.length&&c.outline?.mode!=='wiki'&&!c.outline?.checked&&!S.sample&&m.action==='read'){
   extra+=existingPlanAction()
  }
  if(last&&!home&&!q&&!c.archive&&(m.lessonStep||m.lessonEnd))extra+=stepActions(m)
  const web=m.botReply?webResults(m):{}
  if(m.botReply)extra=(web.html||'')+artifactMarkup(m.artifacts)+stepDemo(m.demo)+extra+lessonDetails(m)
  html+=message(lessonFocus(m.lessonTopic||m.presentation?.topic,m.lessonSource)+timelineMarkup(m.timeline,m.turnId,false,m.presentation?.approach)+teachingVisual(m.presentation?.figure)+
   `<div class="bodyText">${m.botReply?lessonBody(m.text,web.sources):esc(m.text)}</div>`,extra)
 }
 if(first)html+=welcome()
 if(p)html+=proposal(p)
 if(home&&!first&&(!p||Object.values(S.rooms).some(r=>!r.archive&&(r.quiz||r.pending.length||r.reviews.length))))html+=nextAction()
 if(!home&&!q&&!c.archive)html+=returnToLesson()
 if(q)html+=message(questionCard(q))
 if(!html)html=message(home?'可以从你的目标和进度里挑一件现在能做的事。':'准备好后，我们从上次的位置继续。',btn(home?'推荐下一步':'继续讲',home?'askMentor()':"run('lesson')",'Play','pill'))
 const box=$('stream'),end=box.scrollHeight-box.scrollTop-box.clientHeight<70
 const old=$('blank'),focus=old&&document.activeElement===old,pos=old?.selectionStart
 const reading=thinkingPositions($('messages'))
 $('messages').innerHTML=html
 restoreThinkingPositions($('messages'),reading)
 if(!$('blank')&&answerEditor)discardAnswer(answerEditor.id)
 if($('blank')){
  bindAnswer($('blank'),q,c.answerInput)
  if(focus){$('blank').focus({preventScroll:true});$('blank').setSelectionRange(pos,pos)}
 }
 if(first){
  if(scroll||!wasWelcome)box.scrollTop=0
 }else if(scroll||end){
  box.scrollTop=box.scrollHeight
  // A small window can show only part of a card. Start at the question,
  // or at the reason choices after submission, instead of the last button.
  const target=q&&box.querySelector(q.awaitingReason?'.tutorQ .whyBlock':'.tutorQ h3')
  if(target){
   const top=target.getBoundingClientRect().top-box.getBoundingClientRect().top
   if(top<4)box.scrollTop+=top-6
  }
 }
}
function paint(scroll){
 stamp=sign(S);c=S.rooms[k]
 roster();head();thread(scroll)
 if(panel)showPanel(panel)
}
function dismiss(){
 panel='';$('app').classList.remove('panel','mobile');$('drawer').hidden=true
}
function fold(){
 if(innerWidth<=760)$('app').classList.toggle('mobile')
 else $('app').classList.toggle('fold')
 layoutReadingPanes()
}
function togglePanel(key){if(panel===key)dismiss();else showPanel(key)}
function showPanel(key){
 const home=k==='home', ids=Object.keys(S.rooms).filter(i=>i!=='home')
 const {name,role}=identity(k)
 const r=c.next
 if(key!==panel)$('drawer').scrollTop=0
 panel=key;$('app').classList.remove('mobile');$('app').classList.add('panel');$('drawer').hidden=false
 let title,body
 if(key==='plan'){
  title='学习计划'
  body=dashboard(ids)+(S.proposal?btn('查看安排建议','review()','ListChecks'):'')
 }else if(key==='docs'&&!home){
  title='课件'
  const docs=c.ids.filter(i=>S.docs[i])
  body=outlineEntry(false)+(r?`<div class="card"><small>当前页 · 第 ${r.page} 页</small><b>${esc(S.docs[r.doc]?.name)}</b>
   ${btn('打开阅读','read()','BookOpen','p')}${btn('继续讲',"run('lesson')",'Play')}</div>`:'')+
   `<div class="dsub">${docs.length} 份材料</div>`+docs.map(i=>{
    const d=S.docs[i]
    return `<button class="preview" onclick="pick('${i}')">${ico('FileText')}<div>${esc(d.name)}<small>${d.count} 页 · 已完成 ${d.done}/${d.total} 项${d.paused?' · 暂停中':''}${d.ocr?' · OCR '+d.ocr+' 页':''}${d.missing?' · '+d.missing+' 页待核对':''}</small></div>${ico('ChevronRight',15)}</button>`
   }).join('')+btn('追加材料','enroll(true)','Plus')+btn('跟我看窗口','follow()','Eye')+btn('管理学习规划',"run('open',{mode:'study'})",'FolderOpen')
 }else if(key==='profile'){
  title='会话资料'
  body=`<div class="profile center">${av(k,93)}<h2>${esc(name)} · ${esc(role)}</h2><p class="note">${esc(stateOf(k))}</p></div>${btn('修改称呼和头像','editTeacher()','Pencil')}`+
  (home?`<div class="block">跟进学习目标与进度，帮你选一个现在可以开始的任务。</div>${btn('学习计划',"showPanel('plan')",'ListChecks')}${btn('桌面与提醒','prefs()','Settings')}`:
  `<div class="block"><b>学习偏好</b><p>${esc([c.profile.background,c.profile.style,c.profile.depth].filter(Boolean).join(' · '))}</p>${btn('编辑学习档案','profile()','Pencil','pill')}</div>
  <div class="block"><b>学习目标</b><p>${esc(c.profile.goal||c.scope||'尚未设置')}</p><p>考试 · ${c.exam.replace('T',' ')||'未设置'}<br>首轮完成 · ${c.due||'未设置'}</p>${btn('编辑学习节点','course()','Target','pill')}</div>
  ${btn('查看学习记录',"showPanel('records')",'BookMarked')}${btn('问 Mentor 下一步','askMentor()','Target')}`)
 }else{
  title='学习记录'
  body=home?`<div class="dsub">学习主题</div>`+ids.filter(i=>!S.rooms[i].archive).map(i=>{
   const t=S.rooms[i]
   return `<button class="preview" onclick="selectRoom('${i}').then(()=>showPanel('records'))">${av(i,34)}<div>${esc(t.name)}<small>独立通过 ${t.skills.filter(s=>!s.special&&s.level>=3).length} · 待复测 ${t.reviews.length}</small></div>${ico('ChevronRight',15)}</button>`
  }).join('')+(!ids.length?btn('创建第一门课','enroll()','Plus','p'):'')+btn('计划调整记录','historyView()','History'):
  learningPanel()+`<div class="block"><b>作答证据</b><p>浏览 ${new Set(c.seen.map(v=>v.doc+':'+v.page)).size} 页 · 独立通过 ${c.proof.filter(e=>!e.detached&&!e.special&&!e.legacy&&e.status==='独立通过').length} 题</p></div>`+
   c.proof.slice(-4).reverse().map(e=>`<div class="card"><small>${esc(e.at.replace('T',' '))} · ${e.special?'专项练习':'第 '+e.page+' 页'}</small><b>${esc(e.legacy?'旧版待验证':e.status)}</b>${esc(e.q)}<small>作答 · ${esc(e.options[e.choice])}</small></div>`).join('')+btn('全部作答记录','evidence()','History')
 }
 $('drawer').innerHTML=`<div class="row dhead"><h1>${title}</h1>${blank}${iconBtn('关闭','dismiss()','X')}</div><div class="drawerBody">${body}</div>`
}
function editTeacher(){
 const {name,avatar}=identity(k)
 dialog('称呼和头像',field('会话称呼','nickname',name)+avatarPicker(avatar)+btn('保存',"run('identity',{nickname:$('nickname').value,avatar:+$('avatarIndex').value})",'Check','p'))
}
function avatarPicker(i){
 return `<input id="avatarIndex" type="hidden" value="${i}"><div class="avatars">${[0,1,2,3,4].map(a=>`<button aria-label="头像 ${a+1}" aria-pressed="${i===a}" class="${i===a?'on':''}" onclick="chooseAvatar(${a})">${face(a,47)}</button>`).join('')}</div>`
}
function chooseAvatar(i){
 $('avatarIndex').value=i
 document.querySelectorAll('.avatars button').forEach((b,j)=>{b.classList.toggle('on',i===j);b.setAttribute('aria-pressed',String(i===j))})
}
async function send(){
 const input=$('msg'),original=input.value,room=k,files=officeUploads.get(room)||[]
 const q=original.trim()||(files.length?'请查看我上传的附件。':'')
 if(!q||busy||pending)return
 if(q==='联网检索'){info('输入想查的公开内容。');input.focus();return}
 if(q.startsWith('联网检索 ')&&(files.length||attachedPage?.room===room)){
  info('请单独发送公开检索词，先移除附件或课件引用。');return
 }
 if(!ensureTeacherModel())return
 const readingPage=attachedPage?.room===room?attachedPage:null
 const preview=readingPage?`《${S.docs[readingPage.doc]?.name}》第 ${readingPage.page} 页\n${q}`:q
 const turn=liveTurn(preview,files)
 busy=true;input.readOnly=true;resizeInput()
 let committed=false
 try{
  if(!(await flushDraft()))return
  input.value='';resizeInput()
  const attachments=await Promise.all(files.map(encodeOfficeUpload))
  committed=await run('chat',{text:q,draftVersion:baseVersion,...(readingPage?{readingPage}:{}),
   ...(attachments.length?{attachments}:{})},true,turn)
  if(committed){
   officeUploads.delete(room);paintOfficeUploads()
   if(readingPage)clearAttachedPage()
  }
 }catch(error){info(error.message)}
 finally{
  if(!committed&&!input.value)input.value=original
  turn.remove()
  busy=false;input.readOnly=false;status()
 }
}
$('msg').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey&&e.keyCode!==229){e.preventDefault();send()}}
$('msg').oninput=markDraft
$('officePicker').onchange=event=>addOfficeUploads(event.target.files)
$('msg').onblur=()=>{if(!busy&&!pending&&dirty)saveComposer()}
$('search').oninput=roster
$('modal').oncancel=e=>{if(busy||pending)e.preventDefault()}
$('cancel').innerHTML=ico('X')
$('barActions').innerHTML=iconBtn('新建学习主题','enroll()','Pencil')+iconBtn('切换会话列表','fold()','PanelLeft')
document.addEventListener('keydown',e=>{
 if($('modal').open)return
 if(e.key==='Escape'){if(paneView)closeLearningPane();else dismiss()}
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){
  e.preventDefault();dismiss();$('app').classList.remove('fold');layoutReadingPanes()
  if(innerWidth<=760)$('app').classList.add('mobile')
  $('search').select()
 }
})
window.addEventListener('resize',()=>{
 if(innerWidth>760)$('app').classList.remove('mobile')
 layoutReadingPanes()
 resizeInput()
})
window.addEventListener('pywebviewready',async()=>{await refresh();setTimeout(pollRooms,900)})
