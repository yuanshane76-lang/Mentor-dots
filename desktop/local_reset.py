"""Reset the Windows profile after the previous desktop process has exited."""
import os
import subprocess
import sys
from pathlib import Path
import winreg

import pywintypes
import pythoncom
import win32api
import win32con
import win32event
from win32com.shell import shell, shellcon


RESET_AFTER = "--reset-local-data-after"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "MentorTeachers"
RECYCLE_ON_DELETE = 0x00080000
STOP_ON_ERROR = 0x00100000


def restart_for_reset():
    command = [sys.executable]
    environment = os.environ.copy()
    if getattr(sys, "frozen", False):
        environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    else:
        command.extend(["-B", str(Path(__file__).with_name("desktop.py"))])
    command.extend([RESET_AFTER, str(os.getpid())])
    try:
        subprocess.Popen(command, env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError:
        raise ValueError("无法启动重置，请重新打开应用后再试。") from None


def wait_for_exit(pid):
    try:
        process = win32api.OpenProcess(win32con.SYNCHRONIZE, False, pid)
    except pywintypes.error as error:
        if error.winerror == 87 and pid > 0:
            return  # The previous desktop instance already exited.
        raise ValueError("无法等待旧窗口关闭。") from None
    try:
        if win32event.WaitForSingleObject(process, 25000) != win32event.WAIT_OBJECT_0:
            raise ValueError("应用还未完全退出，请关闭后再重试。")
    except pywintypes.error:
        raise ValueError("无法等待旧窗口关闭。") from None
    finally:
        process.Close()


def recycle_profile(profile):
    if profile.name != "MentorStudio":
        raise ValueError("无法确认本地数据目录。")
    if profile.is_symlink() or profile.is_junction():
        raise ValueError("本地数据目录是一个链接，无法安全重置。")
    if not profile.exists():
        return

    target = profile.resolve(strict=True)
    if not target.is_dir() or target != profile.parent.resolve(strict=True) / "MentorStudio":
        raise ValueError("无法确认本地数据目录。")

    operation = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None,
                                           pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IFileOperation)
    operation.SetOperationFlags(RECYCLE_ON_DELETE | STOP_ON_ERROR | shellcon.FOF_NOERRORUI |
                                shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT)
    item = shell.SHCreateItemFromParsingName(str(target), None, shell.IID_IShellItem)
    operation.DeleteItem(item, None)
    operation.PerformOperations()
    if operation.GetAnyOperationsAborted() or profile.exists():
        raise ValueError("无法把本地数据移入回收站，请关闭其他 Mentor 窗口后再试。")


def reset_profile(profile):
    try:
        recycle_profile(profile)
    except pywintypes.com_error:
        raise ValueError("无法把本地数据移入回收站，请检查回收站设置。") from None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, RUN_VALUE)
    except FileNotFoundError:
        pass
