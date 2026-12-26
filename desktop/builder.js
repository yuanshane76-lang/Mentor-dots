// A preview belongs to one course, one model revision and one dialog.
let prep=null
const isPrep=p=>p===prep&&k===p.owner&&$('modal').open&&!!document.querySelector('.builder')
function prepDialog(title,body) {
 dialog(title,`<div class="builder">${body}</div>`)
}
const callPrep=(p,op,data={})=>rpc(op,{k:p.owner,token:p.token,...data})
async function stopPrep(back=true){
 const p=prep
 prep=null
 if(p)await callPrep(p,'buildStop').catch(()=>{})
 if(back&&p?.owner===k)await courseMap()
}
$('modal').addEventListener('close',()=>{if(!$('modal').open&&prep)void stopPrep(false)})
async function openBuilder(edit=false){
 const v=syllabusView
 if(!v||v.owner!==k||prep||(!edit&&!ensureTeacherModel()))return
 const p=prep={owner:k,objective:v.graph.objective||[c.scope,c.profile?.goal,c.profile?.depth].filter(t=>t&&t!=='随材料').join(' · ').slice(0,500),index:0}
 prepDialog('课程备课','<small>正在本机检查原页和课件范围…</small>')
 try{
  const data=await rpc(edit?'buildEdit':'buildStart',{revision:v.revision})
  if(!isPrep(p)){void callPrep({...p,...data},'buildStop').catch(()=>{});return}
  Object.assign(p,data)
  if(edit)showDraft()
  else prepHome()
 }catch(e){
  if(prep===p){prep=null;await courseMap();info(e.message)}
 }
}
const prepName=(p,id)=>p.files.find(f=>f.id===id)?.name||''
function prepHome(){
 const p=prep, fixed=(doc,page)=>p.corrected.some(r=>r.doc===doc&&r.page===page)
 const cards=p.files.map((f,i)=>{
  const flags=p.flags.filter(r=>r.doc===f.id), ranks=new Map(flags.map(r=>[r.page,r.priority])), checked=p.corrected.filter(r=>r.doc===f.id).length
  return `<div class="fileCheck"><div><b>${esc(f.name)}</b><small>${f.pages} 页　·　${flags.length} 页需核对${checked?'　·　已校读 '+checked+' 页':''}${f.excluded||f.paused?'　·　未排课，仍参与备课':''}</small></div>
   <select id="readPage${i}" aria-label="选择核对页">${Array.from({length:f.pages},(_,ix)=>ix+1).sort((a,b)=>(ranks.get(a)??5)-(ranks.get(b)??5)).map(n=>`<option value="${n}">第 ${n} 页${fixed(f.id,n)?' · 已校读':ranks.get(n)===0?' · 优先核对':ranks.has(n)?' · 待核对':''}</option>`).join('')}</select>
   ${btn('核对原页','prepPage('+i+')','','pill')}</div>`
 }).join('')
 const route=p.model?`<b>${esc(p.provider)} · ${esc(p.model)}</b>`:'<b>需要连接模型</b>'
 prepDialog('AI 备课',`
  <div class="prepHead"><div><b>${esc(c.name)}</b><small>${p.files.length} 份课件　·　${p.files.reduce((n,f)=>n+f.pages,0)} 页　·　${p.groups.length} 批正文</small></div><span>01　原页核对</span></div>
  <section class="fileChecks">${cards}</section>
  ${p.flags.length?`<details class="mapNotice"><summary>${p.flags.length} 页需留意，优先核对 ${p.flags.filter(x=>x.priority===0).length} 页乱码或缺失</summary>${p.flags.map((r,i)=>`<div class="flagButton">${btn(prepName(p,r.doc)+' · 第 '+r.page+' 页','prepFlag('+i+')','','pill')}<small>${esc(r.reasons.join(' '))}</small></div>`).join('')}</details>`:''}
  <label>学习目标与基础　<small>可选，随正文发送</small><textarea id="prepGoal" rows="2" maxlength="500" placeholder="例如，有线代基础。期末要求能独立写出算法步骤，证明了解即可。" oninput="prep.objective=this.value">${esc(p.objective)}</textarea></label>
  <section class="prepareScope">${route}
  <p>按连续原页提取概念和学习目标，再跨讲合并、找出先修关系。每轮都由同一模型另开对话核对，最后在本机校验引文。</p>
  ${p.model?`<small>最多 ${p.maxCalls} 次按量计费请求，不含手动重试和单页识图。发送下列正文、页码、目标与生成的候选及引用。正文可能含个人信息，不附带原文件、文件名和作答记录。</small>`:'<small>请在模型设置中连接 DeepSeek 或百炼，再重新进入备课。</small>'}
  <details><summary>逐批查看将发送的文字</summary><div class="prepExcerpts">${p.groups.map((g,i)=>`<details><summary>${i+1}　${esc(prepName(p,g.doc))} · 第 ${g.start}–${g.end} 页</summary><pre>${esc(g.rows.map(r=>'P'+r.page+'  '+r.text).join('\n'))}</pre></details>`).join('')}</div></details></section>
  <div class="prepFoot">${btn('返回学习地图','stopPrep()','','pill')}<button class="p" id="beginAuthor" onclick="authorRun()" ${!p.groups.length||!p.model?'disabled':''}>确认发送，生成草稿</button></div>
  <small>${p.groups.length?'草稿在本窗口内保留，关闭即放弃。本次确认只生成草稿，课表照旧。':'没有可用正文，请先核对原页并补充文字。'}</small>`)
}
function prepFlag(i){
 const r=prep.flags[i],index=prep.files.findIndex(f=>f.id===r.doc)
 $('readPage'+index).value=r.page
 return prepPage(index)
}
async function prepPage(i){
 const p=prep,doc=p.files[i].id,page=+$('readPage'+i).value
 if(p.busy)return
 p.busy=true
 try{
  const q=await callPrep(p,'buildPage',{doc,page})
  if(!isPrep(p))return
  p.picture=q.picture
  prepDialog('核对原页',`
   <div class="prepHead"><b>${esc(p.files[i].name)}　·　第 ${page} 页</b><span>本机预览</span></div>
   <small>${esc(p.flags.find(r=>r.doc===doc&&r.page===page)?.reasons.join(' ')||'未标记风险，请对照原文核实。')}</small>
   <div class="proofGrid"><div>${q.image?`<img src="${esc(q.image)}" alt="将发送的原页图">`:`<small>${esc(q.warning)}</small>`}
    <small>${q.ppt?'PPTX 仅取最大嵌入图，不含其他文字、图片和遮挡效果。完整排版请导出 PDF。':'PDF 按整页显示，包含页边信息。'}</small>
    <details><summary>查看本地提取文字</summary><pre>${esc(q.original||'未识别到文字')}</pre></details></div>
    <div><label>${q.ppt?'补充图中文字':'本页完整转写'}<textarea id="transcript" rows="11" maxlength="8000">${esc(q.correction||(q.ppt?'':q.original))}</textarea></label>
    <small id="visionNote">${q.model?`仅将这张图发送到阿里云百炼 · ${esc(q.model)}，单独计费 1 次。识别结果需人工核对。`:'可手动校读。使用识图需有可预览的图片、百炼密钥并启用模型。'}</small>
    ${q.model?btn('确认发送此图，请 AI 转写','readPicture(this)'):''}</div></div>
    <small>${q.ppt?'补充内容将附在本页原文后。':'采用后以本页转写替代备课正文。'}原件保持不变，发布 Wiki 后用于讲解。</small>
    <div class="prepFoot">${btn('返回','prepHome()','','pill')}${btn('恢复原文','correctPage(true)','','pill')}${btn('用于本次备课','correctPage(false)','','p')}</div>`)
 }finally{p.busy=false}
}
async function readPicture(button){
 const p=prep
 if(p.busy)return
 p.busy=true
 const pane=$('transcript')
 document.querySelectorAll('.builder button').forEach(b=>b.disabled=true)
 button.textContent='正在转写…'
 pane.readOnly=true
 try{
  const r=await callPrep(p,'buildRead',{picture:p.picture})
  if(!isPrep(p)||$('transcript')!==pane)return
  p.picture=r.picture
  pane.value=r.text
  $('visionNote').textContent='AI 转写，请校对并编辑。'+(r.uncertain?'疑点 · '+r.uncertain:'尤其留意符号和上下标。')
 }catch(e){
  if(isPrep(p)){prepHome();info(e.message+' 请重新打开原页。')}
 }finally{
  button.remove()
  p.busy=false;pane.readOnly=false
  if(isPrep(p))document.querySelectorAll('.proofGrid ` .prepFoot button').forEach(b=>b.disabled=false)
 }
}
async function correctPage(clear){
 const p=prep,text=clear?'':$('transcript').value
 if(p.busy)return
 if(!clear&&!text.trim())return info('请填写本页内容，或选择恢复原文。')
 p.busy=true
 try{
  const data=await callPrep(p,'buildCorrect',{picture:p.picture,text})
  if(isPrep(p)){Object.assign(p,data);prepHome()}
 }finally{p.busy=false}
}
async function authorRun(){
 const p=prep
 if(p.busy)return
 p.busy=true
 try{
  while(isPrep(p)){
   const g=p.groups[p.index]
   prepDialog('正在备课',`<div class="prepHead"><b>${g?'拆解与复核 · 第 '+(p.index+1)+' / '+p.groups.length+' 批':'跨材料整合与独立复核'}</b><span>02　整理概念与先修关系</span></div>
   <progress value="${p.index}" max="${p.groups.length+1}"></progress>
   <p>${g?esc(prepName(p,g.doc))+' · 第 '+g.start+'–'+g.end+' 页':'检查同义概念、直接先修证据和建议顺序。'}</p>
   <small>已提取 ${p.count||0} 个候选。停止后不再发出下一次请求，已发出的请求可能计费。</small>${btn('停止并返回','stopPrep()')}`)
   const data=await callPrep(p,'buildRun',{ticket:p.ticket,index:p.index,objective:p.objective})
   if(!isPrep(p))return
   Object.assign(p,data)
   if(p.draft){showDraft();return}
  }
 }catch(e){
  if(isPrep(p))prepDialog('备课已暂停',`<p>${esc(e.message)}</p><small>已完成 ${p.index} 批。当前 Wiki、作答记录和课表未改动。重试会重新发送本阶段内容，可能再次计费。</small><div class="prepFoot">${p.index===0?btn('返回调整目标','prepHome()','','pill'):''}${btn('放弃草稿','stopPrep()')}${btn('确认重试本阶段','authorRun()','','p')}</div>`)
 }finally{p.busy=false}
}


