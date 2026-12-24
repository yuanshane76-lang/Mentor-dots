let paneView='', paneExpanded=false, paneRevision=0, sourceRevision=0
let libraryReady=null, focusedBeforePane=null, attachedPage=null
const coursePages=new Map()

function showLearningPane(view,title){
 if(!paneView)focusedBeforePane=document.activeElement
 if(view!==paneView)paneExpanded=false
 paneView=view
 dismiss()
 $('app').classList.toggle('reading',view==='reader')
 $('app').classList.toggle('workspace',view!=='reader')
 $('learningPane').hidden=false
 $('reader').hidden=view!=='reader'
 $('libraryFrame').hidden=view==='reader'
 $('learningTitle').textContent=title
 learningActions()
}

function learningActions(){
 $('app').classList.toggle('readerExpanded',paneView==='reader'&&paneExpanded)
 layoutReadingPanes()
 $('learningActions').innerHTML=(paneView==='reader'?
  btn(paneExpanded?'并排阅读':'展开阅读','toggleReaderSize()',paneExpanded?'PanelRight':'Expand','readerSize'):'')+
  btn('回到对话','closeLearningPane()','ChevronLeft','paneBack')+
  iconBtn('收起学习空间','closeLearningPane()','X','paneClose')
}

function toggleReaderSize(){
 paneExpanded=!paneExpanded
 learningActions()
 $('learningActions').querySelector('.readerSize')?.focus()
}

function closeLearningPane(restore=true){
 if(!paneView)return
 ++paneRevision
 ++sourceRevision
 paneView=''
 paneExpanded=false
 $('learningPane').hidden=true
 $('app').classList.remove('reading','workspace','readerExpanded')
 if(restore)(focusedBeforePane?.isConnected?focusedBeforePane:$('msg')).focus({preventScroll:true})
 resizeInput()
}

function readerFile(){
 const ids=c.ids.filter(id=>S.docs[id])
 if(!ids.length)return togglePanel('docs')
 if(paneView==='reader'){closeLearningPane();return}
 const saved=coursePages.get(k)
 return readSource(saved?.room===k&&ids.includes(saved.doc)?saved:
  {doc:ids.includes(c.next?.doc)?c.next.doc:ids[0],page:c.next?.page||1})
}

async function readSource(target, focus='readerFile'){
 const room=k, {doc,page,task}=target, d=S.docs[doc]
 if(!c.ids.includes(doc)||!d||!Number.isInteger(page)||page<1||page>d.count){
  info('找不到这个课件页。请从本课程的课件列表选择。');return
 }
 const request=++sourceRevision
 coursePages.set(room,{room,doc,page,task})
 $('modal').close()
 showLearningPane('reader',c.name+' · 课件')
 const fileOptions=c.ids.filter(id=>S.docs[id]).map(id=>
  '<option value="'+esc(id)+'" '+(doc===id?'selected':'')+'>'+esc(S.docs[id].name)+'</option>').join('')
 $('readerTools').innerHTML=
  '<select id="readerFile" aria-label="选择课件" title="'+esc(d.name)+'">'+fileOptions+'</select>'+
  '<div class="readerNavigation">'+iconBtn('上一页','turnReader(-1)','ChevronLeft','readerPrev',17)+
   '<label class="readerNumber"><input id="readerNumber" type="number" min="1" max="'+d.count+'" value="'+page+'" aria-label="页码"><span>/ '+d.count+'</span></label>'+
   iconBtn('下一页','turnReader(1)','ChevronRight','readerNext',17)+
   '<span class="spacer"></span>'+iconBtn('放大原页','zoomReader()','Maximize2','readerZoom',17)+
   btn('问这页','attachReaderPage()','MessageCircle','plain')+
   (task&&task.page===page?btn('完成本项','finishReadingTask(this)','','pill'):'')+'</div>'
 $('readerPrev').disabled=page===1
 $('readerNext').disabled=page===d.count
 $('readerZoom').disabled=true
 $('readerFile').onchange=e=>void readSource({doc:e.target.value,page:1},'readerFile')
 const number=$('readerNumber')
 number.onchange=()=>{
  const n=number.valueAsNumber
  if(Number.isInteger(n)&&n>0&&n<=d.count)void readSource({doc,page:n},'readerNumber')
  else{number.value=page;info('请输入 1 到 '+d.count+' 之间的页码。')}
 }
 number.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();number.blur()}}
 const view=$('readerPage')
 view.innerHTML='<p class="readerStatus" role="status">正在加载第 '+page+' 页…</p>'
 view.scrollTop=0
 view.scrollLeft=0
 if(focus)($(focus)?.disabled?$('readerNumber'):$(focus))?.focus({preventScroll:true})
 try{
  const result=await pywebview.api.library('source',{id:doc,page})
  if(request!==sourceRevision||paneView!=='reader'||room!==k)return
  if(result.error)throw Error(result.error)
  const src=result.value
  const note=src.ocr?'本页文字来自 OCR。请对照原件核对公式和数字。':src.unreadable?'本页缺少可靠的文本。':''
  const text=src.lines.map(line=>'<p>'+esc(line)+'</p>').join('')
  view.innerHTML=(note?'<p class="readerNotice">'+esc(note)+'</p>':'')+
   (src.image?'<img class="sourceImage" alt="'+esc(d.name)+' 第 '+page+' 页" src="data:image/jpeg;base64,'+esc(src.image)+'">':
    '<div class="sourceText"><small>第 '+page+' 页 · 文字视图</small>'+(text||'<p>未提取到文字。</p>')+'</div>')
  $('readerZoom').disabled=!src.image
 }catch(e){
  if(request===sourceRevision&&paneView==='reader')view.innerHTML=
   '<p class="readerStatus" role="alert">'+esc(e.message)+'</p>'+btn('重新加载','reloadReader()','','outline')
 }
}

