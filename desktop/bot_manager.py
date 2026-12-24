"""Desktop orchestration. No provider wait while a school transaction is open."""
from collections import defaultdict
from contextlib import ExitStack
from datetime import datetime
import re
import threading
from time import monotonic

from office_workspace import OfficeWorkspace
from pi_worker import PiWorker, TurnStopped
from research import ResearchTools, LABELS as RESEARCH_LABELS
from tutor_agent import LESSON_END, split_lesson_reply, teaching_presentation, validate
from learning_review import ReviewTools

INTERACTIVE = {"chat", "startPrepared", "teachPoint", "lesson", "reflect", "hint", "answer", "reveal", "quiz"}
OFFICE_FORMAT = re.compile(r"(?:PPTX?|Word|DOCX|XLSX?|Excel|PDF|幻灯片|演示文稿|电子表格|文档)", re.I)
OFFICE_ACTION = re.compile(r"生成|制作|做成|帮我做|做一[个份套]|写一份|创建|修改|编辑|转成|转换|导出|合并|整理成|读回")
TOOL_LABELS = {
    **RESEARCH_LABELS,
    "plan_work": "制定任务计划",
    "load_skill": "加载 Skill",
    "read_study_context": "查阅学习资料",
    "remember_focus": "登记学习记录",
    "show_steps": "准备分步演示",
    "present_lesson": "组织讲解图示",
    "start_practice": "准备练习",
    "contact_homeroom": "请 Mentor 协调",
    "ask_subject": "请课程 Dot 跟进",
    "propose_plan": "拟定学习安排",
    "schedule_followup": "安排回访",
    "propose_learning_claim": "登记理解判断",
    "review_materials": "梳理课件",
    "build_knowledge_graph": "整理知识网络",
    "build_learning_profile": "汇总学习证据",
    "pptx_create": "制作演示文稿",
    "pptx_edit": "修改演示文稿",
    "pptx_read": "读取演示文稿",
    "docx_create": "制作 Word 文档",
    "docx_read": "读取 Word 文档",
    "xlsx_write": "制作电子表格",
    "xlsx_read": "读取电子表格",
    "xlsx_edit": "修改电子表格",
    "xlsx_recalc": "核对表格公式",
    "xlsx_audit": "检查公式结构",
    "pdf_create": "制作 PDF",
    "pdf_read": "读取 PDF",
    "pdf_merge": "合并 PDF",
}


class TurnActivity:
    MAX_REASONING_CHARS = 32_000

    def __init__(self):
        self.text = ""
        self.status = "正在等待回复"
        self.rows = {}
        self.started = {}
        self.thinking = None
        self.reasoning_left = self.MAX_REASONING_CHARS
        self.presentation = None
        self.lesson_source = None
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.finishing = False
        self.current = None

    def stop(self):
        with self.lock:
            if self.finishing:
                return False
            self.stopped.set()
            return True

    def finish(self):
        with self.lock:
            if self.stopped.is_set():
                raise TurnStopped("已停止回复。")
            self._finish_thinking()
            self.finishing = True
            return [item.copy() for item in self.rows.values()]

    def snapshot(self):
        if self.stopped.is_set():
            return {"status": "正在停止", "text": "", "stopped": True}
        if self.current and not self.current():
            return {"status": "学习依据已更新", "text": "", "stale": True}
        with self.lock:
            now = monotonic()
            timeline = [dict(row, seconds=int(now - self.started[key])) if row["status"] == "running" else row
                        for key, row in self.rows.items()]
            topic, text = split_lesson_reply(self.text) if self.lesson_source else ("", self.text)
            if self.lesson_source and text.startswith("#") and "\n" not in text and not topic:
                text = ""
            return dict(status=self.status, text=text, timeline=timeline, presentation=self.presentation,
                        lessonTopic=topic, lessonSource=self.lesson_source)

    def append(self, delta, replace):
        with self.lock:
            self._finish_thinking()
            self.text = (("" if replace else self.text) + delta)[:4200]

    def _start_row(self, key, **values):
        self.started[key] = monotonic()
        self.rows[key] = dict(values, status="running")

    def _finish_row(self, key, status, **values):
        self.rows[key] = dict(self.rows[key], **values, status=status,
                              seconds=round(monotonic() - self.started.pop(key), 1))

    def _finish_thinking(self):
        if self.thinking is not None:
            self._finish_row(self.thinking, "done")
            self.thinking = None
            self.status = "正在组织回复"

    def event(self, event):
        kind = event.get("kind")
        call = event.get("call")
        with self.lock:
            if kind == "thinking_start" and self.thinking is None and len(self.rows) < 48:
                self.thinking = ("thinking", len(self.rows))
                self._start_row(self.thinking, kind="thinking", label="模型思考", reasoning="")
                self.status = "正在思考"
            elif kind == "thinking_delta" and self.thinking is not None:
                delta = event.get("delta")
                if isinstance(delta, str) and delta:
                    row = self.rows[self.thinking]
                    part = delta[:self.reasoning_left]
                    row["reasoning"] += part
                    self.reasoning_left -= len(part)
                    if len(part) < len(delta):
                        row["truncated"] = True
            elif kind == "thinking_end":
                self._finish_thinking()
            elif kind == "start" and isinstance(call, str) and len(call) <= 200 and call not in self.rows and len(self.rows) < 48:
                self._finish_thinking()
                name = event.get("name")
                label = TOOL_LABELS.get(name, "执行工具")
                subject = event.get("subject")
                if name == "load_skill" and subject == "search":
                    self.lesson_source = None
                self._start_row(call, kind="plan" if name == "plan_work" else "tool", label=label,
                                tool=name if name in TOOL_LABELS else "", subject=subject[:180] if isinstance(subject, str) else "")
                self.status = label + "中"
            elif kind == "end" and call in self.started:
                status = event.get("status")
                changes = {}
                steps = event.get("steps")
                if isinstance(steps, list):
                    changes["steps"] = [step[:100] for step in steps[:5] if isinstance(step, str) and step.strip()]
                for field in ("subject", "summary"):
                    if isinstance(event.get(field), str):
                        changes[field] = event[field][:180]
                if self.rows[call].get("tool") == "present_lesson" and status == "done":
                    if presentation := teaching_presentation(event.get("presentation")):
                        self.presentation = presentation
                self._finish_row(call, status if status in ("done", "failed", "staged") else "failed", **changes)
                self.status = "正在组织回复"


