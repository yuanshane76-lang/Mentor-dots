
const opBtn=(caption,op,a={},style='pill')=>btn(caption,'run('+JSON.stringify(op)+','+JSON.stringify(a)+')','',style)

function graphPair(plots,id=null){
 return `<div class="pair">${plots.map((data,i)=>{
  const dots=data.map(([x,y])=>`<circle cx="${119+8.8*x}" cy="${67-y*54}" r="3.65"/>`).join('')
  const desc=data.map(([x,y])=>x+', '+y).join(' / ')
  const plot=`<svg role="img" aria-label="${esc(desc)}" viewBox="0 0 238 142"><path d="M15 9H224M15 38H224M15 67H224M15 96H224M67 9V125M119 9V125M171 9V125M224 9V125" stroke="#e6e7eb" fill="none" stroke-width=".85"/><path d="M15 8V125H225" stroke="#abafb6" stroke-width="1.15" fill="none"/><g fill="#447dea">${dots}</g></svg>`
  return `<button class="plot" ${id?`onclick="run('answer',{id:'${id}',choice:${i}})"`:'disabled'}>${plot}<span class="choice">${id?'<i></i>':''}图 ${i?'B':'A'}</span></button>`
 }).join('')}</div>`
}
function zoomQuestion(){
 const q=c.quiz
 dialog('看图判断',esc(q.q)+graphPair(q.plots,q.awaitingReason?null:q.id))
}
function questionCard(q){
 const stage=q.topic==='recall'?'仅核对原词，不计应用掌握':q.awaitingReason?'请说明理由':q.clarifying?'核对算式':['独立作答','找出偏差','回忆规则','换例示范','关键一步'][q.stage]
 const tip=q.prompt||q.hint
 let helper=tip?`<div class="hint stepPrompt">${ico('Lightbulb',16)}<span>${esc(tip)}</span></div>`:''
 let line=q.points?'<div class="ruler"><span>−8</span><span>−6</span><span>−4</span><span>−2</span><span>0 →</span></div>':''
 if(q.points&&Math.min(...q.points)<-8)line='<small>从左向右变大 · 越接近零的负数越大</small>'
 if(q.points&&q.stage===1&&!q.probe)line+='<small>先核对一步 · 哪个函数值更小？</small><div class="grid">'+q.points.map((v,i)=>opBtn(String(v),'probe',{id:q.id,index:i},'')).join('')+'</div>'
 if(q.probe==='comparison')line+=opBtn('先单练负数比较，暂放原题','quiz',{topic:'negative'})
 const canDiscuss=q.topic==='conditional'&&!q.awaitingReason
 if(canDiscuss&&q.clarifying)helper+=`<div class="row thoughtOptions">${['抄错了','分母选错了','我算错了'].map(text=>opBtn(text,'chat',{text})).join('')}</div>`
 if(q.topic==='conditional'&&q.studentStep&&!q.clarifying&&!q.awaitingReason&&S.model&&typeof coachStep==='function')helper+=btn('AI 追问','coachStep()','Sparkles','pill')
 const source=S.docs[q.doc]
 const title=q.plots?(q.special?'专项 · ':'')+'看图判断':(q.label||q.concept)
 const choices=q.awaitingReason?
  `<div class="whyBlock"><div>你的答案　<strong>${esc(q.draftAnswer)}</strong> ${opBtn('改答案','lesson',{text:'改答案'},'link')}</div>${q.reasons.map(reason=>opBtn(reason,'answer',{id:q.id,reason},'whyChoice')).join('')}<small>也可以在下方私聊里写出理由。</small></div>`:
  q.options.length?'<div class="grid">'+q.options.map((o,i)=>opBtn(o,'answer',{id:q.id,choice:i},'')).join('')+'</div>':
  `<div class="answerLine"><input id="blank" aria-label="填写答案" maxlength="120" autocomplete="off" placeholder="${q.topic==='recall'?'填写原词':canDiscuss&&q.stage?'写答案或一步算式':'数值或分数'}" onkeydown="if(event.key==='Enter'&&!event.isComposing&&event.keyCode!==229)submitBlank()">
  ${btn(q.needsReason?'下一步':'提交答案','submitBlank()','Check','p')}</div>`
 const graphs=q.plots?graphPair(q.plots,q.awaitingReason?null:q.id):''
 const buttons=q.plots&&!q.awaitingReason?'':choices
 const support=!q.awaitingReason&&canDiscuss&&q.stage&&!q.clarifying?'<small class="answerNudge">想先核对思路？在对话中写出第一步，或说「只是抄错了」。</small>':''
 let read=q.special?'专项练习 · 不占用课内复习时间':source?`<button class="link" onclick="readSource({doc:'${q.doc}',page:${q.page}})">${ico('BookOpen',16)}<span>${esc(source.name)} · 第 ${q.page} 页</span>${ico('ChevronRight',14)}</button>`:'原材料已移除'
 return `<div class="sheet tutorQ"><div class="minor">${ico(q.plots?'ChartSpline':'Pencil',16)}<b>${esc(title)}</b> · ${stage}${blank}${q.plots?iconBtn('放大图表','zoomQuestion()','Maximize2', '',16):''}</div>
 ${q.circumstance?'<small>'+esc(q.circumstance)+'</small>':''}
 <h3>${esc(q.q)}</h3>${line}${graphs}${helper}${buttons}${support}
 <div class="source">${read}
 ${q.stage<4?btn(q.stage?'再提示一步':'给点提示',`run('hint',{id:'${q.id}'})`,'Lightbulb','link'):''}</div>
 <div class="row">${opBtn('暂放','defer',{id:q.id})}${opBtn('看详解','reveal',{id:q.id})}${opBtn('换题','reviewPoint',{concept:q.concept})}</div></div>`
}
function submitBlank(){
 const el=$('blank')
 if(!el?.value.trim()){info('先写下你的答案，或点「给点提示」。');el?.focus();return}
 if(!pending)return run('answer',{id:c.quiz.id,typed:el.value})
}
function profile(){
 let p=c.profile
 dialog('学习档案 · '+c.name,`<small>仅对这门课生效。改变学习目标或偏好不会改动已确认的课表。</small>
 ${field('现有基础','background',p.background)}${field('偏好的讲解方式','stylePref',p.style)}
 ${field('学习目标','goalPref',p.goal)}<label>讲解深度<select id="depth">${['随材料','速览','逐步推导','备考训练'].map(v=>`<option ${v==p.depth?'selected':''}>${v}</option>`).join('')}</select></label>
 ${btn('保存档案',"run('profile',{background:$('background').value,style:$('stylePref').value,goal:$('goalPref').value,depth:$('depth').value})",'Check','p')}`)
}
function skillCard(s){
 const source=s.special?'专项练习单独记录，不纳入班主任课表。':s.refs.map(r=>esc(S.docs[r.doc]?.name||'已移除材料')+' · 第 '+r.page+' 页').join('、')
 const evidence=s.confirmed?`<small>你的说明　${esc(s.confirmed.quote)}</small>${opBtn('撤销这条错因','correctDiagnosis',{concept:s.name})}`:''
 const state=s.recall?'仅核对原文，未计入掌握度':`<progress max="5" value="${s.level}"></progress>`
 const due=(s.due?'复习时间 '+s.due:'尚未安排复测')+(s.intervalAt&&s.due!==s.intervalAt?'，间隔验证最早 '+s.intervalAt:'')
 return `<div class="card"><div class="spread"><b>${esc(s.name)}</b><span class="tag">${s.recall?'':'M'+s.level+' · '}${esc(s.label)}</span></div>
 ${state}
 <small>${s.selfReport?'学生自评已懂 · ':''}${s.focus?esc(s.focus)+' · ':''}${s.risk?'仍需独立验证 · ':''}${s.recall?'':due}</small>
 ${evidence}<small>${source}</small>
 ${s.refs.length&&!s.recall?opBtn('换题验证','reviewPoint',{concept:s.name}):''}</div>`
}
function mastery(){
 const due=[...c.reviews,...(c.extraReviews||[])]
 const known=new Set(due.map(x=>x.concept))
 dialog('知识点与复习',`<small>M0 待验证 · M1 已讲或需订正 · M2 辅助完成 · M3 独立通过 · M4 迁移通过 · M5 间隔复测通过</small>
 ${due.length?'<b>现在可以复测</b>'+due.map(x=>opBtn(x.concept+' · 试一道新题','reviewPoint',{concept:x.concept},'p')).join(''):''}
 ${c.pending.length?'<b>暂放与待答</b>'+c.pending.map(x=>`<div class="card">${esc(x.q)}${opBtn('接着作答','resume',{id:x.id})}</div>`).join(''):''}
 ${c.previous?'<small>上版待答题 · '+esc(c.previous)+'</small>':''}
 ${[...c.skills].sort((a,b)=>Number(known.has(b.name))-Number(known.has(a.name))).map(skillCard).join('')||'<p>从「继续讲」或「小测」开始，老师会记录本次练习的依据。</p>'}
 ${c.reflections.map(v=>`<div class="card"><small>${v.at.replace('T',' ')}</small><div style="white-space:pre-line">${esc(v.text)}</div></div>`).join('')}
 ${btn('查看作答明细','evidence()','History')}${opBtn('生成阶段复盘','reflect')}`)
}
function practice(){
 dialog('本次想练什么？',`<div class="card tone">${opBtn('按照当前课件出题','quiz',{},'p')}${opBtn('打开黄金分割交互实验','lab')}<small>交互实验需要对应课件页。其作答结果归入本科目的区间取舍，实验默认离线。</small></div><b>专项练习</b><div class="grid">${Object.entries({correlation:'相关系数 · 看图判断',negative:'负数比较',variance:'无偏样本方差',chain:'链式法则',conditional:'条件概率'}).map(([topic,label])=>opBtn(label,'quiz',{topic})).join('')}</div><small>专项练习单独计分。已经打开的练习会保留在待答列表。</small>${btn('待答与复习','mastery()','History')}`)
}
function learningPanel(){
 let count=c.skills.filter(s=>!s.special&&!s.recall&&s.level>=3).length
 return `<div class="card"><div class="spread"><b>知识掌握</b>${btn('档案','profile()','Pencil','pill')}</div>
 <div class="tutorCounts"><div><b>${count}</b><small>独立通过</small></div><div><b>${c.reviews.length}</b><small>待复测</small></div><div><b>${c.pending.length}</b><small>待答</small></div></div>
 ${c.skills.filter(s=>!s.recall&&!s.special).slice(-3).map(s=>`<div><div class="spread"><span class="cut">${esc(s.name)}</span><small>M${s.level}</small></div><progress max="5" value="${s.level}"></progress></div>`).join('')}
 ${btn('知识点与复习','mastery()','Brain')}${opBtn('阶段复盘','reflect')}</div>`
}
function reviewSummary(ids){
 let rows=ids.filter(i=>!S.rooms[i].archive&&S.rooms[i].reviews.length)
 return rows.length?`<div class="card"><b>待复测 · ${rows.reduce((n,i)=>n+S.rooms[i].reviews.length*5,0)} 分钟</b>${rows.map(i=>btn(S.rooms[i].name+' · '+S.rooms[i].reviews.length+' 项',"selectRoom('"+i+"').then(mastery)")).join('')}<small>每项预留 5 分钟，排入课表前请确认。</small></div>`:''
}
function agenda(){
 dialog('已确认课表 · v'+S.version,S.plan.map(t=>list([t])+(t.review?opBtn('开始复测','reviewPoint',{k:t.k,concept:t.concept}):opBtn('开始学习','visit',{k:t.k,doc:t.doc,page:t.page,uid:t.uid}))).join('')||'暂时没有待学任务。')
}
function lessonOnline(){
 return !!S?.model && !!c && c.lessonModel===S.modelRevision
}
function lessonButton(label,operation,args,style='pill'){
 return btn(label,'tutorLesson('+JSON.stringify(operation)+','+JSON.stringify(args)+')','',style)
}
function tutorLesson(operation,args){
 if(!S.model||c.quiz||lessonOnline()||c.lessonModel==='')return run(operation,args)
 return lessonModelDialog(operation,args)
}
function lessonModelDialog(operation,args,resend=false){
 if(!S?.model)return modelSettings()
 const course=k, revision=S.modelRevision, enabled=lessonOnline()
 const service=esc(S.providerLabel+' · '+S.model)
 dialog('本课 AI 讲解','<p>Pi 会按 Mentor Skill 的教学方法，结合当前页、学习画像和近期作答来辅导你。</p>'+
  '<p>开启后，这次应用运行中会把讲解所需内容发给 <b>'+service+'</b>，按 API 用量计费。</p>'+
  '<div class="quick"><button id="localLesson" class="pill">'+(enabled?'关闭 AI 讲解':'用本机讲解')+'</button>'+
  (enabled?'':'<button id="onlineLesson" class="p">开启 AI 讲解</button>')+'</div>')
 async function apply(useModel){
  if(k!==course)return
  await run('lessonModel',{enabled:useModel,revision})
  if(k!==course||useModel&&!lessonOnline())return
  if(resend)await send(true)
  else if(operation)await run(operation,args)
 }
 $('localLesson').onclick=()=>apply(false)
 if($('onlineLesson'))$('onlineLesson').onclick=()=>apply(true)
}
async function askAI(){
 if(!S.model)return modelSettings()
 let r=c.next;if(!r)return
 let question=c.messages.slice().reverse().find(m=>m.mine)?.text||''
 let roomId=k
 let p=await rpc('preview',{...r,question})
 if(k!==roomId)return
 dialog('本次发送给 '+p.providerLabel+' 的内容',`<small>${esc(p.model)} · 只发送以下内容，按 API 用量计费。不会发送窗口画面或完整聊天历史。</small>
 ${Object.entries(p.context).map(([label,value])=>`<div><b>${esc(label)}</b><div class="sub" style="overflow-wrap:anywhere;white-space:pre-wrap">${esc(typeof value=='string'?value||'空':JSON.stringify(value,null,1))}</div></div>`).join('')}
 <button id="consent" class="p">确认发送</button>`)
 $('consent').onclick=async function(){this.disabled=true;busy=true;try{await run('ai',{...r,k:roomId,question,consent:p.consent})}finally{this.disabled=false;busy=false;status()}}
}
function evidence(){
 dialog('作答记录',c.proof.slice().reverse().map(e=>`<div class="card"><b>${e.legacy?'旧版记录 · 待验证':esc(e.status)} · ${e.special?'专项练习':'第 '+e.page+' 页'}</b>${esc(e.q)}<small>${e.special?'专项 · ':esc(e.detached?'原材料已移除':S.docs[e.doc]?.name)+' · '}${e.at.replace('T',' ')} · ${e.legacy?'历史数据':'L'+e.stage}</small>${e.plots?graphPair(e.plots):""}作答 · ${esc(e.options[e.choice])}${e.reason?'<small>依据 · '+esc(e.reason)+'</small>':''}</div>`).join('')||'暂无作答。阅读和勾选不会变成独立通过。')
}

function historyView(){dialog('计划调整记录',S.history.slice().reverse().map(h=>`<details><summary>${h.at.replace('T',' ')} · 调整前 v${h.version}</summary>${list(h.plan)}</details>`).join(''))}