function reloadReader(){
 const target=coursePages.get(k)
 if(target)void readSource(target)
}

function turnReader(delta){
 const target=coursePages.get(k)
 if(!target)return
 const page=target.page+delta
 if(page>=1&&page<=S.docs[target.doc]?.count)void readSource({...target,page},delta<0?'readerPrev':'readerNext')
}

async function finishReadingTask(button){
 const {doc,task}=coursePages.get(k)||{}
 const version=S.docs[doc]?.version
 if(!task||!version)return
 button.disabled=true
 try{
  const result=await pywebview.api.library('finishReading',{id:doc,version,uid:task.uid})
  if(result.error)throw Error(result.error)
  button.textContent='已完成'
  await refresh()
 }catch(e){
  info(e.message)
  button.disabled=false
 }
}

function zoomReader(){
 const image=$('readerPage').querySelector('.sourceImage')
 if(!image)return
 const enabled=image.classList.toggle('enlarged')
 $('readerZoom').setAttribute('aria-label',enabled?'适合窗口':'放大原页')
 $('readerZoom').setAttribute('aria-pressed',String(enabled))
 $('readerZoom').title=enabled?'适合窗口':'放大原页'
}

function paintAttachedPage(){
 const chip=$('sourceContext')
 const d=attachedPage?.room===k&&S.docs[attachedPage.doc]
 chip.hidden=!d
 chip.innerHTML=d?'<span title="'+esc(d.name)+'">'+ico('BookOpen',15)+esc(d.name)+' · 第 '+attachedPage.page+' 页</span>'+
   iconBtn('移除课件引用','clearAttachedPage()','X','',14):''
}

function clearAttachedPage(){
 attachedPage=null
 paintAttachedPage()
}

function attachReaderPage(){
 const source=coursePages.get(k)
 if(!source)return
 if(c.quiz){closeLearningPane();info('请先答完或暂放手上的题，再问这页。');return}
 attachedPage=source
 paintAttachedPage()
 if(paneExpanded||matchMedia('(max-width: 1039px)').matches)closeLearningPane(false)
 $('msg').focus({preventScroll:true})
}

async function workspaceFrame(){
 if(!libraryReady){
  libraryReady=(async()=>{
   const markup=await pywebview.api.workspace_page()
   const frame=$('libraryFrame')
   await new Promise((resolve,reject)=>{
    frame.onload=()=>typeof frame.contentWindow?.openLibrary==='function'?resolve():reject(Error('学习空间加载失败。'))
    frame.srcdoc=markup
   })
   return frame.contentWindow
  })().catch(e=>{libraryReady=null;throw e})
 }
 return libraryReady
}

function studyMaterial(doc){
 const owner=materialOwner(doc)
 if(owner)return selectRoom(owner).then(()=>readSource({doc,page:1}))
 return enroll(false,[],doc)
}

async function showWorkspace(view){
 const ticket=++paneRevision
 $('modal').close()
 showLearningPane(view,view==='lab'?'黄金分割交互实验':'材料与学习规划')
 $('learningActions').querySelector('.paneBack').focus()
 try{
  const frame=await workspaceFrame()
  if(ticket!==paneRevision)return
  if(view==='lab'){frame.closeLibrary();await frame.act('load')}
  else await frame.openLibrary(coursePages.get(k)?.doc||c.next?.doc||undefined)
 }catch(e){
  if(ticket===paneRevision){closeLearningPane();info(e.message)}
 }
}

function materialOwner(doc){
 return Object.keys(S.rooms).find(key=>S.rooms[key].ids.includes(doc)&&!S.rooms[key].archive)
}

async function openMaterialPage(doc,page,task){
 const owner=materialOwner(doc)
 if(!owner)return false
 if(k!==owner)await selectRoom(owner)
 if(k!==owner)return false
 await readSource({doc,page,task})
 return true
}

