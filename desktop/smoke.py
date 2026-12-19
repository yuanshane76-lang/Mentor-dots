import app, webview, tempfile,time,traceback,sys
from pathlib import Path
tmp=tempfile.TemporaryDirectory()
api=app.Studio(Path(tmp.name),enable=False)
win=webview.create_window("Mentor-dots UI test",html=app.page(),js_api=api,width=int(sys.argv[1]),height=int(sys.argv[2]),hidden=True)
def run():
    from System import Action
    from System.IO import MemoryStream
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as F
    win.events.loaded.wait(14)
    win.native.Invoke(Action(lambda: setattr(win.native,'Opacity',0.01)))
    win.show()
    js=win.evaluate_js
    def wait(ex):
        for _ in range(60):
            if js(ex):return
            time.sleep(.1)
        raise RuntimeError(ex)
    def capture(f):
        time.sleep(.4)
        stream=MemoryStream()
        out=[]
        win.native.Invoke(Action(lambda:out.append(win.native.webview.CoreWebView2.CapturePreviewAsync(F.Png,stream))))
        assert out[0].Wait(4000)
        Path(f+'.png').write_bytes(bytes(stream.ToArray()))
    try:
        wait("document.querySelectorAll('.choice').length==2")
        print(js("[innerWidth,innerHeight,document.body.scrollWidth,document.body.scrollHeight,document.body.innerText.slice(-200)]"))
        capture('preview'+sys.argv[1])
        js("document.querySelector('.choice').click()")
        wait("!!document.querySelector('.wrong')")
        js("document.querySelectorAll('.scale button')[1].click()")
        wait("!!document.querySelector('.marked')")
        capture('retry')
        js("document.querySelectorAll('.choice')[1].click()")
        wait("!!document.querySelector('.right')")
        capture('done')
        js("document.querySelector('.spread>.primary').click()")
        wait("document.querySelector('.subtitle').textContent.includes('第 2')")
        js("document.querySelector('.person').click()")
        wait("document.querySelector('dialog').open")
        js("el('modal').close();el('planNav').click()")
        wait("!!document.querySelector('.blank')")
        from pptx import Presentation
        import io,base64
        deck=Presentation()
        for topic,text in [('单峰函数','单峰性；区间缩小的条件'),('黄金分割法','试探点的复用；区间更新'),('课堂练习','例题：求解一维搜索问题')]:
            slide=deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text=topic
            slide.placeholders[1].text=text
        buf=io.BytesIO()
        deck.save(buf)
        js("chooseDoc(new File([Uint8Array.from(atob('"+base64.b64encode(buf.getvalue()).decode()+"'),x=>x.charCodeAt(0))],'高级运筹学 · 一维搜索方法.pptx'))")
        capture('goals')
        js("el('saveDoc').click()")
        wait("document.querySelectorAll('.lessonRow').length==8")
        js("document.querySelector('.check').click()")
        wait("!!document.querySelector('.checked')")
        capture('plans')
        js("document.querySelector('.pageLink').click()")
        wait("!!el('coachQ')")
        print('PASS')
    except Exception:
        traceback.print_exc()
        print(js("document.body.innerText.slice(-260)"))
    finally:win.destroy()
webview.start(run,gui="edgechromium")
tmp.cleanup()
