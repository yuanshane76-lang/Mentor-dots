// Compare-and-swap per teacher. A second editor may not silently overwrite newer work.
let draftQueue=Promise.resolve(),editTimer,dirty=false,baseVersion=0,conflict=false
function syncComposer(room,change=false){
 if(change){dirty=false;conflict=false}
 if(!dirty){
  baseVersion=room.draftVersion||0
  const next=room.draft||''
  if($('msg').value!==next)$('msg').value=next
 }
}
function saveComposer(){
 clearTimeout(editTimer)
 const id=k,value=$('msg').value
 if(!S?.rooms[id]||conflict)return draftQueue
 if(!dirty&&value===(S.rooms[id].draft||''))return draftQueue
 dirty=true
 draftQueue=draftQueue.then(async()=>{
  if(k!==id||conflict)return
  try{
   const latest=(await rpc('scratch',{k:id,text:value,revision:baseVersion})).rooms[id]
   if(id!==k)return
   baseVersion=latest.draftVersion
   Object.assign(S.rooms[id],{draft:value,draftVersion:baseVersion})
   dirty=$('msg').value!==value
  }catch(e){
   if(id!==k)return
   conflict=true;dirty=true;info(e.message)
  }
 })
 return draftQueue
}
function markDraft(){
 dirty=true;resizeInput();clearTimeout(editTimer);editTimer=setTimeout(saveComposer,320)
}
async function flushDraft(){
 await saveComposer()
 if(!conflict)return true
 const state=await rpc('get'),newer=state.rooms[k]
 if(!newer){
  switchRoom(state);S=state;paint(false)
  info('这门课程已被删除。')
  return false
 }
 if(!confirm('另一窗口更新了草稿。保留本窗口的文字并替换另一份？\n\n另一窗口：'+(newer.draft||'已清空')))return false
 baseVersion=newer.draftVersion||0;conflict=false
 await saveComposer()
 return !conflict
}

function compareProposal(){
 const p=S.proposal
 if(!p)return info('草案已过期，请重新生成。')
 const old=p.previous
 const block=(title,plan)=>`<section class="compare"><strong>${title}</strong>${list(plan)}</section>`
 const controls=opBtn('确认调整','approve',{id:p.id},'p')+opBtn('换个方案','other',{id:p.id})+opBtn('保留现有安排','reject',{id:p.id})
 dialog('调整前后对比',`
  <div class="compare-scroll" tabindex="0" role="region" aria-label="学习安排对比">
  ${p.explanation?`<div class="reason">${esc(p.explanation)}</div>`:''}
  ${p.today!=null?`<small>今天可用 ${p.today} 分钟</small>`:''}${gap(p)}${handoffs(p,true)}
  ${old?`<details><summary>上份草案${old.today!=null?' · 今天 '+old.today+' 分钟':''}</summary>${opBtn('恢复这份草案','restoreProposal',{id:p.id})}${list(old.plan)}</details>`:''}
  <div class="grid plan-diff">${block('已确认',S.plan)}${block('本次建议',p.plan)}</div>
  </div>
  <div class="compare-actions">${controls}</div>`)
}
function proposalSummary(p){
 const old=p.previous, origin=p.source
 return `${p.today!=null?`<small class="draft-limit">今天可用 ${p.today} 分钟</small>`:''}
  <p class="reason">${esc(p.explanation)}</p>${handoffs(p)}
  <div class="quick">
   ${old?opBtn('恢复上份草案'+(old.today!=null?' · '+old.today+' 分钟':''),'restoreProposal',{id:p.id}):''}
   ${origin&&origin!=='home'&&S.rooms[origin]?btn('回到'+S.rooms[origin].name,"selectRoom('"+origin+"')",'ArrowRight','pill'):''}
  </div>`
}