function showDraft(){
 const p=prep,g=p.draft
 p.edits={};p.nextEdges=[];p.indexById=new Map(g.nodes.map((n,i)=>[n.id,i]))
 p.choices=new Set(g.suggestions.map((s,i)=>s.suggested?i:-1).filter(i=>i>=0))
 const shared=g.nodes.filter(n=>new Set(n.refs.map(r=>r.doc)).size>1).length
 prepDialog(p.editing?'编辑课程 Wiki':'核对备课草稿',`
  <div class="prepHead"><div><b>${esc(c.name)}　·　${g.nodes.length} 个知识点</b><small>${shared} 个跨材料　·　${g.edges.length} 条原文先修　·　${g.suggestions.length} 条建议顺序</small></div><span>${p.editing?'本机编辑':'03　核对与发布'}</span></div>
  ${g.warnings.length?`<details class="mapNotice"><summary>${g.warnings.length} 条备课提示</summary>${g.warnings.map(w=>`<small>${esc(w)}</small>`).join('')}</details>`:''}
  <div class="draftLayout"><nav id="draftKeys"></nav><div id="draftReader"></div></div>
  <details class="draftLinks" ${g.suggestions.length?'open':''}><summary>学习顺序　·　建议勾选后才纳入排课</summary><div id="courseEdges"></div>
  <div class="addLink"><select aria-label="先学" id="fromTopic"></select><span>→</span><select aria-label="后学" id="toTopic"></select>${btn('添加先修','addLink()','','pill')}</div></details>
  <div class="prepFoot">${btn('放弃更改','stopPrep()','','pill')}<small>更新课程本体，作答和已确认课表保留。未确认的排课草案将失效。</small><button class="p" id="applyWiki" onclick="applyWiki()">确认采用</button></div>`)
 draftKeys();draftPoint(0);draftEdges()
}
function draftKeys(){
 const p=prep
 $('draftKeys').innerHTML=p.draft.nodes.map((n,i)=>`<button onclick="draftPoint(${i})" class="topicRow" aria-pressed="${p.selected===i}"><span>${String(i+1).padStart(2,'0')}　${p.edits[n.id]?.remove?'已移除 · ':''}${esc(p.edits[n.id]?.label??n.label)}</span></button>`).join('')
}
function draftPoint(i){
 const p=prep,n=p.draft.nodes[i],v={...n,...p.edits[n.id]}
 p.selected=i
 document.querySelectorAll('#draftKeys button').forEach((b,j)=>b.setAttribute('aria-pressed',String(j===i)))
 $('draftReader').innerHTML=`
  <div class="draftFields">${[['label','知识点',100],['chapter','章节',120]].map(([key,label,max])=>`<label>${label}<input value="${esc(v[key])}" maxlength="${max}" oninput="editDraft('${key}',this.value)"></label>`).join('')}</div>
  ${[['goal','学完能做什么',400],['summary','概念解释',600]].map(([key,label,max])=>`<label>${label}<textarea rows="2" maxlength="${max}" oninput="editDraft('${key}',this.value)">${esc(v[key])}</textarea></label>`).join('')}
  <div class="draftCites">${n.refs.map(r=>`<small>${esc(prepName(p,r.doc))} · 第 ${r.page} 页${r.corrected?' · 校读稿':''}</small><p>${esc(r.quote)}</p>`).join('')}</div>
  <label><input type="checkbox" ${v.remove?'checked':''} onchange="editDraft('remove',this.checked)"> 移除此点和关联顺序</label>`
 $('draftReader').scrollTop=0
}
function editDraft(key,value){
 const p=prep,n=p.draft.nodes[p.selected]
 ;(p.edits[n.id]??={})[key]=value
 if(['label','remove'].includes(key)){draftKeys();draftEdges()}
}
function draftEdges(){
 const p=prep,g=p.draft, label=id=>esc(p.edits[id]?.label??g.nodes[p.indexById.get(id)].label)
 const chain=e=>`${label(e.before)} → ${label(e.after)}`
 const keep=e=>!p.edits[e.before]?.remove&&!p.edits[e.after]?.remove
 $('courseEdges').innerHTML=g.edges.filter(keep).map(e=>`<div>${chain(e)}<small>原文先修 · ${esc(prepName(p,e.doc))} 第 ${e.page} 页 · ${esc(e.ref?.quote||e.reason)}</small></div>`).join('')+
  g.suggestions.map((e,i)=>keep(e)?`<label><input type="checkbox" ${p.choices.has(i)?'checked':''} onchange="this.checked?prep.choices.add(${i}):prep.choices.delete(${i})"><span>${chain(e)}<small>${e.manual?'自行指定':'教学建议'} · ${esc(e.reason)}</small></span></label>`:'').join('')+
  p.nextEdges.map((e,i)=>keep(e)?`<div>${chain(e)}　${btn('移除','prep.nextEdges.splice('+i+',1);draftEdges()','','pill')}</div>`:'').join('')
 const opts=g.nodes.map((n,i)=>p.edits[n.id]?.remove?'':`<option value="${i}">${label(n.id)}</option>`).join('')
 $('fromTopic').innerHTML=$('toTopic').innerHTML=opts
 if($('toTopic').options.length>1)$('toTopic').selectedIndex=1
}
function addLink(){
 const p=prep,n=p.draft.nodes
 const before=n[+$('fromTopic').value]?.id,after=n[+$('toTopic').value]?.id
 if(!before||!after||before===after)return info('请选择两个不同的知识点。')
 p.nextEdges.push({before,after});draftEdges()
}
async function applyWiki(){
 const p=prep
 if(p.busy)return
 p.busy=true
 const button=$('applyWiki')
 button.disabled=true
 try{
  await callPrep(p,'buildApply',{edits:p.edits,choices:[...p.choices],links:p.nextEdges})
  if(!isPrep(p))return
  prep=null
  await run('get',{},false)
  if(p.owner===k)await courseMap()
 }finally{p.busy=false;button.disabled=false}
}

