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
 const newer=(await rpc('get')).rooms[k]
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
 const controls=opBtn('确认调整','approve',{id:p.id},'p')+opBtn('换个方案','other',{id:p.id})+opBtn('保留已确认课表','reject',{id:p.id})
 dialog('调整前后对比',`
  <div class="reason">${esc(p.explanation||'请检查时段和学科。')}</div>
  <small>每日 ${esc(p.opts.start)} 起 ${p.opts.minutes} 分钟${p.today!=null?'，仅今天 '+p.today+' 分钟':''}，最多排 90 天</small>
  <small>${esc(p.opts.exceptions)}</small>${gap(p)}
  ${old?`<details><summary>上份草案${old.today!=null?' · 今天 '+old.today+' 分钟':''}</summary>${opBtn('恢复这份草案','restoreProposal',{id:p.id})}${list(old.plan)}</details>`:''}
  <div class="grid plan-diff">${block('已确认',S.plan)}${block('本次建议',p.plan)}</div>
  <div class="compare-actions">${controls}</div>`)
}
function proposalSummary(p){
 const old=p.previous, origin=p.source
 const minutes=p.today==null?'按每日空档':('今天 '+p.today+' 分钟')
 return `<small class="draft-limit">${minutes}${old?'　上份草案已保留':''}</small>
  <p class="reason">${esc(p.explanation)}</p>
  <div class="quick">
   ${old?opBtn('恢复上份草案'+(old.today!=null?' · '+old.today+' 分钟':''),'restoreProposal',{id:p.id}):''}
   ${origin&&origin!=='home'&&S.rooms[origin]?btn('回到'+S.rooms[origin].name,"selectRoom('"+origin+"')",'ArrowRight','pill'):''}
  </div>`
}
