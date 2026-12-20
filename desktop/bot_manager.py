"""Desktop orchestration. No provider wait while a school transaction is open."""
from collections import defaultdict
from datetime import datetime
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

    def close(self):
        self.worker.close()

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
            turn = dict(op=op, preview=True, question=str(args.get("text",args.get("typed","")))[:800])
            if op=="quiz" and args.get("topic"):
                return school.call(op, args, now)
            context = school.call(op, args, now, agent=turn)
            if context is None:
                return school.call(op, args, now)
            try:
                if app._version != route["revision"] or app._quitting:
                    raise ValueError("老师设置已更改，请刷新。")
                packet = self.worker.ask(connection, context,
                                         current=lambda: app._version == revision and not app._quitting)
                effects = validate(packet, context["actions"])
                reply = packet["reply"].strip()[:4200]
                if not reply or (reply == "NO_REPLY" and not turn.get("event")):
                    raise ValueError("老师暂时未能给出答复。")
                turn.update(reply=reply, effects=effects)
            except ValueError as exc:
                # Keep the original anchor/draft if a lesson could not start. Never fake a reply.
                if op not in ("_deliver", "answer", "hint", "reveal") and not turn.get("graded"):
                    raise
                turn.update(reply="", effects={}, failure=str(exc))
            with app._lock:
                if app._version != route["revision"] or app._quitting:
                    raise ValueError("老师设置已更改，本次回复未写入。")
                turn.update(preview=False)
                return school.call(op, args, now, agent=turn)

    def tick(self, focused=False):
        app = self.app
        if not app.model_status()["teachers"] or app._sample:
            return app._school.call("tick", {"focused":focused})
        job = app._school.call("_dispatch", {"focused":focused})
        if job:
            return self.run("_deliver", job)
