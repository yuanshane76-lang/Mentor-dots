"""Desktop orchestration. No provider wait while a school transaction is open."""
from collections import defaultdict
from datetime import datetime
import re
import threading

from pi_worker import PiWorker
from tutor_agent import validate

INTERACTIVE = {"chat", "startPrepared", "teachPoint", "lesson", "reflect", "hint", "answer", "reveal", "quiz"}


class BotManager:
    def __init__(self, app):
        self.app = app
        self.worker = PiWorker()
        self.lanes = defaultdict(threading.Lock)
        self.limit = threading.BoundedSemaphore(3)
        self.activity = {}
        self.streams = {}

    def activity_for(self, room, turn):
        key = self._stream_key(room, turn)
        return {"status": self.activity.get(room, ""), "text": self.streams.get(key, "")}

    @staticmethod
    def _stream_key(room, turn):
        if isinstance(turn, str) and re.fullmatch(r"[a-f0-9]{32}", turn):
            return room, turn
        return None

    def close(self):
        self.worker.close()

    def _stage(self, k, label):
        self.activity[k] = {
            "read_study_context:learning_evidence":"正在核对过往作答",
            "read_study_context:related_materials":"正在对照其他课件",
            "read_study_context:knowledge_network":"正在查找先修知识",
            "read_study_context:previous_page":"正在翻阅前一页",
            "load_skill":"正在调整讲法", "remember_focus":"正在整理学习记录",
            "show_steps":"正在整理分步演示","start_practice":"正在准备练习","contact_homeroom":"正在联系班主任",
            "ask_subject":"正在安排老师跟进", "propose_plan":"正在拟定安排",
            "schedule_followup":"正在安排回访"
        }.get(label,"正在组织回复")

    def run(self, op, args):
        app = self.app
        school = app._school
        k = args.get("k", "home")
        revision = app._version
        with self.lanes[k], self.limit:
            with app._lock:
                route = app.model_status()
                if not route["teachers"] or route["revision"] != revision or app._sample or app._quitting:
                    raise ValueError("老师设置已更改，请刷新。")
                connection = app._connection
            now = school.simulated_time or datetime.now()
            turn = dict(op=op, preview=True, requireAI=app.require_ai,
                        question=str(args.get("text",args.get("typed","")))[:800])
            if op=="quiz" and args.get("topic"):
                return school.call(op, args, now)
            context = school.call(op, args, now, agent=turn)
            if context=={} and op=="_deliver":
                return None
            if context is None:
                return school.call(op, args, now)
            stream = self._stream_key(k, args.get("clientTurn"))

            def on_text(text, replace):
                if stream is not None:
                    previous = "" if replace else self.streams.get(stream, "")
                    self.streams[stream] = (previous + text)[:4200]

            try:
                if app._version != route["revision"] or app._quitting:
                    raise ValueError("老师设置已更改，请刷新。")
                self.activity[k] = "正在核对各科进度" if k=="home" else "正在结合课件和学习记录备课"
                packet = self.worker.ask(connection, context,
                                         current=lambda: app._version == revision and not app._quitting,
                                         progress=lambda label: self._stage(k, label.split(":")[0] if label.startswith("load_skill:") else label),
                                         **({"delta": on_text} if stream is not None else {}))
                turn.update(tools=packet.get("tools",[]),usage=packet.get("usage",{}))
                effects = validate(packet, context["actions"])
                reply = packet["reply"].strip()[:4200]
                if not reply or (reply == "NO_REPLY" and not turn.get("event")):
                    raise ValueError("老师暂时未能给出答复。")
                turn.update(reply=reply, effects=effects)
            except ValueError as exc:
                # Keep the original anchor/draft if a lesson could not start. Never fake a reply.
                if op not in ("_deliver", "answer") and not (op == "chat" and turn.get("graded")):
                    raise
                turn.update(reply="", effects={}, failure=str(exc))
            finally:
                self.activity.pop(k,None)
                self.streams.pop(stream, None)
            with app._lock:
                if app._version != route["revision"] or app._quitting:
                    raise ValueError("老师设置已更改，本次回复未写入。")
                turn.update(preview=False)
                return school.call(op, args, now, agent=turn)

    def tick(self, focused=False):
        app = self.app
        if not app.model_status()["teachers"] or app._sample:
            if app.require_ai:
                return None
            return app._school.call("tick", {"focused":focused})
        job = app._school.call("_dispatch", {"focused":focused})
        if job:
            return self.run("_deliver", job)