async function askFromWorkspace(doc,page,question){
 const owner=materialOwner(doc)
 if(!owner)return false
 if(S.rooms[owner].quiz)throw Error('请先答完或暂放这门课的练习。')
 if(k!==owner)await selectRoom(owner)
 if(k!==owner||$('msg').value.trim())throw Error('当前会话里还有一条未发送的消息，请先处理那条草稿。')
 await readSource({doc,page})
 attachReaderPage()
 $('msg').value=question
 markDraft()
 return true
}


let splitWidths={}
let layoutWrites=Promise.resolve()
let splitDrag=null
const splitView=matchMedia('(min-width:1040px)')
const paneLimits={teachers:224,reader:350,chat:320}
const paneDividers={teachers:$('teacherDivider'),reader:$('readerDivider')}
const limitWidth=(value,min,max)=>Math.min(max,Math.max(min,value))

function layoutReadingPanes(){
 if(paneView!=='reader'||paneExpanded||!splitView.matches)return
 const app=$('app'),width=app.clientWidth
 const folded=app.classList.contains('fold')
 const total=width-(folded?7:14)
 const {teachers:minTeachers,reader:minReader,chat}=paneLimits
 const teachers=folded?0:limitWidth(splitWidths.teachers||Math.round(Math.min(336,Math.max(285,width*.236))),
  minTeachers,total-chat-minReader)
 const reader=limitWidth(splitWidths.reader||Math.round(Math.min(840,width*.44)),minReader,total-chat-teachers)
 app.style.setProperty('--teacher-pane-width',teachers+'px')
 app.style.setProperty('--reader-pane-width',reader+'px')

 const bounds={
  teachers:{value:teachers,min:minTeachers,max:total-chat-reader},
  reader:{value:reader,min:minReader,max:total-chat-teachers}
 }
 for(const [name,{value,min,max}] of Object.entries(bounds)){
  if(name==='teachers'&&folded)continue
  const divider=paneDividers[name]
  for(const [key,n] of Object.entries({now:value,min,max}))divider.setAttribute('aria-value'+key,String(n))
 }
 resizeInput()
 return bounds
}

function saveReadingWidths(){
 const widths={...splitWidths}
 layoutWrites=layoutWrites.then(()=>rpc('saveSplitWidths',{widths})).catch(e=>info(e.message))
}

function changeReadingWidth(name,next,bounds){
 const {min,max}=bounds[name]
 const other=name==='teachers'?'reader':'teachers'
 if(bounds[other].value)splitWidths[other]=bounds[other].value
 splitWidths[name]=limitWidth(Math.round(next),min,max)
 layoutReadingPanes()
}

for(const [name,divider] of Object.entries(paneDividers)){
 const direction=name==='teachers'?1:-1
 divider.addEventListener('pointerdown',e=>{
  if(e.button!==0||splitDrag)return
  const bounds=layoutReadingPanes()
  if(!bounds)return
  e.preventDefault()
  divider.focus({preventScroll:true})
  divider.setPointerCapture(e.pointerId)
  splitDrag={id:e.pointerId,x:e.clientX,bounds,original:{...splitWidths}}
  divider.classList.add('dragging')
  document.body.classList.add('resizingPanes')
 })
 divider.addEventListener('pointermove',e=>{
  if(splitDrag?.id!==e.pointerId||!divider.classList.contains('dragging'))return
  changeReadingWidth(name,splitDrag.bounds[name].value+direction*(e.clientX-splitDrag.x),splitDrag.bounds)
 })
 function endDrag(e){
  if(splitDrag?.id!==e.pointerId||!divider.classList.contains('dragging'))return
  if(e.type==='pointerup'&&e.clientX!==splitDrag.x){
   changeReadingWidth(name,splitDrag.bounds[name].value+direction*(e.clientX-splitDrag.x),splitDrag.bounds)
   saveReadingWidths()
  }else{
   splitWidths=splitDrag.original
   layoutReadingPanes()
  }
  splitDrag=null
  divider.classList.remove('dragging')
  document.body.classList.remove('resizingPanes')
 }
 for(const event of ['pointerup','pointercancel','lostpointercapture'])divider.addEventListener(event,endDrag)
 divider.addEventListener('dblclick',()=>{
  delete splitWidths[name]
  layoutReadingPanes()
  saveReadingWidths()
 })
 divider.addEventListener('keydown',e=>{
  const bounds=layoutReadingPanes()
  if(!bounds)return
  const {value,min,max}=bounds[name],step=e.shiftKey?48:16
  const keyboard={ArrowLeft:value-direction*step,ArrowRight:value+direction*step,Home:min,End:max}
  if(!Object.hasOwn(keyboard,e.key))return
  e.preventDefault()
  changeReadingWidth(name,keyboard[e.key],bounds)
  saveReadingWidths()
 })
}
