"""Read only an explicitly selected presentation window. Never capture the desktop."""
import asyncio
import ctypes
import re
from pathlib import Path
import win32gui as gui
import win32process
import win32api
import win32ui
from PIL import Image

def identity(h):
    if not h or not gui.IsWindow(h) or not gui.IsWindowVisible(h):return
    pid=win32process.GetWindowThreadProcessId(h)[1]
    try:
        proc=win32api.OpenProcess(0x410,False,pid)
        exe=Path(win32process.GetModuleFileNameEx(proc,0)).name.lower()
        proc.Close()
    except Exception:return
    title=gui.GetWindowText(h)
    if exe not in ("powerpnt.exe","wpp.exe","wps.exe"):return
    if exe=="wps.exe" and not re.search(r"\.pptx?\b|演示",title,re.I):return
    if title:return (h,pid,title)

def choices():
    out=[]
    def read(h,_):
        row=identity(h)
        if row:out.append(row)
        return True
    gui.EnumWindows(read,None)
    return out

def grab(h):
    # PrintWindow targets a single HWND. No fallback to BitBlt on a display.
    if not h or not gui.IsWindow(h) or gui.IsIconic(h):return
    _,_,w,y=gui.GetClientRect(h)
    if w<100 or y<100 or w*y>24000000:return
    dc=gui.GetDC(h)
    if not dc:return
    view=win32ui.CreateDCFromHandle(dc)
    dest=view.CreateCompatibleDC()
    bitmap=win32ui.CreateBitmap()
    try:
        bitmap.CreateCompatibleBitmap(view,w,y)
        old=dest.SelectObject(bitmap)
        if not ctypes.windll.user32.PrintWindow(ctypes.c_void_p(h),ctypes.c_void_p(dest.GetSafeHdc()),3):return
        dest.SelectObject(old)
        return Image.frombuffer("RGB",(w,y),bitmap.GetBitmapBits(True),"raw","BGRX",0,1)
    finally:
        dest.DeleteDC()
        gui.ReleaseDC(h,dc)
        gui.DeleteObject(bitmap.GetHandle())

async def recognize(img):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter
    from winrt.windows.graphics.imaging import SoftwareBitmap,BitmapPixelFormat
    from winrt.windows.globalization import Language
    engine=OcrEngine.try_create_from_language(Language("zh-Hans-CN")) or OcrEngine.try_create_from_user_profile_languages()
    img.thumbnail((1700,1300))
    with DataWriter() as writer, SoftwareBitmap(BitmapPixelFormat.GRAY8,*img.size) as buf:
        writer.write_bytes(img.convert("L").tobytes())
        buf.copy_from_buffer(writer.detach_buffer())
        return (await engine.recognize_async(buf)).text

def grams(x):
    x=re.sub(r"\W","",x.lower())
    return {x[i:i+3] for i in range(len(x)-2)}

def locate(text,pages):
    """Require distinctive text, even when the shortest slide wins on score."""
    source=grams(text)
    scores=[]
    seen=set()
    shared=set()
    for n,lines in enumerate(pages,1):
        tokens=grams(" ".join(lines))
        matches=tokens & source
        shared.update(matches & seen)
        seen.update(matches)
        hits=len(matches)
        if hits>=4:
            scores.append((hits/(len(tokens)**.5),n,matches,len(tokens)))
    if not scores:return
    scores.sort(reverse=True,key=lambda row:row[0])
    score,page,matches,size=scores[0]
    unique=len(matches-shared)
    # Common headers are not evidence. Ambiguity always requires manual selection.
    if unique<4 or (len(scores)>1 and score<=scores[1][0]*1.18):return
    if score>=1.6:return page
    # Low-density slides with OCR loss can be unusually penalized by the
    # length-normalized score. Require substantial coverage on *both* sides,
    # six exclusive trigrams, no credible second page, and Watch's second frame.
    if len(scores)==1 and unique>=6 and unique>=.30*max(size,len(source)):
        return page

class Watch:
    def __init__(self):
        self.session=None
        self.status=""
        self.paused=False

    def stop(self):
        self.session=None
        self.status=""
        self.paused=False

    def start(self,row,k,doc,pages):
        if not row or identity(row[0])!=tuple(row):raise ValueError("窗口已变化，请重新选择")
        self.session=dict(row=tuple(row),k=k,doc=doc,pages=pages,history=[],candidate=None)
        self.status="正在匹配页面"
        self.paused=False

    def step(self):
        s=self.session
        if not s or self.paused:return
        h=s["row"][0]
        if not gui.IsWindow(h) or not ctypes.windll.user32.GetForegroundWindow():
            self.stop()
            return
        if gui.IsIconic(h):
            self.status="已最小化 · 暂停"
            return
        if identity(h)!=s["row"]:
            self.stop()
            return
        img=grab(h)
        if s is not self.session or self.paused:return
        if img is None or identity(h)!=s["row"]:
            self.status="无法读取 · 暂停"
            return
        n=locate(asyncio.run(recognize(img)),s["pages"])
        if s is not self.session or self.paused or identity(h)!=s["row"]:return
        if n!=s["candidate"] or not n:
            s["candidate"]=n
            self.status="确认页面中" if n else "未匹配 · 请手动选页"
            return
        self.status=f"第 {n} 页"
        if s["history"][-1:]==[n]:return
        repeat=n in s["history"][-6:]
        s["history"].append(n)
        return dict(k=s["k"],doc=s["doc"],page=n,repeat=repeat)
