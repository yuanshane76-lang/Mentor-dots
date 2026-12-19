"""Run the actual WebView2 shell against a temporary school, without API requests."""
import tempfile,time,io,base64,traceback,os
from pathlib import Path
from pptx import Presentation
from desktop import Desktop
done=[]
def deck(t):
    p=Presentation()
    for title,body in [(t,"单峰函数的基本性质；区间缩小的条件"),("黄金分割法","试探点的复用；最优区间更新")]:
        s=p.slides.add_slide(p.slide_layouts[1]);s.shapes.title.text=title;s.placeholders[1].text=body
    b=io.BytesIO();p.save(b)
    return base64.b64encode(b.getvalue()).decode()

def smoke(api):
    from System import Action
    from System.IO import MemoryStream
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as F
    w=api._windows["main"]
    js=w.evaluate_js
    def wait(expr):
        for _ in range(80):
            if js(expr):return
            time.sleep(.11)
        raise RuntimeError(expr)
    def show(win):
        win.events.loaded.wait(12)
        win.native.Invoke(Action(lambda:setattr(win.native,'Opacity',0.01)))
        win.show()
    def shot(win,f):
        time.sleep(.5)
        stream=MemoryStream();out=[]
        win.native.Invoke(Action(lambda:out.append(win.native.webview.CoreWebView2.CapturePreviewAsync(F.Png,stream))))
        if not out[0].Wait(10000):
            win.restore()
            stream=MemoryStream()
            win.native.Invoke(Action(lambda:out.append(win.native.webview.CoreWebView2.CapturePreviewAsync(F.Png,stream))))
            assert out[-1].Wait(16000), "Capture failed for "+f
        Path('build/ui').mkdir(exist_ok=True,parents=True)
        Path('build/ui/'+f+'.png').write_bytes(bytes(stream.ToArray()))
    try:
        show(w)
        wait("!!window.pywebview && !!document.querySelector('.hero')")
        assert js("document.querySelector('.logo').textContent.trim()==='Mentor-dots'")
        assert js("document.querySelector('.brand').scrollWidth<=document.querySelector('.brand').clientWidth")
        shot(w,"teachers-start")
        for course in ("高级运筹学","计量经济学"):
            js("enroll(false,[new File([Uint8Array.from(atob('"+deck(course)+"'),t=>t.charCodeAt(0))],'"+course+".pptx')]);chooseAvatar("+str(2 if course=="高级运筹学" else 4)+");void upload(false)")
            wait("!busy && !pending && !$('modal').open && c.preparation?.phase==='local'")
            assert js("c.name") == course
        js("void selectRoom(Object.keys(S.rooms)[1])")
        wait("c.name==='高级运筹学'")
        js("void run('quiz')")
        wait("!!c.quiz")
        js("void run('answer',{id:c.quiz.id,choice:0})")
        wait("c.quiz?.stage===1")
        shot(w,"teachers-retry")
        js("void run('hint',{id:c.quiz.id})")
        wait("c.quiz.stage===2")
        js("void run('answer',{id:c.quiz.id,choice:1})")
        wait("!c.quiz && c.proof.length===2")
        shot(w,'teachers-class')
        js("$('msg').value='今晚只有半小时';void send()")
        wait("k==='home'&&!pending&&S.proposal?.today===30")
        shot(w,'teachers-plan')
        js("review()")
        js("void run('approve',{id:S.proposal.id})")
        wait("S.version===1")
        mini=api._windows["mini"];show(mini)
        api._open('mini','home')
        time.sleep(.4)
        assert mini.evaluate_js("S.version===1")
        shot(mini,"teachers-mini")
        mini.evaluate_js("agenda();Array.from($('form').querySelectorAll('button')).find(b=>b.textContent.includes('开始复测')).click()")
        for _ in range(90):
            if mini.evaluate_js("!!c.quiz"):break
            time.sleep(.12)
        assert mini.evaluate_js("!!c.quiz")
        mini.evaluate_js("void run('answer',{id:c.quiz.id,choice:0})")
        wait("S.plan.length===12")
        assert mini.evaluate_js("c.skills[0].level===3")
        mini.evaluate_js("void selectRoom('home')")
        time.sleep(.6)
        study=api._windows["study"]
        show(study)
        mini.evaluate_js("agenda();Array.from($('form').querySelectorAll('button')).find(b=>b.textContent.includes('开始学习')).click()")
        for _ in range(90):
            if study.evaluate_js("!!el('coachQ')"):break
            time.sleep(.15)
        assert study.evaluate_js("!!el('coachQ')")
        shot(study,'reading')
        study.evaluate_js("document.querySelector('#work .primary').click()")
        wait("S.plan.length===11")
        print("Study task completed and timetable synchronized",flush=True)
        print(js("[S.shortcut,S.background,document.body.scrollWidth,innerWidth]"),flush=True)
        # Full feature walk-through on the same ephemeral WebView2 instances.
        js("enroll(false,[new File([Uint8Array.from(atob('"+deck('皮尔逊相关系数')+"'),t=>t.charCodeAt(0))],'应用统计.pptx')]);chooseAvatar(1);$('teacherName').value='周老师';void upload(false)")
        wait("!busy && !pending && !$('modal').open && c.preparation?.phase==='local' && c.name==='应用统计'")
        js("void run('quiz')")
        wait("c.quiz?.topic==='correlation' && document.querySelectorAll('#messages .plot').length===2")
        js("showPanel('profile')")
        wait("$('drawer').textContent.includes('周老师')")
        js("dismiss();$('search').value='皮尔逊';roster()")
        assert js("document.querySelectorAll('#roster .person').length===1")
        js("$('search').value='';roster();$('msg').focus()")
        shot(w,'teacher-plots')
        js("zoomQuestion();document.querySelectorAll('#form .plot')[0].click()")
        wait("c.quiz?.stage===1 && !$('modal').open")
        js("document.querySelectorAll('#messages .plot')[1].click()")
        wait("!c.quiz && c.skills[0].level===2")
        js("showPanel('records')")
        wait("$('drawer').textContent.includes('辅助完成')")
        shot(w,'teacher-records')
        js("dismiss();showPanel('docs')")
        wait("$('drawer').textContent.includes('应用统计.pptx')")
        js("dismiss();editTeacher();$('nickname').value='孙老师';chooseAvatar(3);$('form').querySelector('.p').click()")
        wait("c.nickname==='孙老师' && c.avatar===3 && !pending")
        js("$('msg').value='保留草稿';void selectRoom('home')")
        wait("k==='home' && !pending")
        js("void selectRoom(Object.keys(S.rooms).at(-1))")
        wait("c.nickname==='孙老师' && !pending")
        assert js("$('msg').value==='保留草稿'")
        js("void run('draft',{today:30})")
        wait("k==='home' && !!S.proposal && !pending")
        js("void run('reject',{id:S.proposal.id})")
        wait("S.version===1 && !S.proposal")
        study.restore()
        study.evaluate_js("void openLibrary()")
        for _ in range(90):
            if study.evaluate_js("!!document.querySelector('.planhero')"):break
            time.sleep(.1)
        assert study.evaluate_js("!!document.querySelector('.planhero')")
        shot(study,'library')
        study.evaluate_js("closeLibrary();void act('load')")
        time.sleep(.7)
        assert study.evaluate_js("!!el('chart') && !!document.querySelector('.av .face')")
        assert study.evaluate_js("document.querySelector('#brand .logo').textContent.trim()==='Mentor-dots'")
        assert study.evaluate_js("document.querySelector('#brand .logo').getBoundingClientRect().right<=el('side').getBoundingClientRect().right")
        shot(study,'lab')
        print("Charts, identity, search, drafts, rejection, reading and lab passed",flush=True)
        print("PASS",flush=True);done.append(1)
    except Exception:
        traceback.print_exc();print(js("document.body.innerText.slice(-360)"),flush=True)
    finally:api._exit()

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        Desktop(Path(tmp),False).launch(smoke)
        assert done
