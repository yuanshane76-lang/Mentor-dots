"""Multiplex JSON lines over private pipes. A broken worker never replays a paid request."""
import json
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import uuid

AGENT = Path(__file__).resolve().parent / "tutor-agent" / "lesson.mjs"


class PiWorker:
    def __init__(self):
        self.lock = threading.RLock()
        self.pending = {}
        self.process = None

    def _start(self):
        node = shutil.which("node")
        if not node or not (AGENT.parent / "node_modules/@mariozechner/pi-agent-core").is_dir():
            raise ValueError("缺少老师运行组件，请按安装说明安装 Node 和 Pi。")
        child = subprocess.Popen([node, str(AGENT)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, encoding="utf8",
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.process = child
        threading.Thread(target=self._listen, args=(child,), daemon=True).start()

    def _listen(self, child):
        try:
            for line in child.stdout:
                packet = json.loads(line)
                with self.lock:
                    if "progress" in packet or "delta" in packet:
                        entry = self.pending.get(packet["id"])
                        if entry and entry[0] is child:
                            entry[1].put(packet)
                        continue
                    entry = self.pending.pop(packet["id"], None)
                    if entry and entry[0] is child:
                        entry[1].put(packet)
        except (ValueError, OSError, KeyError):
            pass
        finally:
            with self.lock:
                if child is self.process:
                    self.process = None
                for key, (owner, out) in list(self.pending.items()):
                    if owner is child:
                        del self.pending[key]
                        out.put({})
            if child.poll() is None:
                child.kill()
            child.wait()
            child.stdin.close()
            child.stdout.close()

    def close(self):
        with self.lock:
            if self.process is not None:
                self.process.kill()
                self.process = None

    def ask(self, connection, context, *, current=lambda: True, progress=None, delta=None):
        key = uuid.uuid4().hex
        packet = dict(context, id=key, model=connection.model, provider=connection.provider,
                      baseUrl=connection.endpoint.removesuffix("/chat/completions"), key=connection.key)
        out = queue.Queue()
        try:
            with self.lock:
                if not current():
                    raise ValueError("模型设置已更改，请刷新。")
                if self.process is None or self.process.poll() is not None:
                    self._start()
                child = self.process
                self.pending[key] = (child, out)
                child.stdin.write(json.dumps(packet) + "\n")
                child.stdin.flush()
            result = out.get(timeout=72)
            while "progress" in result or "delta" in result:
                if current():
                    if progress and "progress" in result:
                        progress(result["progress"])
                    elif delta and isinstance(result.get("delta"), str):
                        delta(result["delta"], result.get("replace") is True)
                result = out.get(timeout=72)
            if result.get("quality"):
                raise ValueError("老师没有给出符合这次要求的回复，进度未前移，请再试一次。")
            if isinstance(result.get("reply"), str) and result["reply"].strip():
                return result
        except (OSError, queue.Empty):
            pass
        finally:
            with self.lock:
                self.pending.pop(key, None)
        raise ValueError("老师暂时没有连上模型，请检查连接后重试。")