function sampleBanner(){
 return `<div class="demo-bar"><strong>示例课</strong><span>${S.today.slice(5).replace('-',' 月 ')} 日 · 模拟时间</span>
  ${btn('模拟次日复测',"run('nextDay')",'History','pill')}${btn('退出示例',"rpc('quit')",'X','pill')}</div>`
}
function nextAction(){
 const all=Object.entries(S.rooms).filter(([key,r])=>key!=='home'&&!r.archive)
 const todo=all.flatMap(([key,r])=>r.reviews.map(e=>({key,r,e})))
 todo.sort((a,b)=>(a.e.level>=3)-(b.e.level>=3)||(a.r.exam||'9999').localeCompare(b.r.exam||'9999')||a.e.due-b.e.due)
 let item=todo[0]
 if(!item){
  const waiting=all.find(([,r])=>r.quiz)||all.find(([,r])=>r.pending.length)
  if(!waiting)return ''
  const [key,r]=waiting
  return `<section class="sheet resumeBox"><small>上次停在这里 · ${esc(r.name)}</small><h3>${esc(r.quiz?.label||r.quiz?.concept||r.pending.at(-1).label||r.pending.at(-1).concept)}</h3>
    <div class="quick">${r.quiz?btn('接着作答',"selectRoom('"+key+"')",'Play','p'):opBtn('继续暂放的题','resume',{k:key,id:r.pending.at(-1).id},'p')}</div></section>`
 }
 const {key,r,e}=item
 const why=e.focus||(['需要验证','上次尚未独立完成','上次用过提示'][e.level]||'到了间隔复测的时间')
 const same=!!r.quiz
 return `<section class="sheet resumeBox"><small>今天先试这一题　/　${esc(r.name)}　/　约 5 分钟</small>
  <h3>${esc(same?r.quiz.label||r.quiz.concept:e.concept)}</h3><p>${same?'先接上没答完的题，复测可以稍后再做。':esc(why)+'。换个情境，再独立判断一次。'}</p>
  <div class="quick">${same?btn('接着作答',"selectRoom('"+key+"')",'Play','p'):opBtn('独立试一次','reviewPoint',{k:key,concept:e.concept},'p')}
   ${opBtn('晚点提醒','later',{k:key})}</div></section>`
}

// A typed answer belongs to one question, not the teacher's message composer.
// Serialize local edits so a slow response cannot overwrite a later keystroke.
let answerEditor=null
function bindAnswer(el,q,input){
 const editor=answerEditor={id:q.id,room:k,text:input?.text||'',saved:input?.text||'',
                            revision:input?.revision||0,writing:null,timer:null,failed:false}
 el.value=editor.text
 el.oninput=()=>{
  editor.text=el.value
  clearTimeout(editor.timer)
  editor.timer=setTimeout(()=>saveAnswer(editor),180)
 }
 el.onblur=()=>saveAnswer(editor)
}
function answerEditing(){
 return answerEditor&&(answerEditor.writing||answerEditor.saved!==answerEditor.text)
}
function discardAnswer(id){
 if(answerEditor?.id===id){clearTimeout(answerEditor.timer);answerEditor=null}
}
async function saveAnswer(editor){
 clearTimeout(editor.timer)
 if(editor.writing)return editor.writing
 if(editor.saved===editor.text||editor.failed)return
 editor.writing=(async()=>{
  try{
   while(editor.saved!==editor.text){
    const text=editor.text
    const result=await rpc('answerScratch',{k:editor.room,id:editor.id,revision:editor.revision,text})
    editor.revision=result.revision;editor.saved=text
   }
  }catch(e){editor.failed=true;info(e.message)}
 })()
 await editor.writing
 editor.writing=null
}
async function flushAnswer(){
 const edit=answerEditor
 if(!edit)return true
 await saveAnswer(edit)
 if(!edit.failed)return true
 const state=await rpc('get',{k:edit.room}),room=state.rooms[edit.room]
 if(!room){
  discardAnswer(edit.id)
  if(k===edit.room){switchRoom(state);S=state;paint(false)}
  info('这门课程已被删除。')
  return false
 }
 if(room.quiz?.id!==edit.id||room.quiz.awaitingReason){
  info('题目已变化。草稿没有提交，请查看当前题。')
  discardAnswer(edit.id);S=state;paint(false)
  return false
 }
 if(!confirm('另一窗口保存了“'+(room.answerInput?.text||'空白')+'”。要改用本窗口的“'+edit.text+'”吗？')){
  discardAnswer(edit.id);S=state;paint(false)
  return false
 }
 edit.revision=room.answerInput.revision;edit.failed=false
 await saveAnswer(edit)
 return !edit.failed
}