class BotManager:
    def __init__(self, app, learning_runtime=None):
        self.app = app
        self.worker = PiWorker()
        self.learning_runtime = learning_runtime if learning_runtime is not None else self.worker
        self.lanes = defaultdict(threading.Lock)
        self.limit = threading.BoundedSemaphore(3)
        self.activity = {}
        self.streams = {}

    def activity_for(self, room, turn):
        stream = self.streams.get(self._stream_key(room, turn))
        return dict(stream.snapshot(), active=True) if stream else {"active": False, "text": "", "status": ""}

    def stop(self, room, turn):
        stream = self.streams.get(self._stream_key(room, turn))
        return bool(stream and stream.stop())

    @staticmethod
    def _stream_key(room, turn):
        if isinstance(room, str) and isinstance(turn, str) and re.fullmatch(r"[a-f0-9]{32}", turn):
            return room, turn
        return None

    def close(self):
        self.worker.close()
        if self.learning_runtime is not self.worker:
            self.learning_runtime.close()

    def warmup(self):
        if self.learning_runtime is not self.worker:
            try:
                self.learning_runtime.warmup(lambda: not self.app._quitting)
            except (ValueError, OSError):
                # Interactive turns report startup failures and can try the service again.
                pass

    def ask(self, connection, context, *, office=False, **callbacks):
        runtime = self.worker if office or context.get("research") else self.learning_runtime
        return runtime.ask(connection, context, **callbacks)

    def _stage(self, k, label):
        self.activity[k] = {
            "read_study_context:learning_evidence":"正在核对过往作答",
            "read_study_context:related_materials":"正在对照其他课件",
            "read_study_context:knowledge_network":"正在查找先修知识",
            "read_study_context:previous_page":"正在翻阅前一页",
            "load_skill":"正在调整讲法", "remember_focus":"正在整理学习记录",
            "show_steps":"正在整理分步演示","start_practice":"正在准备练习","contact_homeroom":"正在请 Mentor 协调",
            "ask_subject":"正在请课程 Dot 跟进", "propose_plan":"正在拟定安排",
            "schedule_followup":"正在安排回访"
        }.get(label,"正在组织回复")

    def run(self, op, args):
        key = self._stream_key(args.get("k", "home"), args.get("clientTurn"))
        stream = TurnActivity()
        if key is not None and self.streams.setdefault(key, stream) is not stream:
            raise ValueError("这条消息已在处理中。")
        try:
            return self._run(op, args, stream)
        finally:
            if key is not None:
                self.streams.pop(key, None)

    def _run(self, op, args, stream):
        app = self.app
        school = app._school
        k = args.get("k", "home")
        revision = app._version
        with self.lanes[k], self.limit, ExitStack() as resources:
            with app._lock:
                route = app.model_status()
                if not route["teachers"] or route["revision"] != revision or app._sample or app._quitting:
                    raise ValueError("模型设置已更改，请刷新。")
                connection = app._connection
            now = school.simulated_time or datetime.now()
            turn = dict(op=op, preview=True, requireAI=app.require_ai,
                        clientTurn=args.get("clientTurn"),
                        question=str(args.get("text",args.get("typed","")))[:800])
            if op=="quiz" and args.get("topic"):
                return school.call(op, args, now)
            context = school.call(op, args, now, agent=turn)
            if context=={} and op=="_deliver":
                return None
            if context is LESSON_END:
                # Finish via the same paper-span and stamp checks used in preview.
                # Replaying as a non-agent lesson would teach the final wrapped line again.
                with app._lock:
                    if app._version != revision or app._quitting:
                        raise ValueError("模型设置已更改，本次回复未写入。")
                    try:
                        stream.finish()
                    except TurnStopped:
                        return {"interrupted": True}
                    return school.call(op, args, now, agent=dict(turn, preview=False, boundary=True))
            if context is None:
                if stream.stopped.is_set():
                    return {"interrupted": True}
                return school.call(op, args, now)
            stream.lesson_source = context.pop("lessonSource", None)
            office = None
            if "officeHistory" in context:
                office = resources.enter_context(OfficeWorkspace(school.path.parent / "office-files"))
                office.configure(context, args.get("attachments", []), context.pop("officeHistory", []))
                turn["attachments"] = office.attachments
                context["publicPlan"] = True
            checked_at = 0.0
            valid = True
            validation_lock = threading.Lock()

            def current():
                nonlocal checked_at, valid
                if app._version != revision or app._quitting:
                    return False
                if not turn.get("ontology"):
                    return True
                with validation_lock:
                    if valid and monotonic() - checked_at >= 0.15:
                        valid = school.learning_turn_current(turn["ontology"], now)
                        checked_at = monotonic()
                    return valid

            stream.current = current

            try:
                if app._version != route["revision"] or app._quitting:
                    raise ValueError("模型设置已更改，请刷新。")
                self.activity[k] = "正在处理消息" if op == "chat" else "正在准备讲解"
                question = turn["question"]
                office_request = (office is not None and "readingPage" not in args
                                  and OFFICE_FORMAT.search(question) and OFFICE_ACTION.search(question))
                office_turn = bool(turn.get("officeWork") or args.get("attachments") or office_request)
                # The research helper starts a clean turn before querying public services.
                research = ResearchTools() if context.get("research") or (
                    context.get("searchSkill") and (self.learning_runtime is self.worker or office_turn)) else None
                packet = self.ask(connection, context, office=office_turn,
                                         current=current,
                                         mcp=research.request if research else None,
                                         progress=lambda label: self._stage(k, label.split(":")[0] if label.startswith("load_skill:") else label),
                                         delta=stream.append, event=stream.event, stopped=stream.stopped.is_set)
                turn.update(tools=packet.get("tools",[]),usage=packet.get("usage",{}))
                effects = validate(packet, context["actions"])
                reply = packet["reply"].strip()[:4200]
                if not reply or (reply == "NO_REPLY" and not turn.get("event")):
                    raise ValueError("暂时没能生成回复，请重试。")
                if research and (context.get("research") or packet.get("researchUsed")):
                    turn["research"] = True
                    turn["webSources"] = research.sources
                    turn.pop("shownSources", None)
                    turn.pop("related_sources", None)
                if office:
                    office.prepare(packet.get("officeFiles", []))
                    turn["artifacts"] = office.artifacts
                    turn["officeWork"] = turn.get("officeWork") or packet.get("officeUsed") is True
                turn.update(reply=reply, effects=effects)
            except TurnStopped:
                return {"interrupted": True}
            except ValueError as exc:
                # Keep the original anchor/draft if a lesson could not start. Never fake a reply.
                if op not in ("_deliver", "answer") and not (op == "chat" and turn.get("graded")):
                    raise
                turn.update(reply="", effects={}, failure=str(exc))
            finally:
                self.activity.pop(k,None)
            with app._lock:
                if app._version != route["revision"] or app._quitting:
                    raise ValueError("模型设置已更改，本次回复未写入。")
                try:
                    turn.update(preview=False, timeline=stream.finish())
                except TurnStopped:
                    return {"interrupted": True}
                if office:
                    office.publish()
                result = school.call(op, args, now, agent=turn)
                if office:
                    office.committed = True
                return result

    def tick(self, focused=False):
        app = self.app
        if not app.model_status()["teachers"] or app._sample:
            if app.require_ai:
                return None
            return app._school.call("tick", {"focused":focused})
        if app._school.review:
            taken, notice = self.review(focused)
            if taken:
                return notice
        job = app._school.call("_dispatch", {"focused":focused})
        if job:
            return self.run("_deliver", job)

    def review(self, focused=False):
        app = self.app
        with self.lanes["mentor-review"], self.limit:
            route = app.model_status()
            connection = app._connection
            if not connection or app._quitting or app._resetting:
                return False, None
            ticket = app._school.call("_reviewBegin", {"focused": focused})
            if not ticket:
                return False, None
            tools = ReviewTools(ticket)
            checked_at = 0.0
            valid = True

            def current():
                nonlocal checked_at, valid
                if app._version != route["revision"] or app._quitting or app._resetting:
                    return False
                if valid and monotonic() - checked_at >= 0.15:
                    valid = app._school.learning_review_current(ticket)
                    checked_at = monotonic()
                return valid

            outcome = None
            try:
                self.ask(connection, tools.context(), current=current, mcp=tools.request, stopped=lambda: not current())
                if current() and tools.read:
                    outcome = tools
            except ValueError:
                pass
            notice = app._school.call("_reviewFinish", {"ticket": ticket, "outcome": outcome,
                                                       "focused": focused or app._focused})
            return True, notice
