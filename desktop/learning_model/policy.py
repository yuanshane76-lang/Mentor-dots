"""Host-side evidence checks and user intent interpretation."""
from datetime import datetime, timedelta
import re

from .contracts import Observation
from .mapping import CAPABILITIES

PASS = "独立通过"
ASSISTED = "辅助完成"
RECHECK = "需复测"
EVIDENCE_STATES = (PASS, ASSISTED, RECHECK)
READ = "能用自己的话说明材料要解决的问题、核心做法和局限。"
INTERVIEW = "能面向业务听众说明原理、收益、取舍及需要怎样验证。"
REPRODUCE = "能实现关键步骤，并用可复现的结果检查实现。"
EXAM = "能在一道没见过的题中独立应用，并说明依据。"
FOLLOW = "能完成你写下的任务，并说清还有哪些地方需要验证。"
PRESETS = {
    "overview": {
        "label": "快速读懂",
        "strategy": "先抓住材料的问题、核心做法和主要结论。遇到公式时先说明用途。",
        "finish_condition": READ,
    },
    "points": {
        "label": "逐点学会",
        "strategy": "从当前知识点出发，按需要补先修内容，用例子讲解，再换一道题验证。",
        "finish_condition": "能自己解释知识点、说出适用条件，并在新情境里用上它。",
    },
    "exam": {
        "label": "考前复习",
        "strategy": "结合考试范围、剩余时间和作答记录，优先复习薄弱点，再做复测。",
        "finish_condition": EXAM,
    },
}
INTENT_MODES = {"session", "course", "default", "restore", "finish", "resume"}


def goal_preset(selection, material):
    if selection == "auto":
        selection = material.get("goal", "")
    return selection if selection in PRESETS else ""


def goal_text(preset, detail):
    label = PRESETS[preset]["label"] if preset in PRESETS else ""
    return " · ".join(part for part in (label, detail) if part)


def active_source(room, docs, doc, page=None):
    if not room or room.get("archive") or doc not in room.get("ids", ()) or doc in room.get("excluded", ()):
        return False
    material = docs.get(doc)
    if material is None or material.get("paused"):
        return False
    return page is None or (type(page) is int and 1 <= page <= material.get("count", 0)
                            and page not in material.get("unreadablePages", ()))


def checked_observation(course, proof, bank, events, sequence):
    if any(proof.get(flag) for flag in ("legacy", "special", "detached")) or proof.get("scope") != "application":
        return None
    event = events.get(proof.get("id"))
    question = proof.get("question")
    if not event or event.get("question") != question or event.get("op") not in ("attempt", "grade"):
        return None
    item = bank.get(question, {})
    topic = item.get("topic")
    cap = CAPABILITIES.get(topic)
    if not cap or not cap.rubric or item.get("detached") or item.get("ref", {}).get("doc") != proof.get("doc"):
        return None
    if item["ref"].get("page") != proof.get("page") or item.get("name") != proof.get("concept"):
        return None
    status = proof.get("status")
    if status not in EVIDENCE_STATES:
        return None
    if status == PASS and (proof.get("stage") != 0 or proof.get("helped") is not False
                           or proof.get("reasonCorrect") is False or event.get("correct") is False):
        return None
    return Observation(course, proof["id"], question, topic, cap.rubric, proof["doc"], proof["page"],
                       sequence, proof.get("at", ""), status, bool(proof.get("helped")))


def recent_enough(happened, now):
    try:
        return timedelta(0) <= (now or datetime.now()) - datetime.fromisoformat(happened) <= timedelta(days=90)
    except (TypeError, ValueError):
        return False


def finish_condition(text):
    if re.search(r"面试|interview", text, re.I):
        return INTERVIEW
    if re.search(r"复现|实现|replicat", text, re.I):
        return REPRODUCE
    if re.search(r"复习|备考|考试|exam", text, re.I):
        return EXAM
    if re.search(r"速览|阅读|了解|读懂|overview", text, re.I):
        return READ
    return FOLLOW
