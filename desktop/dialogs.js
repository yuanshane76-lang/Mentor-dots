function list(rows){
 return rows.map(t=>`<div class="task"><small>${t.start.slice(5).replace('T',' ')} – ${t.end.slice(-5)} · ${esc(S.rooms[t.k].name)}</small><b>${esc(t.title)}</b></div>`).join('')||'<span class="sub">暂无任务</span>'
}
function dashboard(ids){
 let today=S.plan.filter(t=>t.start.startsWith(S.today))
 return `<div class="spread"><h2>学习日程</h2><span class="tag">${S.today.slice(5)}</span></div><div class="card tone"><small>今日待学</small><h2>${today.reduce((m,t)=>m+t.minutes,0)} 分钟　·　${today.length} 项</h2>${btn('安排全科时间','draft()','Plus','p')}</div><div class="card"><div class="spread"><b>今天</b>${btn('全部','agenda()','ChevronRight','pill')}</div>${list(today.slice(0,4))}</div>${reviewSummary(ids)}<div class="card"><b>考试与节点</b>${ids.filter(i=>!S.rooms[i].archive).map(i=>{let r=S.rooms[i];return `<button onclick="selectRoom('${i}').then(course)">${esc(r.name)} · ${r.exam?r.exam.replace('T',' '):'设置考试'}</button>`}).join('')||'<small>添加课程后，在这里查看第一轮复习节点与考试日期。</small>'}</div>${S.history.length?btn('调整记录','historyView()','History'):''}`
}
function gap(p){return Object.entries(p.gaps).map(([i,m])=>`<div class="note">${esc(S.rooms[i].name)} · ${m} 分钟无法在节点或 90 天内排入</div>`).join('')}
function review(){
 let p=S.proposal;if(!p)return info('没有待确认的提案')
 dialog('调整前后对比',`<div>每日 ${p.opts.start} 起 ${p.opts.minutes} 分钟 · 未来 90 天${p.today!=null?' · 今天 '+p.today+' 分钟':''}</div><small>${esc(p.opts.exceptions)}</small>${gap(p)}<div class="grid"><div><b>原安排</b>${list(S.plan)}</div><div><b>新安排</b>${list(p.plan)}</div></div><div class="row" style="position:sticky;bottom:0;background:white;padding:8px">${[['确认调整','approve'],['换个方案','other'],['保留原计划','reject']].map(([l,o])=>btn(l,"run('"+o+"',{id:'"+p.id+"'})",'',o=='approve'?'p':'')).join('')}</div>`)
}
function draft(){
 if(Object.keys(S.rooms).length==1)return enroll()
 let x=S.settings
 dialog('安排全科时间',`<p>只填写可用的时间段，所有学科共用。已过去的时段不再使用。临时指定今天的分钟数可从当前空闲时刻重新计算。</p><div class="grid">${field('每天从','start',x.start,'time')}${field('可用分钟','minutes',x.minutes,'number')}</div>${field('仅今天可用分钟（可留空）','today','','number')}<label>指定日期替换每日空档，每行一条<textarea id="exceptions" placeholder="2027-01-02 20:00 30">${esc(x.exceptions)}</textarea></label><small>日期、开始时间、分钟数用空格分开。0 分钟代表休息日。确认前原课表保持不变。</small>${btn('生成待确认方案',"run('draft',{start:$('start').value,minutes:+$('minutes').value,today:$('today').value===''?null:+$('today').value,exceptions:$('exceptions').value}).then(review)",'ListChecks','p')}`)
}
function course(){if(k=='home')return;dialog(c.name+' · 学习节点',field('考试时间（可留空）','exam',c.exam,'datetime-local')+field('首轮完成日期','due',c.due,'date')+field('考试范围与学习目标（供老师讲解参考）','scope',c.scope)+'<b>纳入排课的材料</b>'+c.ids.filter(i=>S.docs[i]).map(i=>'<label><input type="checkbox" name="scopeDoc" value="'+i+'" '+((c.excluded||[]).includes(i)?'':'checked')+'>'+esc(S.docs[i].name)+'</label>').join('')+'<small>保存会使待确认的旧方案失效，已确认安排保持不变。</small>'+btn('确认保存',"run('course',{exam:$('exam').value,due:$('due').value,scope:$('scope').value,excluded:Array.from(document.querySelectorAll('[name=scopeDoc]:not(:checked)'),x=>x.value)})",'Check','p'))}
function pick(id){dialog('定位到课件页',field(esc(S.docs[id].name)+' · 共 '+S.docs[id].count+' 页','pn',c.next?.doc==id?c.next.page:1,'number')+btn('切换到这一页',"run('select',{doc:'"+id+"',page:+$('pn').value})",'Check','p')+btn('打开阅读',"run('visit',{doc:'"+id+"',page:+$('pn').value})",'BookOpen'))}
function read(){if(c.next)return run('visit',c.next);if(c.ids.find(i=>S.docs[i]))pick(c.ids.find(i=>S.docs[i]));else enroll(true)}
function more(){dialog('会话管理',btn('修改称呼和头像','editTeacher()','Pencil')+btn('材料与学习空间',"run('open',{mode:'study'})",'FolderOpen')+(k=='home'?'':btn('学习档案','profile()')+btn('考试节点','course()')+btn('跟我看窗口','follow()')+btn('知识点与复习','mastery()'))+btn(c.mute?'恢复老师消息':'静音这位老师',"run('mute')")+btn(S.silent==S.today?'恢复今日通知':'今天别催',"run('quiet')")+(k!='home'?btn('20 分钟后再提醒我',"run('later')")+btn('作答记录','evidence()')+btn(c.archive?'恢复课程':'归档课程',"run('archive')"):'')+btn('桌面与提醒','prefs()')+btn('清除本会话和作答记录',"if(confirm('清除消息、浏览和作答证据？'))run('clear')"))}