// Focused network: one selected point, its prerequisites and its successors.
function routeHead(v){
 const network=v.network, next=network?.next, a=network?.summary
 if(!a||!a.topics)return ''
 if(!next&&!c.quiz&&!a.verified)return ''
 const first=v.graph.studyPath?.[0]?.topics[0], started=['current','visited'].includes(network.points[first]?.pathState)
 const purpose=next?.kind==='learn'?v.topics.get(next.id)?.goal:''
 return `<div class="routeHead"><div><b>${next?esc(({review:'到期复测',verify:'独立检验',transfer:'变式练习',step:'接着学',learn:started?'下一点':'建议先学'})[next.kind])+' · '+esc(next.label):c.quiz?'先完成当前练习':'概念掌握进度'}</b>
 ${next?`<small>${esc(purpose||next.reason)}</small>`:a.verified?`<small>已独立验证 ${a.verified} / ${a.topics}</small>`:''}</div>
 <div class="mapButtons">${next?btn(next.kind==='review'?'开始复测':next.canReview?'去验证':next.kind==='step'?'继续这个点':started?'学下一点':'从这里学','learnNext()','Play','p'):''}</div></div>`
}
function learnNext(n=syllabusView.network.next){
 const v=syllabusView
 if(k!==v.owner||!n||busy||pending)return
 if(n.canReview)return run('reviewPoint',{concept:n.concept})
 if(v.graph.mode==='wiki'){
  $('modal').close()
  return tutorLesson('lesson',{text:'继续',nextPoint:{topic:n.id,ref:n.ref,revision:v.revision}})
 }
 return teachPoint(n.ref.doc,n.ref.page,n.ref.line,n.id)
}
function topicNetwork(v,n,edges){
 const point=v.network?.points[n.id]
 if(!point)return ''
 const group=before=>edges.filter(e=>(e.after===n.id)===before).map(e=>{
  const t=v.topics.get(before?e.before:e.after)
  return btn(t.label,'jumpTopic('+t.i+')','','pill')
 }).join('')
 const left=group(true),right=group(false)
 if(!point.attempts&&!point.level&&!left&&!right)return ''
 return `<div class="pathState"><small>掌握状态 · ${esc(point.label)}　·　作答 ${point.attempts} 次　·　独立答对 ${point.independent} 次</small><small>${esc(point.reason)}</small>
 ${v.archive?'':btn('查看作答证据','viewConceptEvidence('+n.i+')','NotebookPen','pill')}
 ${left||right?`<div class="pathNodes">${left?`<div>${left}</div><span>→</span>`:''}<b>${esc(n.label)}</b>${right?`<span>→</span><div>${right}</div>`:''}</div>`:''}</div>`
}


