"""Exercise the real Windows OCR and window consent flow on generated local material.

Refuses to target an existing Office session. The worker runs on a dedicated
non-interactive desktop, never switches the user's desktop, and captures only
the window of the generated test file. No screenshots or OCR text are saved.
"""
import argparse
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from uuid import uuid4

import win32api
import win32con
import win32event
import win32gui
import win32process
import win32service


def spawn(desktop, args):
    startup = win32process.STARTUPINFO()
    startup.lpDesktop = desktop
    startup.dwFlags = win32con.STARTF_USESHOWWINDOW
    startup.wShowWindow = win32con.SW_SHOWNOACTIVATE
    process, thread, pid, _ = win32process.CreateProcess(
        None, subprocess.list2cmdline(args), None, None, False,
        win32con.CREATE_NO_WINDOW, None, None, startup)
    thread.Close()
    return process, pid


def desktop_name():
    current = win32service.GetThreadDesktop(win32api.GetCurrentThreadId())
    return win32service.GetUserObjectInformation(current,win32con.UOI_NAME)


def office_running():
    # Only ask the OS if the application is running. Never enumerate other desktops.
    result=subprocess.check_output(['tasklist.exe','/FI','IMAGENAME eq POWERPNT.EXE',
                                    '/FO','CSV','/NH'], creationflags=subprocess.CREATE_NO_WINDOW)
    return b'powerpnt.exe' in result.lower()


def own_windows(pid):
    owned=[]
    def read(h, _):
        if win32process.GetWindowThreadProcessId(h)[1]==pid and win32gui.IsWindowVisible(h):
            owned.append(h)
        return True
    win32gui.EnumWindows(read,None)
    return owned


@contextmanager
def owned_presentation(source,report):
    office=Path(os.environ['ProgramFiles'])/'Microsoft Office/root/Office16/POWERPNT.EXE'
    if not office.is_file() or office_running():
        raise RuntimeError("PowerPoint unavailable or existing session detected")
    process,pid=spawn(desktop_name(),[str(office), "/S", str(source)])
    try:
        for _ in range(120):
            if win32event.WaitForSingleObject(process,100)==0:
                raise RuntimeError("PowerPoint closed before opening test deck")
            for h in own_windows(pid):
                if source.stem in win32gui.GetWindowText(h) and win32gui.GetClassName(h)=="screenClass":
                    report["office_found"]=True
                    time.sleep(1)
                    yield h,pid
                    return
        raise RuntimeError("No matching window for the generated lesson")
    finally:
        for h in own_windows(pid):
            if source.stem in win32gui.GetWindowText(h) and win32process.GetWindowThreadProcessId(h)[1]==pid:
                win32gui.PostMessage(h,win32con.WM_CLOSE,0,0)
        report["office_closed"]=win32event.WaitForSingleObject(process,12000)==0
        process.Close()
def lesson(variant):
    if variant=='default':
        from sample_course import deck
        return deck([("中国大学生学习时间管理","任务安排和考试时间计划"),
                     ("条件概率与样本空间","已知条件下的人数比例")])
    import io
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls
    slides=Presentation()
    for title in ("黄金分割法与区间缩小的条件","中国大学生学习时间管理"):
        slide=slides.slides.add_slide(slides.slide_layouts[6])
        frame=slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1)).text_frame
        text=frame.paragraphs[0].add_run()
        text.text=title
        text.font.name="Microsoft YaHei"
        text.font.size=Pt(22)
        text._r.get_or_add_rPr().append(parse_xml(f'<a:ea {nsdecls("a")} typeface="Microsoft YaHei"/>'))
    buffer=io.BytesIO()
    slides.save(buffer)
    return buffer.getvalue()