function prefs(){
 let x=S.settings;dialog('桌面与提醒',`<small>${S.background?'托盘已就绪':'托盘准备中'} · ${esc(S.shortcut)} · ${esc(S.model||'离线学习')}</small><p>关闭窗口后 Mentor-dots 留在系统托盘。完全退出或关机期间不会发送消息。</p>${S.startup===undefined?'':btn(S.startup?'关闭开机启动':'开机启动并最小化到托盘',"run('startup',{value:!S.startup})",'House')}<div class="grid">${field('静默开始','quiet',x.quiet,'time')}${field('静默结束','wake',x.wake,'time')}${field('每日通知上限','limit',x.limit,'number')}${field('小窗快捷键 Ctrl + Alt +','key',x.hotkey)}</div><label><input type="checkbox" id="enabled" ${x.enabled?'checked':''}> 老师主动检查</label><label><input type="checkbox" id="alerts" ${x.alerts?'checked':''}> 桌面通知（需系统允许，间隔至少 60 分钟）</label>${btn('保存设置',"run('settings',{enabled:$('enabled').checked,alerts:$('alerts').checked,quiet:$('quiet').value,wake:$('wake').value,limit:+$('limit').value,hotkey:$('key').value.toUpperCase()})",'Check','p')}${btn('完全退出 Mentor-dots',"rpc('quit')")}`)
}
function enroll(append=false,files=[]){
 batch=Array.from(files)
 const used=Object.values(S.rooms).flatMap(r=>r.ids),available=Object.keys(S.docs).filter(id=>!used.includes(id))
 dialog(append?'追加到 '+c.name:'创建学科老师',`${append?'':field('课程名称','subject')+field('老师称呼（留空自动分配）','teacherName')+avatarPicker(1+(Object.keys(S.rooms).length-1)%4)}<div class="card tone" ondragover="event.preventDefault()" ondrop="event.preventDefault();addFiles(event.dataTransfer.files)">拖入同科课件或选择文件<input type="file" id="file" multiple accept=".pptx,.pdf" onchange="addFiles(this.files)"><small>本地解析 PPTX 和 PDF。扫描件与旧版 PPT 可先到学习空间导入。</small></div><div id="queue"></div>${available.length?'<b>关联已有材料</b>'+available.map(i=>`<label><input type="checkbox" name="existing" value="${i}"> ${esc(S.docs[i].name)}</label>`).join(''):''}<select id="goal"><option value="auto">自动 · 课件逐点 / 论文速览</option><option value="points">逐点学习</option><option value="overview">论文速览</option><option value="exam">考前自测</option><option value="custom">自定义</option></select><input id="custom" placeholder="自定义目标时填写"><small>已有材料保留原目标与进度。可移除混入的文件后分批创建其他学科。</small>${btn(append?'确认追加':'创建老师','upload('+append+')','Plus','p')}`)
 addFiles([])
}
function addFiles(fs){
 batch.push(...fs)
 if($('subject')&&!$('subject').value&&batch.length)$('subject').value=batch[0].name.replace(/\.[^.]+$/,'').replace(/[-_ ]*第?\d+[章节讲]?.*$/,'').trim()||batch[0].name.split('.')[0]
 $('queue').innerHTML=batch.map((f,i)=>`<div class="spread"><span class="cut">${esc(f.name)}</span>${btn('移除','batch.splice('+i+',1);addFiles([])','','pill')}</div>`).join('')
}
async function lib(op,a){let r=await pywebview.api.library(op,a);if(r.error)throw Error(r.error);return r.value}
async function upload(append){
 if(busy)return
 let name=$('subject')?.value.trim(),ids=Array.from(document.querySelectorAll('[name=existing]:checked'),x=>x.value),errors=[]
 if(!append&&!name)return info('请填写课程名')
 busy=true;let elements=$('modal').querySelectorAll('button,select,input');elements.forEach(x=>x.disabled=true)
 try{
 for(let f of batch){
 try{
 if(!f.size||f.size>104857600)throw Error('文件为空或超过 100 MB')
 info('正在解析 '+f.name)
 for(let n=0;n<f.size;n+=524288){
 let str=await new Promise((ok,no)=>{let r=new FileReader();r.onload=()=>ok(r.result.split(',')[1]);r.onerror=no;r.readAsDataURL(f.slice(n,n+524288))})
 await lib('chunk',{segment:str,first:!n})
 }
 let r=await lib('import',{name:f.name,opts:{goal:$('goal').value,custom:$('custom').value,minutes:30,start:S.today}})
 ids.push(r.id)
 }catch(e){errors.push(f.name+' · '+e.message)}
 }
 if(!ids.length)return info(errors.join('；')||'请选择材料')
 await run('enroll',{k:append?k:'home',name,ids,nickname:$('teacherName')?.value||'',avatar:+($('avatarIndex')?.value||0)})
 if(errors.length)dialog('部分材料未导入',esc(errors.join('；')))
 else if(!append)course()
 }finally{busy=false;status();elements.forEach(x=>x.disabled=false)}
}

async function follow(){
 let x=await rpc('windows')
 dialog('跟我看窗口',`<p>仅在本机识别所选演示窗口中的文字并持续匹配页码，不保存画面，不发送给模型。请使用独立演示窗口；标题变化会中止授权。</p><label>关联材料<select id="wd">${c.ids.filter(i=>S.docs[i]).map(i=>`<option value="${i}" ${i==c.next?.doc?'selected':''}>${esc(S.docs[i].name)}</option>`).join('')}</select></label>${x.items.length?'<label>指定 PowerPoint 或 WPS 演示窗口<select id="wi">'+x.items.map((t,i)=>`<option value="${i}">${esc(t)}</option>`).join('')+'</select></label>'+btn('授权本次跟课',"run('followStart',{index:+$('wi').value,doc:$('wd').value})",'Eye','p'):'<div class="note">未找到支持的演示窗口。请打开课件后刷新。</div>'}${btn('重新查找','follow()','RefreshCw')}`)
}
