// Format only the small subset used by teachers. Model HTML is always plain text.
const lessonCache=new Map()
function lessonMarkup(text,sources){
 if(!sources&&lessonCache.has(text))return lessonCache.get(text)
 const parts=text.split(/(\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$\$[\s\S]*?\$\$|\$[^\n$]{1,380}\$|\x60[^\x60\n]+\x60)/g)
 const html=parts.map((chunk,i)=>{
  if(!(i%2)){
   const plain=esc(chunk).replace(/\*\*([^\n*]+)\*\*/g,'<strong>$1</strong>')
   if(!sources)return plain
   return plain.replace(/\[(\d{1,2})\]/g,(tag,n)=>{
    const row=sources.find(r=>r.n===Number(n))
    return row?webLink(row,tag,'webCite'):tag
   })
  }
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
 if(sources)return html
 if(lessonCache.size>=100)lessonCache.delete(lessonCache.keys().next().value)
 lessonCache.set(text,html)
 return html
}
// Only commit complete table rows. A streaming tail remains visible as text.
function lessonBody(text,sources){
 const format=value=>lessonMarkup(value,sources)
 if(!text.includes('|'))return format(text)
 const lines=text.split(/\r?\n/), blocks=[]
 const cells=line=>{
  const raw=line?.trim()
  return raw?.startsWith('|')&&raw.endsWith('|')&&!raw.includes('\\|')
   ?raw.slice(1,-1).split('|').map(s=>s.trim()):[]
 }
 let start=0
 for(let i=0;i+2<lines.length;i++){
  const headings=cells(lines[i]),rules=cells(lines[i+1])
  if(headings.length<2||headings.length!==rules.length||!rules.every(s=>/^:?-{3,}:?$/.test(s)))continue
  const rows=[]
  let end=i+2
  for(;end<lines.length;end++){
   const row=cells(lines[end])
   if(row.length!==headings.length)break
   rows.push('<tr>'+row.map(s=>'<td>'+format(s)+'</td>').join('')+'</tr>')
  }
  if(!rows.length)continue
  if(start<i)blocks.push(format(lines.slice(start,i).join('\n')))
  const header=headings.map(s=>'<th scope="col">'+format(s)+'</th>').join('')
  blocks.push('<div class="lessonTable" tabindex="0" role="region" aria-label="讲解表格"><table><thead><tr>'+
   header+'</tr></thead><tbody>'+rows.join('')+'</tbody></table></div>')
  start=end
  i=end-1
 }
 if(!blocks.length)return format(text)
 if(start<lines.length)blocks.push(format(lines.slice(start).join('\n')))
 return blocks.join('')
}
// The model supplies a number only. No model-generated HTML or URL becomes a link.
function webLink(row,body,style){
 return '<a class="'+style+'" href="'+esc(row.url)+'" target="_blank" rel="noopener noreferrer" title="'+
  esc(row.title+' · '+row.domain)+'">'+body+'</a>'
}
function webResults(message){
 if(!Array.isArray(message.webSources)||!message.webSources.length)return {}
 const sources=[]
 for(const row of message.webSources){
  try{
   const url=new URL(row.url)
   if(!/^https?:$/.test(url.protocol)||url.username||url.password||!Number.isInteger(row.n))continue
   sources.push({...row,url:url.href,domain:url.hostname.replace(/^www\./,'')})
  }catch{}
 }
 const cited=sources.filter(row=>message.text.includes('['+row.n+']'))
 const visible=cited.length?cited:sources.slice(0,3)
 const links=visible.map(row=>webLink(row,
  '<span>['+row.n+']</span><b>'+esc(row.title)+'</b><small>'+esc(row.domain)+(row.date?' · '+esc(row.date):'')+
  '</small>'+ico('ExternalLink',14),'webSource')).join('')
 const label=cited.length?'引用来源':'搜索结果'
 return {sources,html:links?'<div class="webSources" aria-label="'+label+'"><small>'+label+'</small>'+links+'</div>':''}
}
function lessonFocus(topic,source){
 if(!topic&&!source)return ''
 const label=source?`${source.citation?'你引用的课件':'讲解依据'} · ${S.docs[source.doc]?.name||source.name} · 第 ${source.page} 页`:''
 const place=source&&(c.ids.includes(source.doc)&&S.docs[source.doc]
  ?btn(label,'readSource('+JSON.stringify({doc:source.doc,page:source.page})+')','BookOpen','lessonSourceLink')
  :`<small>${esc(label)}</small>`)
 return `<header class="lessonFocus">${topic?`<strong>${esc(topic)}</strong>`:''}${place||''}</header>`
}
function lessonDetails(m){
 const refs=(m.references||[]).filter(r=>c.ids.includes(r.doc)&&S.docs[r.doc])
 const usage=m.usage||{}
 const labels={show_steps:'分步演示',read_study_context:'查阅学习资料',load_skill:'查阅教学方法',remember_focus:'记录学习难点',
  start_practice:'安排练习',schedule_followup:'预约跟进',contact_homeroom:'请 Mentor 协调',ask_subject:'请课程 Dot 跟进',propose_plan:'提议调课'}
 const actions=[...new Set((m.tools||[]).map(name=>name==='load_skill:search'?'加载检索 Skill':labels[name.split(':')[0]]).filter(Boolean))]
 if(!refs.length&&!actions.length&&!usage.calls)return ''
 const cost=usage.calls?usage.calls+' 次请求'+(usage.input||usage.output?' · 输入 '+usage.input+' / 输出 '+usage.output+' tokens':''):''
 let more=actions.length?'<div>'+esc(actions.join(' · '))+'</div>':''
 if(cost)more+='<div>'+esc(cost)+'</div>'
 const jump=(label,r)=>btn(label,'readSource('+JSON.stringify({doc:r.doc,page:r.page})+')','BookOpen','pill')
 if(refs.length){
  more+='<div class="quick">'+refs.map(r=>jump(r.kind+' · '+S.docs[r.doc].name+' · 第 '+r.page+' 页',r)).join('')+
   (m.resumePage&&S.docs[m.resumePage.doc]?jump('回到本课第 '+m.resumePage.page+' 页',m.resumePage):'')+'</div>'
 }
 return '<details class="lessonDetails"><summary>'+(m.research?'检索记录':refs.length?'关联课件与讲解记录':'讲解记录')+'</summary>'+more+'</details>'
}

function teachingVisual(figure){
 if(!figure?.nodes?.length)return ''
 const flow=figure.layout==='flow'
 return `<figure class="teachingVisual ${flow?'teachingFlow':'teachingCompare'}">
  <figcaption>${esc(figure.title)}</figcaption>
  <ol>${figure.nodes.map((node,i)=>`<li><div><b>${esc(node.label)}</b>
    ${node.note?`<p>${lessonMarkup(node.note)}</p>`:''}</div>
    ${flow&&i<figure.nodes.length-1?'<span class="teachingArrow" aria-hidden="true"></span>':''}</li>`).join('')}</ol>
 </figure>`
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
