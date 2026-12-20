// Format only the small subset used by teachers. Model HTML is always plain text.
const lessonCache=new Map()
function lessonMarkup(text){
 if(lessonCache.has(text))return lessonCache.get(text)
 const parts=text.split(/(\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$\$[\s\S]*?\$\$|\$[^\n$]{1,380}\$|\x60[^\x60\n]+\x60)/g)
 const html=parts.map((chunk,i)=>{
  if(!(i%2))return esc(chunk).replace(/\*\*([^\n*]+)\*\*/g,'<strong>$1</strong>')
  if(chunk.startsWith('\x60'))return '<code>'+esc(chunk.slice(1,-1))+'</code>'
  const display=chunk.startsWith('\\[')||chunk.startsWith('$$')
  const width=chunk.startsWith('$')&&!display?1:2
  const expr=chunk.slice(width,-width).trim()
  if(expr.length>850||!window.katex)return esc(chunk)
  try{
   return window.katex.renderToString(expr,{displayMode:display,output:'mathml',trust:false,
    throwOnError:true,maxSize:12,maxExpand:160,strict:'error'})
  }catch{return esc(chunk)}
 }).join('')
 if(lessonCache.size>=100)lessonCache.delete(lessonCache.keys().next().value)
 lessonCache.set(text,html)
 return html
}
function lessonDetails(m){
 const refs=(m.references||[]).filter(r=>c.ids.includes(r.doc)&&S.docs[r.doc])
 const usage=m.usage||{}
 const labels={show_steps:'分步演示',read_study_context:'查阅学习资料',load_skill:'查阅教学方法',remember_focus:'记录学习难点',
  start_practice:'安排练习',schedule_followup:'预约跟进',contact_homeroom:'联系班主任',ask_subject:'委托学科老师',propose_plan:'提议调课'}
 const actions=[...new Set((m.tools||[]).map(name=>labels[name.split(':')[0]]).filter(Boolean))]
 if(!refs.length&&!actions.length&&!usage.calls)return ''
 const cost=usage.calls?usage.calls+' 次请求'+(usage.input||usage.output?' · 输入 '+usage.input+' / 输出 '+usage.output+' tokens':''):''
 let more=actions.length?'<div>'+esc(actions.join(' · '))+'</div>':''
 if(cost)more+='<div>'+esc(cost)+'</div>'
 const jump=(label,r)=>btn(label,'readSource('+JSON.stringify({doc:r.doc,page:r.page})+')','BookOpen','pill')
 if(refs.length){
  more+='<div class="quick">'+refs.map(r=>jump(r.kind+' · '+S.docs[r.doc].name+' · 第 '+r.page+' 页',r)).join('')+
   (m.resumePage&&S.docs[m.resumePage.doc]?jump('回到本课第 '+m.resumePage.page+' 页',m.resumePage):'')+'</div>'
 }
 return '<details class="lessonDetails"><summary>'+(refs.length?'关联课件与讲解记录':'讲解记录')+'</summary>'+more+'</details>'
}

function stepDemo(demo){
 if(!demo)return ''
 const count=demo.steps.length
 return '<section class="stepDemo"><small>自编演示 · '+esc(demo.title)+'</small>'+
   '<div aria-live="polite">'+demo.steps.map((step,i)=>'<div class="stepFrame" '+(i?'hidden':'')+'>'+lessonMarkup(step)+'</div>').join('')+'</div>'+
   '<div class="spread"><button class="pill" onclick="demoStep(this,-1)" disabled>上一步</button><small>1 / '+count+'</small>'+
   '<button class="pill" onclick="demoStep(this,1)">下一步</button></div></section>'
}
function demoStep(button,delta){
 const box=button.closest('.stepDemo')
 const frames=[...box.querySelectorAll('.stepFrame')]
 const n=frames.findIndex(el=>!el.hidden)+delta
 if(n<0||n>=frames.length)return
 frames.forEach((el,i)=>el.hidden=i!==n)
 box.querySelector('.spread small').textContent=(n+1)+' / '+frames.length
 const [prev,next]=box.querySelectorAll('button')
 prev.disabled=n===0;next.disabled=n===frames.length-1
}