function viewConceptEvidence(i){
 const v=syllabusView
 if(k===v.owner&&v.nodes[i])return openPortrait(v.owner,v.nodes[i].id)
}

// Focus on one connected part at a time. Independent chapters are groups, not made-up edges.
function showNetwork(focus=null){
 const v=syllabusView
 if(k!==v.owner)return
 v.neighbors=new Map(v.nodes.map(n=>[n.id,{before:[],after:[]}]))
 for(const e of v.graph.edges){
  v.neighbors.get(e.before)?.after.push(e)
  v.neighbors.get(e.after)?.before.push(e)
 }
 dialog('概念关系图',`<div class="syllabus">
 <div class="prepHead"><div><b>${esc(c.name)}</b><small>${v.nodes.length} 个概念 · ${v.graph.edges.length} 条先修关系 · ${v.nodes.filter(n=>n.shared>1).length} 个跨讲概念</small></div>
 <div class="mapButtons">${btn('查看原页与解释','showWikiPoint()','','pill')}${v.archive?'':btn('安排学习时间','planWiki()','','p')}</div></div>
 <div class="networkCanvas"><div class="nodeBrowser"><input id="findNode" type="search" placeholder="定位知识点" oninput="networkList()" aria-label="定位知识点"><div id="nodeTree"></div></div>
 <div class="netCenter"><div id="nodePath"></div><div id="nodeProof"></div></div></div>
 <small>实线为有原文依据的先修，虚线为已采纳的建议或手动顺序。同章和同页只表明出处，不代表先修。</small></div>`)
 const linked=v.graph.edges[0]
 const first=focus??v.topics.get(v.network.next?.id)?.i??v.topics.get(linked?.after)?.i??0
 networkPoint(first)
}
function networkList(){
 const v=syllabusView,q=$('findNode').value.trim().normalize('NFKC').toLowerCase()
 const groups=new Map()
 for(const n of v.nodes){
  if(!n.terms.includes(q))continue
  const title=n.chapter||v.byId.get(n.refs[0].doc).name
  if(!groups.has(title))groups.set(title,[])
  groups.get(title).push(n)
 }
 $('nodeTree').innerHTML=[...groups].map(([title,ns])=>`<section><small>${esc(title)}</small>${ns.map(n=>{
  const r=v.network.points[n.id]
  return `<button class="topicRow" aria-pressed="${n===v.netNode}" onclick="networkPoint(${n.i})"><span><i data-status="${r.mastered?'done':r.reviewDue?'due':r.verified?'pass':'new'}"></i>${esc(n.label)}</span>${n.shared>1?`<em>${n.shared} 讲</em>`:''}</button>`
 }).join('')}</section>`).join('')||'<small>没有匹配的概念。</small>'
}
function networkPoint(i){
 const v=syllabusView,n=v.netNode=v.nodes[i],r=v.network.points[n.id]
 networkList()
 $('nodeTree').querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest'})
 const related=v.neighbors.get(n.id)
 const branch=before=>{
  const edges=before?related.before:related.after
  return `<div class="netColumn"><small>${before?'先修概念':'后续概念'}　${edges.length}</small>${edges.map(e=>{
   const t=v.topics.get(before?e.before:e.after)
   return `<button class="netLink ${before?'up':'down'} ${e.suggested?'advised':''}" title="${esc(e.reason)}" onclick="networkPoint(${t.i})">${esc(t.label)}<small>${esc(v.network.points[t.id].label)}</small></button>`
  }).join('')||'<small>暂无已确认关系</small>'}</div>`
 }
 $('nodePath').innerHTML=branch(true)+`<div class="netColumn selected"><small>当前概念</small><b>${esc(n.label)}<small>${esc(r.label)}</small></b></div>`+branch(false)
 const chapter=n.chapter||v.byId.get(n.refs[0].doc).name
 const others=v.nodes.filter(t=>t!==n&&(t.chapter||v.byId.get(t.refs[0].doc).name)===chapter)
 $('nodeProof').innerHTML=`<b>${esc(n.goal||n.label)}</b>
 <p>${esc(r.reason)}</p><small>独立答对 ${r.independent} 次　·　使用提示 ${r.helped} 次　·　涉及 ${n.shared} 份材料 · ${n.refs.length} 处原文</small>
 <div class="netSources">${[...new Set(n.refs.map(ref=>`<small>${esc(v.byId.get(ref.doc).name)} · 第 ${ref.page} 页</small>`))].join('')}</div>
 <div class="mapButtons">${btn('查看课件出处','showWikiPoint()','BookOpen','pill')}${v.archive?'':btn('查看作答证据','viewConceptEvidence('+n.i+')','NotebookPen','pill')}${r.eligible&&!c.quiz&&!v.archive?btn(r.canReview?'去复测':'讲这一点','learnNetworkPoint()','Play','p'):''}</div>
 ${others.length?`<div class="netPeers"><small>${esc(chapter)}　·　同组概念</small>${others.map(t=>btn(t.label,'networkPoint('+t.i+')','','pill')).join('')}</div>`:''}`
}
async function showWikiPoint(){
 const v=syllabusView,node=v.netNode
 await courseMap()
 if(syllabusView.owner===k&&syllabusView.topics.has(node.id))jumpTopic(syllabusView.topics.get(node.id).i)
}
function learnNetworkPoint(){
 const v=syllabusView,n=v.netNode,r=v.network.points[n.id]
 if(r.canReview)return run('reviewPoint',{concept:r.concept})
 return teachPoint(r.ref.doc,r.ref.page,r.ref.line,n.id)
}
