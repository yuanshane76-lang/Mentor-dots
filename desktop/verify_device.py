"""Isolated WinForms integration probe. Never inject physical keyboard/mouse input."""
import ctypes
from datetime import datetime,timedelta
import json
import tempfile
import time
import traceback
from pathlib import Path
import sys
import sample_course


def check_devices(cls):
    out=Path(tempfile.mkdtemp(prefix="Mentor-dots-device-"))
    print(out,flush=True)
    report=dict(frozen=bool(getattr(sys,"frozen",False)),ok=False)
    def checks(api):
        from System import Action
        try:
            main,mini=api._windows["main"],api._windows["mini"]
            def wait(test):
                for _ in range(160):
                    if test():return
                    time.sleep(.08)
                raise TimeoutError("Test window was not ready")
            mini.events.loaded.wait(10)
            def prepare():
                main.native.Opacity=.01
                mini.native.Opacity=.01
                main.native.Show()
                main.native.Close()
            main.native.Invoke(Action(prepare))
            report['closed_to_tray']=bool(api._tray.Visible and not main.native.Visible)
            report['tray_entries']=int(api._tray.ContextMenuStrip.Items.Count)
            wait(lambda:api._shortcut!="注册中")
            report["default"]=api._shortcut
            if "冲突" in api._shortcut:
                api.desk("settings",dict(api._cfg,hotkey="J"))
                wait(lambda:"冲突" not in api._shortcut)
            report["registered"]=api._shortcut
            # Deliver WM_HOTKEY only to our own message loop after successful registration.
            wait(lambda:ctypes.windll.user32.PostThreadMessageW(api._key_thread,0x312,17,0))
            wait(lambda:mini.native.Visible)
            report["message_loop_opened_mini"]=True
            mini.native.Invoke(Action(mini.native.Hide))
            now=datetime.now().replace(hour=14,minute=0,second=0,microsecond=0)
            k=sample_course.populate(api,now)
            api._school.simulated_time=now
            api._school.call("later",dict(k=k),now)
            start=now+timedelta(minutes=20)
            alert=api._school.call("tick",dict(focused=False),start)
            assert alert and alert[0]==k
            # No course name or sample text on the user's desktop.
            api._alert((k,"通知测试","本机自检中，无需操作。"))
            report["notification_requested"]=True
            time.sleep(3)
            report["shown_callback"]=api._delivery.get("shown",False)
            report["clicked_callback"]=api._delivery.get("clicked",False)
            report["visible_to_person"]="unverified"
            report["click_handler"]="simulated"
            api._on_balloon(None,None,simulated=True)
            wait(lambda:mini.native.Visible and mini.evaluate_js("k")==k)
            report["handler_opened_correct_room"]=True
            r=api._school.call("later",dict(k=k),start)
            report["scheduled"]=r["rooms"][k]["messages"][-1]["text"]
            assert "15:20" in report["scheduled"]
            assert not api._school.call("tick",{},start+timedelta(minutes=20))
            api._school.call("quiet",dict(k=k),start+timedelta(minutes=21))
            assert not api._school.call("tick",{},start+timedelta(minutes=60))
            report["quiet_suppression"]=True
            report["ok"]=bool(report["closed_to_tray"] and report["tray_entries"] and report["registered"].startswith("Ctrl"))
        except Exception:
            report["error"]=traceback.format_exc()
        finally:
            (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
            api._exit()
    with tempfile.TemporaryDirectory() as folder:
        cls(Path(folder),False).launch(checks)
    if not report['ok']:raise SystemExit(1)
