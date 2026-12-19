"""Same interaction on the historic and current desktops, in isolated local profiles."""
import json, tempfile, os, sys, time, io, base64, traceback
from pathlib import Path
from desktop import Desktop
from smoke_school import deck
out = Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
done=[]
def probe(api):
    from System import Action
    from System.IO import MemoryStream
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as F
    w,mini=[api._windows[k] for k in ("main","mini")]
    js=w.evaluate_js
    def focus(window):
        window.events.loaded.wait(12)
        window.native.Invoke(Action(lambda:setattr(window.native,'Opacity',.01)))
        window.show()
    def shot(win,f):
        time.sleep(.4)
        stream=MemoryStream();tasks=[]
        win.native.Invoke(Action(lambda:tasks.append(win.native.webview.CoreWebView2.CapturePreviewAsync(F.Png,stream))))
        assert tasks[0].Wait(16000)
        (out/(f+'.png')).write_bytes(bytes(stream.ToArray()))
    def wait(expr,win=w):
        for _ in range(95):
            if win.evaluate_js(expr):return
            time.sleep(.1)
        raise RuntimeError(expr)
    try:
        focus(w);wait("!!window.pywebview && !!S && !pending")
        shot(w,'empty')
        js("enroll(false,[new File([Uint8Array.from(atob('"+deck('条件概率')+"'), t=>t.charCodeAt(0))],'计量经济学.pptx')]);void upload(false)")
        wait("!busy&&!pending&&!$('modal').open&&c.preparation?.phase==='local'")
        k=js('k')
        js("void run('quiz')")
        wait("!!c.quiz&&!pending")
        js("$('msg').value='分母为什么是 17？';$('msg').dispatchEvent(new Event('input'));")
        time.sleep(.65)
        shot(w,'typed')
        focus(mini);api._open('mini', k)
        wait("k==='"+k+"'&&!pending",mini)
        time.sleep(.65)
        shot(mini,'switch')
        trace={'source':js("$('msg').value"),'mini':mini.evaluate_js("$('msg').value")}
        js("void run('draft',{today:45})")
        wait("S.proposal?.today===45 && !pending")
        js("void selectRoom('"+k+"')")
        wait("k!=='home'&&!pending")
        js("$('msg').value='这道题我今天做了 30 分钟，还是不懂';void send()")
        wait("!pending&&!busy")
        trace.update(route=js("k==='home'?'home':'subject'"),minutes=js("S.proposal?.today"),question=js("!!S.rooms['"+k+"'].quiz"))
        shot(w,'help')
        print(trace)
        (out/'journey.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2),encoding="utf8")
        done.append(True)
    except Exception:
        traceback.print_exc()
        print(js("document.body.innerText.slice(-260)"))
    finally:api._exit()
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as profile:
        Desktop(Path(profile),False).launch(probe)
        assert done