function stepActions(m){
 const read=btn('看原页','read()','BookOpen','pill')
 const map=(m.lessonPoint||c.outline?.mode==='wiki')?btn('学习地图','courseMap(false,true)','Waypoints','pill'):''
 if(m.lessonEnd)return `<div class="quick stepActions">${c.position?opBtn('试一道题','quiz',{},'p'):read}${btn('选择课件',"showPanel('docs')",'FolderOpen','pill')}${map}</div>`
 if(c.goalBrief?.finished)return '<div class="quick stepActions">'+
  opBtn('继续这个目标','setLearningIntent',{mode:'resume',revision:c.goalBrief.revision},'p')+read+map+'</div>'
 const request=(text,style)=>lessonButton(text,'lesson',{text},style)
 const source=m.lessonSource
 const canRead=source&&c.ids.includes(source.doc)?'':read
 if(source?.citation&&c.outline?.mode==='wiki')return `<div class="quick stepActions">
  ${lessonButton('接着学','lesson',{text:'继续学'},'p')}${map}
 </div>`
 if(m.lessonIntent==='stuck')return `<div class="quick stepActions">
  ${request('懂了，继续','p')}${request('还是没懂')}${map}${canRead}
 </div>`
 const next=c.outline?.mode!=='wiki'&&source&&source.doc===c.next?.doc&&source.page===c.next?.page&&
  Number.isInteger(m.lessonNextPage)&&m.lessonNextPage>source.page
  ?`<small>下一点在第 ${m.lessonNextPage} 页</small>`:''
 return `<div class="quick stepActions">
  ${request('继续','p')}${request('换个例子')}${request('没看懂')}
  ${opBtn('试一道题','quiz')}${map}${canRead}${next}
 </div>`
}
function returnToLesson(){
 const msg=c.messages.at(-1)
 const waiting=c.pending.at(-1)
 const due=c.opening?.review?null:c.reviews[0]
 const pos=c.position
 const bits=[]
 if(waiting){
  const clue=waiting.awaitingReason?'还差理由':waiting.stage?'已用提示':'还没答完'
  bits.push(`<div><small>${esc(waiting.label||waiting.concept)} · ${clue}</small>
    ${opBtn('接着作答','resume',{id:waiting.id},msg?.lessonStep?'pill':'p')}</div>`)
 }
 if(due&&due.concept!==waiting?.concept){
  const why=due.focus||(['待验证','上次尚未独立完成','上次用过提示'][due.level]||'已到间隔复测时间')
  bits.push(`<div><small>${esc(due.concept)} · ${esc(why)}</small>${opBtn('独立复测','reviewPoint',{concept:due.concept},waiting||msg?.lessonStep?'pill':'p')}</div>`)
 }
 if(!bits.length&&!msg?.lessonStep&&!msg?.lessonEnd&&pos?.line&&msg?.action!=='read'){
  const topic=pos.topic&&c.messages.findLast(row=>row.lessonPoint===pos.topic&&row.lessonTopic)?.lessonTopic
  if(pos.topic||c.next?.doc===pos.doc&&c.next.page===pos.page){
   const resume=topic?`上次学到 ${topic}`:`上次学到第 ${pos.page} 页 · ${pos.line.slice(0,48)}`
   bits.push(`<div><small>${esc(resume)}</small>${opBtn('继续讲','lesson')}</div>`)
  }
 }
 return bits.length?`<section class="backToClass" aria-label="接着学">${bits.join('')}</section>`:''
}
