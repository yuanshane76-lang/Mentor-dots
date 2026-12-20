const $=id=>document.getElementById(id), mini=document.body.classList.contains('mini')
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
const ico=(n,size=18)=>`<svg width="${size}" height="${size}" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">${icons[n]||''}</svg>`
const btn=(label,fn,icon='',style='')=>`<button class="${style||'outline'}" onclick="${esc(fn)}">${icon?ico(icon,17):''}${esc(label)}</button>`
const iconBtn=(label,fn,icon,id='',n=18)=>`<button ${id?'id="'+id+'"':''} class="icon" title="${label}" aria-label="${label}" onclick="${esc(fn)}">${ico(icon,n)}</button>`
const field=(title,id,v='',type='text')=>`<label>${title}<input type="${type}" id="${id}" value="${esc(v)}"></label>`
const blank='<span class="spacer"></span>'
let S,k='home',c,stamp='',timer,busy=false,batch=[],tag=0,panel='',pending=''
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
 void modelSettings('连接模型后即可使用 AI 老师。')
 return false
}
function liveTurn(text=''){
 const id=Array.from(crypto.getRandomValues(new Uint32Array(4)),n=>n.toString(16).padStart(8,'0')).join('')
 const node=document.createElement('div')
 node.className='liveTurn'
 node.innerHTML=(text?`<div class="mine">${esc(text)}</div>`:'')+
  message('<div class="bodyText liveReply" hidden></div><small class="liveStatus" role="status">老师正在组织回复…</small>')
 $('messages').append(node)
 const stream=$('stream')
 if(text)stream.scrollTop=stream.scrollHeight
 return {id,node,reply:node.querySelector('.liveReply'),status:node.querySelector('.liveStatus')}
}
function showTeacherProgress(turn, snapshot){
 if(!turn.node.isConnected||(!snapshot.text&&turn.reply.textContent))return
 const text=snapshot.text||'', label=snapshot.status||'老师正在组织回复'
 const box=$('stream'),atEnd=box.scrollHeight-box.scrollTop-box.clientHeight<70
 if(turn.reply.textContent!==text)turn.reply.textContent=text
 turn.reply.hidden=!text
 const status=text?'正在回复…':label+'…'
 if(turn.status.textContent!==status)turn.status.textContent=status
 if(atEnd)box.scrollTop=box.scrollHeight
}
const rpc=async(op,a={})=>{
 let r=await pywebview.api.desk(op,{k,...a})
 if(r.error)throw Error(r.error)
 return r
}
function resizeInput(){
 const el=$('msg')
 el.style.height='auto';el.style.height=el.scrollHeight+'px'
 if($('send'))$('send').disabled=!el.value.trim()||busy||!!pending
}
function status(){
 $('app').classList.toggle('waiting',!!pending)
 $('chat').setAttribute('aria-busy',String(!!pending))
 const online=pending==='ai'||(lessonOnline()&&['lesson','startPrepared','teachPoint','chat','hint','answer','reflect','reveal','quiz'].includes(pending))
 if($('modeStatus'))$('modeStatus').textContent=online?(k==='home'?'正在核对各科进度…':'老师正在组织讲解…'):pending?'处理中…':''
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
  turn=turn||liveTurn()
  a={...a,clientTurn:turn.id}
  const poll=async()=>{
   if(n!==tag||!pending)return
   try{
    const snapshot=await rpc('teacherActivity',{k:a.k||room,clientTurn:turn.id})
    if(n===tag&&pending&&snapshot.text!==undefined)showTeacherProgress(turn,snapshot)
   }catch{}
   if(n===tag&&pending)activity=setTimeout(poll,110)
  }
  activity=setTimeout(poll,110)
 }
 try{
  if(!await flushAnswer())return
  if(op==='answer'&&a.typed!=null&&answerEditor?.id===a.id)a.inputRevision=answerEditor.revision
  if(op!=='chat'&&op!=='clear'&&!(await flushDraft()))return
  const r=await rpc(op,a)
  if(n!==tag)return
  if(close)$('modal').close()
  if(k!==r.selected){
   closeLearningPane(false);attachedPage=null
   k=r.selected;syncComposer(r.rooms[k],true)
   dismiss()
  }
  if(['quiz','reviewPoint','visit','select','resume','lesson','startPrepared','teachPoint','reflect','draft','approve','reject'].includes(op))dismiss()
  if(op==='answer'&&a.id)discardAnswer(a.id)
  if(op==='chat'||op==='clear')syncComposer(r.rooms[k],true)
  S=r;paint(true)
  if(op==='archive'&&c.archive)closeLearningPane()
  if(op==='visit')void readSource({...a,task:r.readingTask})
  if(op==='lab')void showWorkspace('lab')
  if(op==='open'&&a.mode==='study')void showWorkspace('library')
  if(['quiz','resume','reviewPoint','answer','hint'].includes(op)&&$('blank'))$('blank').focus({preventScroll:true})
  return true
 }finally{
  clearTimeout(activity);clearTimeout(notify);pending='';turn?.node.remove();status()
 }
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
 if(busy||pending||dirty||answerEditing()||$('modal').open)return
 let id=tag, r=await rpc('get')
 if(id!==tag||busy||pending||dirty||answerEditing()||$('modal').open)return
 if(sign(r)!==stamp){
  const first=!S
  if(first){
   if(r.sample)k=r.sample
   splitWidths=r.splitWidths||{}
  }
  S=r;syncComposer(S.rooms[k]);paint(false)
  if(first&&!mini)($(r.sample?'blank':'msg')||$('msg')).focus()
 }
 if(document.hasFocus()&&S?.rooms[k]?.unread)await rpc('seen')
}
function identity(id){
 const r=S.rooms[id],index=Object.keys(S.rooms).indexOf(id)
 const avatar=r.avatar??(id==='home'?0:1+(index-1)%4)
 return {avatar,name:r.nickname||['林老师','周老师','陈老师','Mia','许老师'][avatar],role:r.name}
}
const av=(id,size=37)=>face(identity(id).avatar,size)
function stateOf(id){
 const r=S.rooms[id]
 if(r.archive)return '已归档'
 if(S.activity?.[id])return S.activity[id]+'…'
 if(r.preparation?.phase==='running')return '正在制定教学计划…'
 if(r.mute)return '已静音'
 if(S.watch?.k===id)return S.watch.paused?'跟课已暂停':'正在跟课'
 if(id==='home')return S.proposal?'在等你确认调整':'统筹学习时间和考试节点'
 if(r.quiz)return r.quiz.stage?'等你再试一次':'等你独立作答'
 if(r.reviews.length)return r.reviews.length+' 项待复测'
 return r.ids.length+' 份材料 · '+(r.exam?r.exam.slice(5,10)+' 考试':'未设考试时间')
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
 const snippet=S.activity?.[id]?state:phase==='running'?'正在制定教学计划…':r.quiz?r.quiz.q:preparationLabel||state
 return `<button class="person ${r.preparation?.phase==='running'?'planning':''} ${id===k?'active':''} ${r.unread&&id!==k?'new':''}" aria-current="${id===k}" onclick="selectRoom('${id}')" title="${esc(name+' · '+role+' · '+state)}">
  ${av(id,49)}<span class="pinfo"><span class="pname"><b>${esc(name)}</b><span>${esc(role)}</span><time>${time}</time></span>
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
 (ids.length?'':'<p class="note center">没有匹配的老师或消息</p>')
 $('nav').innerHTML=`<button class="nav" onclick="togglePanel('plan')">${ico('ListChecks',20)}学习计划<span>${S.proposal?'有待确认方案':''}</span></button>
  ${btn('学习画像',"openPortrait()",'ChartNoAxesCombined','nav')}
  ${btn('学习记录',"togglePanel('records')",'BookMarked','nav')}
  ${btn('材料与学习空间',"run('open',{mode:'study'})",'FolderOpen','nav')}
  <div class="accountRow"><button class="me" onclick="prefs()">${portrait}我的空间</button>
   <button class="modelLink" onclick="modelSettings()" aria-label="模型设置" title="模型设置 · ${esc(S.model||'未连接')}">${ico('SlidersHorizontal',15)}模型设置<i aria-hidden="true" class="${S.model?'online':''}"></i></button></div>`
}
function head(){
 const home=k==='home',w=S.watch,{name,role}=identity(k)
 const switchSize=iconBtn(mini?'打开主窗口':'打开私聊小窗',"run('open',{mode:'"+(mini?'main':'mini')+"'})",'Expand')
 $('top').innerHTML=iconBtn('展开老师列表','fold()','PanelLeft','show',19)+
  `<button class="name" onclick="togglePanel('profile')" title="老师资料">${av(k,38)}<strong>${esc(name)}</strong><span>${esc(role)}</span>${ico('ChevronDown',15)}</button>${blank}
  <button class="plain" onclick="${home?"togglePanel('plan')":"readerFile()"}" title="${home?'课表':'课件'}">${ico(home?'ListChecks':'FolderOpen')}<span>${home?'课表':'课件'}</span></button>
  <span class="vline"></span>${iconBtn('学习记录',"togglePanel('records')",'PanelRight')}${switchSize}${iconBtn('更多','more()','Ellipsis','',20)}`
 $('bar').innerHTML=w?`${esc(S.rooms[w.k].name)} · ${esc(w.paused?'暂停中':w.status)} ${btn(w.paused?'恢复':'暂停',"run('hold')",'','pill')}${btn('停止',"run('stop')",'','pill')}`:S.silent===S.today?'今日免打扰中  '+btn('恢复通知',"run('quiet')",'','pill'):''
 if(S.sample){
  $('bar').innerHTML=sampleBanner()
  document.body.classList.add('sampling')
 }
 $('msg').disabled=false;$('msg').placeholder='发消息给'+name+'…'
 paintAttachedPage()
 $('tools').innerHTML=iconBtn(home?'创建学科老师':'课件与跟课',home?'enroll()':"togglePanel('docs')",'Plus','',21)+
 `<button class="plain" onclick="${home?'planMenu()':'learnMenu()'}">${ico(home?'ListChecks':'BookOpen',16)}${home?'学习安排':'引导学习'}${ico('ChevronDown',14)}</button>
 ${home?'':btn('小测','practice()','Pencil','plain')}${blank}<small id="modeStatus" role="status"></small>${iconBtn('发送','send()','ArrowUp','send',21)}`
 resizeInput()
}
function planMenu(){
 dialog('学习安排',btn('安排全科时间','draft()','ListChecks','p')+btn('查看已确认课表','agenda()','Clock3')+(S.proposal?btn('查看待确认方案','review()','FileClock'):'')+btn('创建学科老师','enroll()','Plus')+btn('打开材料库',"run('open',{mode:'study'})",'FolderOpen'))
}
function learnMenu(){
 dialog('引导学习',lessonButton('继续讲下一点','lesson',{},'p')+btn('看课件','read()','BookOpen')+btn('小测与交互实验','practice()','Pencil')+btn('课程知识体系','courseMap()','BookOpen')+btn('知识点与复习','mastery()','History')+btn('本课学习画像','openPortrait(k)','ChartNoAxesCombined')+btn('学习档案','profile()','NotebookPen')+btn('跟我看窗口','follow()','Eye')+btn('考试节点','course()','Target')+'<small>'+(lessonOnline()?'老师会结合本课画像和近期作答。':'连接模型后即可使用 AI 老师。')+'</small>')
}


function stampFor(at){return `<div class="stamp">${at.startsWith(S.today)?'今天':at.slice(0,10)}　${at.slice(11,16)}</div>`}
const message=(body,extra='')=>`<div class="msg">${av(k)}<div class="words">${body}${extra}</div></div>`
const jump=act=>({review:['查看草案','review()'],agenda:['查看课表','agenda()'],reviews:['查看复测','mastery()'],read:['继续学习',"run('lesson')"],create:['新建学科','enroll()'],quiz:['再来一题',"run('quiz')"],draft:['安排时间','draft()'],ai:['模型设置','modelSettings()']}[act])
function welcome(){
 return `<div class="hero sheet welcome" ondragover="event.preventDefault()" ondrop="event.preventDefault();enroll(false,event.dataTransfer.files)">
  <div class="lineup">${[1,2,3].map(i=>face(i,45)).join('')}</div>
  <h2>今天想从哪门课开始？</h2>
  <p>拖入同一门课的 PDF 或 PPTX，老师会整理知识点、安排学习计划。考试时间可以稍后再填。</p>
  <div class="quick">${btn('导入课件','enroll()','Plus','p')}</div>
  ${btn('打开已有材料',"run('open',{mode:'study'})",'FolderOpen','link')}</div>`
}
function proposal(p){
 const rows=p.plan.slice(0,3).map(t=>`<div class="line">${av(t.k,30)}<b class="cut" title="${esc(t.title)}">${esc(S.rooms[t.k].name)} · ${esc(t.title)}</b>${blank}<span class="when">${t.start.slice(5,10)===S.today.slice(5)?'今天':t.start.slice(5,10)} ${t.start.slice(-5)} – ${t.end.slice(-5)}</span></div>`).join('')
 return `<div class="sheet"><div class="minor">${ico('Clock3',16)}<b>调课建议 · ${p.plan.length} 项</b>${blank}等你确认</div>
 ${proposalSummary(p)}
 ${rows||'<p class="note">新课表里没有待学任务。</p>'}${p.plan.length>3?'<small>还有 '+(p.plan.length-3)+' 项，请展开查看完整安排。</small>':''}${gap(p)}
 <div class="quick">${btn('对比并确认','review()','ListChecks','p')}${opBtn('保留原计划','reject',{id:p.id})}</div></div>`
}
function thread(scroll){
 const home=k==='home',p=home&&S.proposal,q=c.quiz,first=home&&Object.keys(S.rooms).length===1
 let prev='',html=''
 const messages=visibleMessages(c)
 for(const [i,m] of messages.entries()){
  const action=m.action==='review'&&!S.proposal?undefined:m.practiceConcept?['再来一题','run("reviewPoint",{concept:'+JSON.stringify(m.practiceConcept)+'})']:jump(m.action)
  const last=i===messages.length-1
  if(!prev||prev.slice(0,10)!==m.at.slice(0,10)||Date.parse(m.at)-Date.parse(prev)>1800000) html+=stampFor(m.at)
  prev=m.at
  if(m.preparation&&m.preparation===c.preparation?.id){
   html+=message(preparationCard(c.preparation))
   continue
  }
  if(m.mine){html+=`<div class="mine">${esc(m.text)}</div>`;continue}
  let extra=m.reason?`<small>${esc(m.reason)}</small>`:''
  if(last&&!q&&!p&&!first&&action&&!m.lessonStep&&!m.lessonEnd&&!(c.reviews.length&&(m.practiceConcept||m.action==='reviews')))extra+=`<div class="quick">${btn(...action,'ArrowRight','pill')}${m.action==='read'?btn('打开原页','read()','BookOpen','pill')+(c.ids.length>1?btn('知识体系','courseMap()','BookMarked','pill'):''):''}</div>`
  if(last&&!home&&!q&&!c.archive&&!c.preparation&&c.ids.length&&c.outline?.mode!=='wiki'&&!c.outline?.checked&&!S.sample&&m.action==='read'){
   extra+=existingPlanAction()
  }
  if(last&&!home&&!q&&!c.archive&&(m.lessonStep||m.lessonEnd))extra+=stepActions(m)
  if(m.botReply)extra=stepDemo(m.demo)+extra+lessonDetails(m)
  html+=message(`<div class="bodyText">${m.botReply?lessonMarkup(m.text):esc(m.text)}</div>`,extra)
 }
 if(first)html+=welcome()
 if(p)html+=proposal(p)
 if(home&&!first&&(!p||Object.values(S.rooms).some(r=>!r.archive&&(r.quiz||r.pending.length||r.reviews.length))))html+=nextAction()
 if(!home&&!q&&!c.archive)html+=returnToLesson()
 if(q)html+=message(questionCard(q))
 if(!html)html=message(home?'告诉我你今天有多少空闲时间。':'准备好后，我们从上次的位置继续。',btn(home?'安排时间':'继续讲',home?'draft()':"run('lesson')",'Play','pill'))
 const box=$('stream'),end=box.scrollHeight-box.scrollTop-box.clientHeight<70
 const old=$('blank'),focus=old&&document.activeElement===old,pos=old?.selectionStart
 $('messages').innerHTML=html
 if(!$('blank')&&answerEditor)discardAnswer(answerEditor.id)
 if($('blank')){
  bindAnswer($('blank'),q,c.answerInput)
  if(focus){$('blank').focus({preventScroll:true});$('blank').setSelectionRange(pos,pos)}
 }
 if(scroll||end){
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
  body=(S.proposal?btn('查看待确认方案','review()','ListChecks','p'):'')+dashboard(ids)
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
  title='老师资料'
  body=`<div class="profile center">${av(k,93)}<h2>${esc(name)} · ${esc(role)}</h2><p class="note">${esc(stateOf(k))}</p></div>${btn('修改称呼和头像','editTeacher()','Pencil')}`+
  (home?`<div class="block">我会根据你的考试日期和空闲时间安排各科复习，调整课表前请你确认。</div>${btn('学习计划',"showPanel('plan')",'ListChecks')}${btn('桌面与提醒','prefs()','Settings')}`:
  `<div class="block"><b>学习偏好</b><p>${esc([c.profile.background,c.profile.style,c.profile.depth].filter(Boolean).join(' · '))}</p>${btn('编辑学习档案','profile()','Pencil','pill')}</div>
  <div class="block"><b>课程目标</b><p>${esc(c.profile.goal||c.scope||'尚未设置')}</p><p>考试 · ${c.exam.replace('T',' ')||'未设置'}<br>首轮完成 · ${c.due||'未设置'}</p>${btn('编辑考试节点','course()','Target','pill')}</div>
  ${btn('查看学习记录',"showPanel('records')",'BookMarked')}${btn('请班主任排课','draft()','ListChecks')}`)
 }else{
  title='学习记录'
  body=home?`<div class="dsub">各科学习进度</div>`+ids.filter(i=>!S.rooms[i].archive).map(i=>{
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
 dialog('称呼和头像',field('老师称呼','nickname',name)+avatarPicker(avatar)+btn('保存',"run('identity',{nickname:$('nickname').value,avatar:+$('avatarIndex').value})",'Check','p'))
}
function avatarPicker(i){
 return `<input id="avatarIndex" type="hidden" value="${i}"><div class="avatars">${[0,1,2,3,4].map(a=>`<button aria-label="头像 ${a+1}" aria-pressed="${i===a}" class="${i===a?'on':''}" onclick="chooseAvatar(${a})">${face(a,47)}</button>`).join('')}</div>`
}
function chooseAvatar(i){
 $('avatarIndex').value=i
 document.querySelectorAll('.avatars button').forEach((b,j)=>{b.classList.toggle('on',i===j);b.setAttribute('aria-pressed',String(i===j))})
}
async function send(){
 const input=$('msg'),original=input.value,q=original.trim()
 if(!q||busy||pending)return
 if(!ensureTeacherModel())return
 const turn=liveTurn(q)
 busy=true;input.readOnly=true;resizeInput()
 let committed=false
 try{
  if(!(await flushDraft()))return
  input.value='';resizeInput()
  const readingPage=attachedPage?.room===k?attachedPage:null
  committed=await run('chat',{text:q,draftVersion:baseVersion,...(readingPage?{readingPage}:{})},true,turn)
  if(committed&&readingPage)clearAttachedPage()
 }catch(error){info(error.message)}
 finally{
  if(!committed&&!input.value)input.value=original
  turn.node.remove()
  busy=false;input.readOnly=false;status()
 }
}
$('msg').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey&&e.keyCode!==229){e.preventDefault();send()}}
$('msg').oninput=markDraft
$('msg').onblur=()=>{if(!busy&&!pending&&dirty)saveComposer()}
$('search').oninput=roster
$('modal').oncancel=e=>{if(busy||pending)e.preventDefault()}
$('cancel').innerHTML=ico('X')
$('barActions').innerHTML=iconBtn('创建学科老师','enroll()','Pencil')+iconBtn('切换老师列表','fold()','PanelLeft')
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