def workflow(source, hwnd, pid, report):
    import ctypes
    import follow
    from desktop import Desktop

    api=Desktop(source.parent/"school",False)
    api._library.chunk(base64.b64encode(source.read_bytes()),True)
    doc=api._library.ingest(source.name,dict(start="2027-01-04",goal="points",minutes=30))["id"]
    key=api._school.call("enroll",dict(ids=[doc],name="演示"))["selected"]
    def command(op,**kw):
        value=api.desk(op,dict(k=key,**kw))
        if "error" in value:raise RuntimeError(value["error"])
        return value

    row=follow.identity(hwnd)
    assert row and row[1]==pid and source.stem in row[2]
    def consent():
        selection=command("windows")
        index=selection["items"].index(row[2])
        command("followStart",grant=selection["grant"],index=index,doc=doc)
        assert api._watch.session["row"]==row

    captures=[]
    grab=follow.grab
    def guarded(h):
        if h!=hwnd or follow.identity(h)!=row:
            raise RuntimeError("Capture attempted outside the test presentation")
        captures.append(h)
        return grab(h)

    def match(expected):
        hit=None
        for _ in range(6):
            hit=api._watch.step()
            if hit:break
            time.sleep(.25)
        if not hit or hit["page"]!=expected:
            raise RuntimeError(f"Slide {expected} could not be confirmed")
        api._school.call("follow",dict(**hit,focused=False))
        assert command("get")["rooms"][key]["next"]["page"]==expected
        report["matched_pages"].append(expected)

    report["matched_pages"]=[]
    # An inactive desktop has no foreground window. Only substitute the
    # session-unlocked signal. HWND identity, PrintWindow and WinRT are real.
    report["inactive_desktop_has_foreground"]=bool(ctypes.windll.user32.GetForegroundWindow())
    with patch("follow.ctypes.windll.user32.GetForegroundWindow",return_value=hwnd), \
            patch("follow.grab",side_effect=guarded):
        assert api._watch.step() is None and not captures
        consent()
        match(1)
        count=len(captures)
        assert command("hold")["watch"]["paused"]
        win32api.PostMessage(hwnd,win32con.WM_KEYDOWN,win32con.VK_RIGHT,0)
        win32api.PostMessage(hwnd,win32con.WM_KEYUP,win32con.VK_RIGHT,0)
        time.sleep(1.5)
        assert api._watch.step() is None and len(captures)==count
        report["pause_no_capture"]=True
        assert not command("hold")["watch"]["paused"]
        match(2)
        count=len(captures)
        command("stop")
        assert api._watch.step() is None and len(captures)==count and not api._watch.session
        report["stop_no_capture"]=True
        consent()
        assert follow.identity(hwnd)==row
        win32gui.SetWindowText(hwnd,source.stem+"-changed")
        assert win32gui.GetWindowText(hwnd)!=row[2]
        assert api._watch.step() is None and not api._watch.session and len(captures)==count
        report["title_change_revokes"]=True
        report["capture_count"]=count
        report["only_selected_window"]=True


def worker(name,out,variant):
    if not name.startswith("MentorQA-") or desktop_name()!=name:
        raise RuntimeError("Refusing to run on a shared desktop")
    report=dict(ok=False,isolated=True,template=variant,source="Generated temporary two-slide PPTX",
                window="Microsoft PowerPoint slideshow",capture="PrintWindow",
                ocr="Windows.Media.Ocr",
                simulated="GetForegroundWindow (session-unlocked predicate only)")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/(name+".pptx")
            source.write_bytes(lesson(variant))
            with owned_presentation(source,report) as (hwnd,pid):
                workflow(source,hwnd,pid,report)
            assert report["office_closed"]
        report["ok"]=True
    except Exception as e:
        report["error"]=type(e).__name__+": "+str(e)
        raise
    finally:
        out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path,help="New JSON report file")
    parser.add_argument("--worker",help=argparse.SUPPRESS)
    parser.add_argument("--template",choices=["default","single"],default="default")
    args=parser.parse_args()
    if not __debug__:parser.error("Assertions must be enabled")
    out=args.out.resolve()
    if out.exists():parser.error("Choose a new report path")
    if args.worker:
        worker(args.worker,out,args.template)
        return
    out.parent.mkdir(parents=True,exist_ok=True)
    name="MentorQA-"+uuid4().hex
    desk=win32service.CreateDesktop(name,0,win32con.GENERIC_ALL,None)
    try:
        proc,_=spawn(name,[sys.executable,"-B","-X","utf8",str(Path(__file__).resolve()),
                          "--worker",name,"--out",str(out),"--template",args.template])
        try:
            if win32event.WaitForSingleObject(proc,90000)!=0:
                raise TimeoutError("The isolated follow check did not finish")
            result=win32process.GetExitCodeProcess(proc)
            if out.is_file():print(out.read_text(encoding="utf8"))
            if result or not out.is_file():raise SystemExit(result or 1)
        finally:proc.Close()
    finally:desk.CloseDesktop()


if __name__=="__main__":
    main()
