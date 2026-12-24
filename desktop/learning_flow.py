"""Connect scoped learning facts to the desktop conversation and scheduler."""
import hashlib
import re


# Recognize explicit first-person controls. The model handles ordinary dialogue
# and cannot turn its interpretation into a lasting preference on its own.
_CHANGE = re.compile(r"^\s*(以后都|长期|这次|今天|这一轮)[，,：:\s]*(?:我|就)?(?:只想|想|要|按|改成)\s*(.{2,160})[。！!]?$")
_FINISH = re.compile(r"^\s*(?:这次|今天)(?:就)?(?:学|读|看到|到)(?:到)?这里(?:就够了|结束|为止|吧|就好)?[。！!]?\s*$")
_CORRECTION = re.compile(r"^(?:不是[，,。\s]*)?(?:我)?(?:只是|刚才只是|在)(?:打(?:个)?比方|举(?:个)?例子|类比|说错了|输错了)")


def explicit_intent(question):
    if _FINISH.fullmatch(question):
        return "finish", ""
    match = _CHANGE.fullmatch(question)
    if match:
        return ("course" if match[1] in ("以后都", "长期") else "session"), match[2].rstrip("。！!")
    return None


def clarification(question):
    return bool(_CORRECTION.match(question.strip()))


def clear_inference(room, source=None):
    memory = room.get("bot", {})
    for key in ("history", "note", "exercise"):
        memory.pop(key, None)
    if source and source.get("doc"):
        position = (source["doc"], source.get("page"))
        memory["notes"] = [note for note in memory.get("notes", [])
                           if note.get("kind")=="本人修订" or (note.get("doc"),note.get("page"))!=position]


def discard_followups(state, course):
    state["botInbox"] = [
        job for job in state.get("botInbox", [])
        if not (course in (job["k"], job["from"]) and
                (job.get("ontology") or job.get("noteId") or job["reason"] == "未解卡点"))
    ]


def statement_ref(course, doc, page, version, question, now):
    identity = hashlib.sha256(repr((course, doc, page, question.strip())).encode("utf8")).hexdigest()
    return dict(kind="statement", id=identity, quote=question[:160], doc=doc, page=page,
                version=version, at=now.isoformat(timespec="minutes"))


def outbound(view):
    """The domain holds source links separately from model-visible summaries."""
    return {name: view[name] for name in ("target", "local_evidence", "related_experience",
                                         "unknowns", "active_claims", "learner_corrections", "intent") if name in view}


def mentor_report(gap):
    intent = gap["intent"]
    return {
        "intent": {key: intent[key] for key in ("mode", "deadline", "finished", "finish_condition")},
        "remaining_checks": len(gap["unknowns"]),
        "evidenceKind": gap["evidenceKind"],
    }
