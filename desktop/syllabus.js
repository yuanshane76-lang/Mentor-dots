// Every action below keeps the course id and original page. A source link
// is navigation only; it cannot update a score or mark a lesson complete.
let syllabusView,reviewTicket
function outlineEntry(tiny){
 const o=c.outline
 const text=productionLearning()&&o?.mode!=='wiki'?'等待 Dot 整理':o?`${o.mode==='wiki'?'已整理':o.mode?'本地候选':'旧索引 · 打开后更新'} · ${o.topics} 个概念 · ${o.shared} 个跨材料 · ${o.links} 条先修关系`:'按原页整理概念、别名与先修关系'
 if(tiny)return `<small>${esc(text)}</small>${!productionLearning()&&!S.sample&&c.ids.length&&!c.archive?'<label><input type="checkbox" id="previewMap"> 保存后进入 AI 备课，确认才发送</label>':''}`
 return `<button class="outlineEntry" onclick="courseMap()">${ico('Waypoints',20)}<span><b>学习地图</b><small>${esc(text)}</small></span>${ico('ChevronRight',16)}</button>`
}
function handoffs(p,open=false){
 if(!p.team)return ''
 return `<details class="exchange" ${open?'open':''}><summary>安排依据 · ${p.team.reports.length} 个主题</summary>
 ${p.team.reports.map(r=>`<div class="reportRow"><div><b>${esc(S.rooms[r.k].name)}</b><small>${r.cutoff?esc(r.cutoff.replace('T',' '))+' 前':'未设截止时间'} · ${r.reviews} 项复测${r.promoted?' · 前置 '+r.promoted+' 项先修':''}${r.combined?' · 合并 '+r.combined+' 页重复任务':''}</small></div><div>今天 ${r.today} 分钟<small>全程排入 ${r.allocated} / ${r.requested} 分钟</small>${r.remaining?`<small class="note">还缺 ${r.remaining} 分钟</small>`:''}</div></div>`).join('')}</details>`
}
function receiptPanel(){
 const team=S.coordination
 if(!team||team.version!==S.version||!team.receipts.length)return ''
 return `<details class="exchange"><summary>安排调整记录</summary>${team.receipts.map(r=>`<div class="reportRow"><div>${esc(S.rooms[r.k]?.name)}<small>新增 ${r.added}　调整 ${r.moved}　移出 ${r.removed}</small></div><small>${r.notified?'已同步到对话':'已更新日程'}</small></div>`).join('')}</details>`
}
function preparationRecords(prep,byId,warnings){
 const covered=new Set()
 const files=(prep?.coverage||[]).flatMap(({doc,ranges,reason})=>{
  const file=byId.get(doc)
  if(!file)return []
  const pages=ranges.map(([first,last])=>{
   const label=first===last?`第 ${first} 页`:`第 ${first}–${last} 页`
   const source=`${file.name} · ${label}`
   if(reason)covered.add(`${source}有片段未纳入课程。${reason}。`)
   else{
    covered.add(`${source}有部分内容未纳入课程本体。`)
    covered.add(`${source}所在批次的结果未通过验证。`)
   }
   return btn(label,'readSource('+JSON.stringify({doc,page:first})+')','BookOpen','pill')
  }).join('')
  return `<div class="coverageFile"><b>${esc(file.name)}</b><small>${esc(reason||'历史记录只保留了涉及的页码。')}</small>
   <div class="coveragePages">${pages}</div></div>`
 }).join('')
 const notes=warnings.filter(w=>!covered.has(w))
 if(prep?.phase==='ready'&&prep.reason)notes.unshift(prep.reason)
 if(!files&&!notes.length)return ''
 return `<details class="exchange"><summary>整理记录</summary>
  ${files?'<small>以下页码涉及未整理成知识点的片段。点击页码可打开原页。</small>':''}${files}
  ${notes.map(w=>`<small>${esc(w)}</small>`).join('')}</details>`
}
function studyPathView(v){
 const units=v.graph.studyPath||[]
 if(!units.length)return routeHead(v)
 const progress=v.network.pathProgress
 const count=units.reduce((sum,unit)=>sum+unit.topics.length,0)
 const extra=units.some(unit=>unit.topics.includes(progress.active))?null:v.topics.get(progress.active)
 return `<section class="studyPath" aria-labelledby="studyPathTitle">
  <div class="studyPathIntro"><h3 id="studyPathTitle">学习主线</h3>${c.goalBrief?.text?`<small>${esc(c.goalBrief.text)}</small>`:''}
   ${progress.visited?`<small class="studyProgress">已接触 ${progress.visited} / ${count} 个</small>`:''}</div>
  ${extra?`<div class="studyAside"><small>正在讨论</small>${studyPoint(extra,'current')}</div>`:''}
  ${routeHead(v)}
  <ol class="studyUnits" aria-label="按顺序学习">${units.map((unit,index)=>studyBranch(v,unit,index)).join('')}</ol>
 </section>`
}
function studyBranch(v,unit,index){
 const points=v.network.points
 const topics=unit.topics.map(id=>v.topics.get(id)).filter(Boolean)
 const states=topics.map(n=>points[n.id].pathState)
 const state=['current','next','visited'].find(value=>states.includes(value))||'locked'
 const tag=state==='current'?'正在学':state==='next'?'接下来':''
 const active=topics[states.indexOf('current')]
 const goal=active&&(unit.outcome||active.goal||active.summary)
 const edge=active&&v.graph.edges.find(e=>e.doc&&e.confirmed!==false&&!e.suggested&&[e.before,e.after].includes(active.id))
 const related=edge&&v.topics.get(edge.before===active.id?edge.after:edge.before)
 return `<li data-state="${state}"><span class="studyNumber" aria-hidden="true">${index+1}</span><div class="studyUnit">
  <div class="studyUnitHeading"><h4>${esc(unit.title)}</h4>${tag?`<small>${tag}</small>`:''}</div>
  <ol class="studyTopics" aria-label="${esc(unit.title)}的知识点">${topics.map((n,i)=>{
   const point=points[n.id], status=point.pathState
   const evidence=i===0?null:v.graph.edges.find(e=>e.before===topics[i-1].id&&e.after===n.id&&e.confirmed!==false&&!e.suggested)
   const linked=evidence?`<span class="studyEvidence" title="${esc(evidence.reason)}" aria-label="有原文先修依据">先修</span>`:''
   return `<li data-state="${status}">${linked}${studyPoint(n,status)}</li>`
  }).join('')}</ol>
  ${goal?`<p class="studyPointGoal">${esc(goal)}</p>`:''}
  ${related?`<div class="studyRelated"><span>${edge.after===active.id?'先修':'后续'} · ${esc(related.label)}</span>
    ${btn('查看原文依据','readSource('+JSON.stringify({doc:edge.doc,page:edge.page})+')','BookOpen','pill')}</div>`:''}
 </div></li>`
}
function studyPoint(n,status){
 const label=({current:'正在学',visited:'已聊到',next:'可以开始',locked:'待学'})[status]
 const name=`<span class="studyPointMark" aria-hidden="true"></span><span>${esc(n.label)}</span>`
 const attrs=`class="studyPoint" aria-label="${esc(`${n.label} · ${label}`)}"`
 if(status==='locked')return `<span ${attrs} role="button" aria-disabled="true">${name}</span>`
 return `<button ${attrs} ${status==='current'?'aria-current="step"':''} ${status==='next'&&c.quiz?'disabled':''}
   onclick="${status==='next'?'startStudyPoint':'jumpTopic'}(${n.i})">${name}</button>`
}
function startStudyPoint(i){
 const v=syllabusView,n=v.nodes[i],point=v.network.points[n.id]
 if(k!==v.owner||busy||pending||point.pathState!=='next'||!point.ref||c.quiz)return
 if(v.graph.mode==='wiki'&&v.network.nextLesson?.id===n.id)return learnNext(v.network.nextLesson)
 return teachPoint(point.ref.doc,point.ref.page,point.ref.line,n.id)
}
async function courseMap(reset=false,focusCurrent=false){
 if(reviewTicket)await cancelReview()
 const owner=k
 if(owner==='home')return
 const data=await rpc(reset?'resetMap':'courseMap',{revision:syllabusView?.revision})
 if(owner!==k)return
 const {graph:g,files}=data,wiki=g.mode==='wiki'
 if(productionLearning()&&!wiki){
  const phase=c.preparation?.phase
  const action=phase==='running'?'Dot 正在制定学习计划，完成后会在对话中更新。':
    ['failed','stopped'].includes(phase)?btn('返回课程对话',"$('modal').close()",'MessageCircle','p'):existingPlanAction()
  dialog('学习地图',`<p>备课完成后，就可以沿着地图上的学习主线逐点学习。</p>${action}`)
  return
 }
 const byId=new Map(files.map((d,i)=>[d.id,{...d,n:i+1}]))
 const warnings=[...g.warnings,...files.flatMap(d=>d.warnings.map(w=>d.name+' · '+w))]
 if(g.pendingDocs?.length)warnings.unshift('有 '+g.pendingDocs.length+' 份新增材料尚未纳入已确认的 Wiki，请重新备课。')
 const nodes=g.nodes.map((n,i)=>({...n,i,shared:new Set(n.refs.map(r=>r.doc)).size,
   terms:[n.label,n.chapter,n.summary,n.goal,...n.aliases,...n.refs.flatMap(r=>[r.quote,r.context||''])].join(' ').normalize('NFKC').toLowerCase()}))
 syllabusView={...data,owner,byId,nodes,topics:new Map(nodes.map(n=>[n.id,n])),limit:40}
 const reviewed=nodes.filter(n=>n.note).length
 const pages=files.reduce((s,d)=>s+d.pages,0)
 const ai=!wiki&&S.model&&!data.archive&&!S.sample&&nodes.length>reviewed
 const title=esc(c.name)
 dialog('学习地图',`<div class="syllabus">
 <div class="syllabusTop"><div><strong>${title}</strong><small>${files.length} 份材料 · ${pages} 页</small></div>
 <div class="mapButtons">${nodes.length?btn('概念关系图','showNetwork()','','pill'):''}${wiki&&!data.archive?btn('编辑','openBuilder(true)','','pill'):''}${!S.sample&&!data.archive&&files.length&&c.preparation?.phase!=='running'?btn(wiki?'重新备课':'手动备课','openBuilder()','','pill'):''}</div></div>
 ${!wiki&&!S.sample&&!c.preparation&&!data.archive&&files.length&&!c.outline?.checked?existingPlanAction():''}
 ${studyPathView(syllabusView)}
 <details id="allTopics" class="topicIndex" ${g.studyPath?.length?'':'open'}>
 <summary>${wiki?'全部概念':'候选概念'} <span>${nodes.length} 个</span></summary>
 <div class="mapFilters"><input id="topicSearch" type="search" placeholder="查术语、英文别名或原句" aria-label="查知识点" oninput="filterTopics()">
 <select id="mapFile" aria-label="筛选课件" onchange="filterTopics()"><option value="">全部课件</option>${files.map((d,i)=>`<option value="${d.id}">${i+1} · ${esc(d.name)}</option>`).join('')}</select>
 <select id="mapType" aria-label="筛选关联" onchange="filterTopics()"><option value="">全部知识点</option><option value="shared">跨材料</option><option value="link">有先修关系</option><option value="ai">有概念解释</option><option value="due">到期复测</option><option value="learn">待验证</option></select></div>
 <div class="mapGrid"><div id="topicList" aria-label="知识点目录"></div><article id="topicDetail" aria-live="polite"></article></div>
 </details>
 ${preparationRecords(c.preparation,byId,warnings)}
 <div class="mapButtons">${btn('学习画像','openPortrait(k)','','pill')}${!data.archive?btn('问 Mentor 下一步','askMentor()','Target','pill'):''}${ai?btn('逐条校订','mapPreview(1)','','pill'):''}${!productionLearning()&&(wiki||g.audits?.length||reviewed)?btn('重建索引','resetMap()','','pill'):''}</div>
 ${g.audits?.length?`<details class="exchange"><summary>AI 校订记录 · 最近 ${g.audits.length} 批</summary>${g.audits.map((a,i)=>`<small>第 ${i+1} 批 · Dot 提出 ${a.proposed} 条，独立复核排除 ${a.vetoed} 条，本地校验拒绝 ${a.rejected} 条。保留短释 ${a.noted} 条、合并 ${a.merged} 组、加入先修 ${a.added} 条。</small>`).join('')}</details>`:''}
 </div>`)
 const form=$('form')
 form.scrollTop=0
 filterTopics()
 const current=form.querySelector('.studyPoint[aria-current="step"]')
 if(focusCurrent&&current)current.scrollIntoView({block:'nearest'})
}
function resetMap(){
 if(confirm('这会清除已确认的 Wiki、转写和学习顺序，并从原页重建。确定继续？原课件、学习进度和课表不变。'))return courseMap(true)
}
function filterTopics(more=false){
 const v=syllabusView,query=$('topicSearch').value.trim().normalize('NFKC').toLowerCase(),file=$('mapFile').value,type=$('mapType').value
 const linked=new Set(v.graph.edges.flatMap(e=>[e.before,e.after]))
 v.limit=more?v.limit+40:40
 const rows=v.nodes.filter(n=>(!file||n.refs.some(r=>r.doc===file))&&n.terms.includes(query)
   &&(!type||(type==='shared'?n.shared>1:type==='link'?linked.has(n.id):type==='due'?v.network.points[n.id]?.reviewDue:type==='learn'?!v.network.points[n.id]?.verified:n.note||n.summary)))
 v.rows=rows
 const menu=$('topicList'),top=more?menu.scrollTop:0
 const groups=new Map()
 for(const n of rows){
  const f=v.byId.get(file||n.refs[0].doc)
  const heading=n.chapter||f.name
  if(!groups.has(heading))groups.set(heading,[])
  groups.get(heading).push(n)
 }
 let remaining=v.limit
 menu.innerHTML=[...groups].map(([heading,topics])=>{
  if(remaining<=0)return ''
  const visible=topics.slice(0,remaining)
  remaining-=visible.length
  return `<small class="mapHeading">${esc(heading)}</small>`+visible.map(n=>
   `<button id="topic-${n.i}" class="topicRow" onclick="topicDetail(${n.i})"><span>${esc(n.label)}${v.network.points[n.id]?.verified?'<small>已独立验证</small>':''}</span>${n.shared>1?`<em>${n.shared} 份</em>`:''}</button>`
  ).join('')
 }).join('')+(rows.length>v.limit?btn('再显示 40 项 · 共 '+rows.length+' 项','filterTopics(true)','','pill'):'')
 menu.scrollTop=top
 if(rows.length)topicDetail(more&&rows.includes(v.selected)?v.selected.i:rows[0].i)
 else $('topicDetail').innerHTML='<p>未找到匹配的知识点。可以更换关键词或查看原课件。</p>'
}
function jumpTopic(i){
 const v=syllabusView
 $('allTopics').open=true
 if(!$('topic-'+i)){
  $('topicSearch').value='';$('mapFile').value='';$('mapType').value=''
  v.limit=v.nodes.length;filterTopics(true)
 }
 topicDetail(i);$('topic-'+i)?.scrollIntoView({block:'nearest'})
}
function topicDetail(i,count=12){
 const v=syllabusView,n=v.nodes[i],el=$('topicDetail')
 if(!n)return
 v.selected=n
 document.querySelectorAll('.topicRow').forEach(b=>b.setAttribute('aria-pressed',String(b.id==='topic-'+i)))
 const edges=v.graph.edges.filter(e=>[e.before,e.after].includes(n.id))
 const main=$('mapFile').value
 const refs=[...n.refs].sort((a,b)=>Number(b.doc===main)-Number(a.doc===main))
 const name=n.label.toLowerCase().replace(/^the /,'')
 const aliases=n.aliases.filter(alias=>alias.toLowerCase().replace(/^the /,'')!==name)
 const top=count>12?el.scrollTop:0
 el.innerHTML=`<small>概念　/　${n.shared} 份材料　·　${n.refs.length} 处出处</small><h2>${esc(n.label)}</h2>
 ${aliases.length?`<p class="altNames">别名　${esc(aliases.join('　/　'))}</p>`:''}
 ${n.summary?`<div class="mapNote"><p>${esc(n.summary)}</p>${n.goal?`<small>学完能做到</small><b>${esc(n.goal)}</b>`:''}</div>`:''}
 ${topicNetwork(v,n,edges)}
 ${n.note?`<div class="mapNote">${esc(n.note.summary)}<small>AI 短释 · 待核对　依据「${esc(n.note.quote)}」</small></div>`:''}
 ${edges.map(e=>{
  const pre=e.after===n.id,t=v.topics.get(pre?e.before:e.after)
  return `<div class="edge">${pre?'先修概念':'后续概念'}　${btn(t.label,'jumpTopic('+t.i+')','ArrowRight','pill')}<small>${esc(e.reason)} · ${e.suggested?(e.manual?'自行指定':'已采纳的教学建议'):esc(v.byId.get(e.doc)?.name)+' 第 '+e.page+' 页'}</small></div>`
 }).join('')}
 ${refs.slice(0,count).map(r=>{
   const d=v.byId.get(r.doc),due=c.reviews?.some(q=>q.doc===r.doc&&q.page===r.page)
   const attrs=[r.corrected?"已确认校读稿":d.ocr.includes(r.page)?'OCR，请核对':'',due?'本页有待复测题':'',d.paused?'已暂停':'',d.excluded?'不纳入排课':''].filter(Boolean)
   return `<section class="mapSource"><b>${esc(d.name)}　·　第 ${r.page} 页</b>${attrs.length?`<small>${attrs.join(' · ')}</small>`:''}
    <p>${esc(r.quote)}</p>${r.context?`<small>${esc(r.context)}</small>`:''}
    ${btn('打开原页',`readSource({doc:'${r.doc}',page:${r.page}})`,'BookOpen','pill')}
    ${!d.paused&&!c.quiz?btn('讲这一点',`teachPoint('${r.doc}',${r.page},${r.line})`,'Play','pill'):''}</section>`
 }).join('')}${refs.length>count?btn('查看更多出处','topicDetail('+i+','+(count+20)+')','','pill'):''}`
 el.scrollTop=top
}
async function teachPoint(doc,page,line,topic=syllabusView.selected.id){
 const v=syllabusView
 if(k!==v.owner)return info('学科已切换，请重新打开。')
 return tutorLesson('teachPoint',{doc,page,line,topic,revision:v.revision})
}
async function mapPreview(limit){
 const v=syllabusView
 if(reviewTicket?.started)return
 const p=await rpc('mapPreview',{limit,k:v.owner})
 if(v!==syllabusView||!$('modal').open||v.owner!==k)return
 reviewTicket={...p,owner:v.owner}
 const count=p.groups.reduce((sum,g)=>sum+g.length,0)
 dialog('预览 AI 校订',`<div class="mapConsent"><b>${esc(p.providerLabel)} · ${esc(p.model)} · ${count} 个知识点</b>
 <p>先由 Dot 提取术语、先修关系与中文短释，再由同一模型在独立对话中核对。最后在本机检查引用。不会修改课表或掌握记录。</p>
 <label>本次校订范围<select onchange="mapPreview(+this.value)">${[[1,'下一批'],[4,'最多四批'],[0,'全部未补充短释的知识点']].map(([id,s])=>`<option value="${id}" ${limit===id?'selected':''}>${s}</option>`).join('')}</select></label>
 <p>共 ${p.groups.length} 批，最多 ${p.maxCalls} 次按量计费请求。发送下列编号、术语、别名和原文片段，复核时还会发送第一轮建议。请检查摘录是否包含私人内容。</p>
 <details><summary>检查全部出站摘录</summary><pre>${esc(JSON.stringify(p.groups,null,2))}</pre></details>
 <div id="mapRun" role="status">${btn('返回','courseMap()','','pill')} ${btn('确认并开始校订','reviewMap()','','p')}</div></div>`)
}
async function cancelReview(){
 const p=reviewTicket
 if(!p)return
 reviewTicket=null
 await rpc('mapStop',{k:p.owner,consent:p.consent})
}
$('modal').addEventListener('close',()=>{if(!$('modal').open&&reviewTicket)void cancelReview()})
async function reviewMap(){
 const p=reviewTicket,output=$('mapRun')
 if(!p||p.started)return
 p.started=true
 $('form').querySelector('select').disabled=true
 try{
  for(let index=0;index<p.groups.length;index++){
   if(p!==reviewTicket||k!==p.owner||!$('modal').open)return
   output.innerHTML=`<small>正在校订第 ${index+1} / ${p.groups.length} 批。停止后不再发送后续请求，已发出的请求可能计费。</small>${btn('停止','cancelReview().then(()=>courseMap())')}`
   await rpc('mapReview',{k:p.owner,index,consent:p.consent})
  }
  if(p===reviewTicket){reviewTicket=null;await courseMap()}
 }catch(e){
  if(p!==reviewTicket)return
  await cancelReview()
  output.innerHTML=`<small>${esc(e.message)}</small>${btn('返回学习地图','courseMap()')}`
 }
}
