"""Execute the existing dsh-office tools in a private, per-turn subprocess."""
import json
import os
from pathlib import Path
from queue import Empty, Queue
import shutil
import subprocess
from threading import Thread
from time import monotonic

from task_tools import TurnStopped, ValidationError


WORKER = Path(__file__).resolve().parent / "tutor-agent" / "office_worker.mjs"


class OfficeTools:
    def __init__(self, workspace, current, stopped):
        self.workspace = workspace
        self.current = current
        self.stopped = stopped
        self.process = None
        self.responses = Queue()
        self.sequence = 0
        self.enabled = False
        self.used = False
        self.files = []

    def __enter__(self):
        node = shutil.which("node")
        if not node:
            raise ValueError("找不到 Node.js，请按安装说明配置办公工具。")
        env = {key: value for key, value in os.environ.items() if key.upper() in ("SYSTEMROOT", "WINDIR", "PATH")}
        env.update(TEMP=self.workspace["directory"], TMP=self.workspace["directory"])
        try:
            self.process = subprocess.Popen(
                [node, str(WORKER)], env=env, cwd=self.workspace["directory"], stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.reader = Thread(target=self._read, args=(self.process.stdout,), daemon=True)
            self.reader.start()
            ready = self._request(workspace=self.workspace)
            self.skill = ready["skill"]
            self.tools = ready["tools"]
            self.names = {tool["name"] for tool in self.tools}
        except (OSError, KeyError, TypeError):
            self.close()
            raise ValueError("办公工具无法启动，请检查安装依赖。") from None
        except ValidationError as error:
            self.close()
            raise ValueError(str(error)) from None
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *_exc):
        self.close()

    def close(self):
        process, self.process = self.process, None
        if process is None:
            return
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdin.close()
        process.stdout.close()
        if hasattr(self, "reader"):
            self.reader.join(timeout=2)

    def _read(self, pipe):
        try:
            for line in pipe:
                self.responses.put(json.loads(line))
        except (ValueError, OSError):
            pass
        finally:
            self.responses.put(None)

    def _request(self, **payload):
        def ensure_current():
            if self.stopped():
                raise TurnStopped("已停止回复。")
            if not self.current():
                raise ValidationError("学习依据已变化，办公结果未保存。")

        ensure_current()
        self.sequence += 1
        try:
            self.process.stdin.write(json.dumps(dict(payload, id=self.sequence), ensure_ascii=False) + "\n")
            self.process.stdin.flush()
        except (AttributeError, OSError):
            raise ValidationError("办公工具已断开，请重试。") from None
        deadline = monotonic() + 90
        while monotonic() < deadline:
            ensure_current()
            try:
                response = self.responses.get(timeout=0.25)
            except Empty:
                continue
            ensure_current()
            if not isinstance(response, dict) or response.get("id") != self.sequence:
                raise ValidationError("办公工具已断开，请重试。")
            if response.get("error"):
                raise ValidationError(response["error"])
            return response
        raise ValidationError("办公工具等待超时，请重试。")

    def activate(self):
        self.enabled = True
        return self.skill

    def call(self, name, arguments):
        if name not in self.names or not self.enabled:
            raise ValidationError("请先加载 dsh-office Skill，并选择本轮开放的工具。")
        self.used = True
        response = self._request(name=name, arguments=arguments)
        self.files = response["files"]
        if response.get("isError"):
            raise ValidationError(response.get("text") or "办公工具执行失败。")
        return {key: response[key] for key in ("text", "summary", "subject") if response.get(key)}
