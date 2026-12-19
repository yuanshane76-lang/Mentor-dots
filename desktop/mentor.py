"""MentorSkill local event ledger. Python 3.10+, standard library only."""
import argparse
import json
import math
import sqlite3
import sys
import time
from pathlib import Path

from drills import BY_ERROR, TOPICS, build_v1, diagnose

RETEST = {**BY_ERROR, **{"recheck:"+t: t for t in TOPICS}}
DAY = 86400
FIELDS = {
    "lesson": "position", "understood": "", "ask": "question text kind",
    "attempt": "question answer correct", "hint": "question",
    "reveal": "question", "defer": "question", "retry": "question",
    "drill": "question topic", "grade": "question answer",
    "practice": "question", "preference": "text", "goal": "text",
}
HINTS = ["独立作答", "指出首个偏差，等学生重试", "提醒相关概念",
         "换数字示范局部步骤", "只给当前步骤结论", "完整解答已展示"]


def require(test, message):
    if not test:
        raise ValueError(message)


def validate(e):
    require(isinstance(e, dict), "event must be an object")
    op = e.get("op")
    require(isinstance(op, str) and op in FIELDS, "unknown op")
    fields = {"id", "op", "concept", *FIELDS[op].split()}
    optional = {"target"} if op == "ask" else {"error"} if op == "attempt" else set()
    require(fields <= e.keys() <= fields | optional, f"required fields: {sorted(fields)}")
    for k, v in e.items():
        if k == "correct":
            require(type(v) is bool, "correct must be boolean")
        else:
            require(isinstance(v, str) and v.strip() and v == v.strip(), f"invalid {k}")
    if op == "drill":
        require(e["topic"] in TOPICS or e["topic"] == "auto", "unsupported drill topic")
    if op == "attempt":
        require(("error" in e) != e["correct"], "supply error only for incorrect answers")
    if op == "ask":
        require(e["kind"] in ("basic", "transfer", "review"), "invalid kind")


def variant(index):
    # A convex quadratic with two distinct negative probes. Alternate the branch.
    b = 5 + index
    center = b * (0.4 if index % 2 == 0 else 0.6)
    offset = b*b + 3
    def f(x):
        return (x-center)**2-offset
    left, right = f(0.382*b), f(0.618*b)
    require(max(left, right) < 0 and not math.isclose(left, right), "invalid variant")
    linear = 2*center
    const = center**2-offset
    return (f"自编练习：用 0.618 法求 f(x)=x²−{linear:.1f}x{const:+.2f} 在 [0,{b}] 的最小值。"
            "取 α=0.618，停止条件 L≤0.04。先做第一轮，写出两个试探点、函数值、保留区间及理由。")


def fresh(course):
    return dict(course=course, position="", goal="", preference="", concepts={},
                questions={}, active=None, last_concept=None)


def review_after(m):
    """Earliest valid delayed check, independent of a short remedial task."""
    if m.get("level", 0) < 4:
        return None
    if "review_after" in m:
        return m["review_after"]
    # Old desktop profiles have only a due date and latest attempt. A
    # just-revealed solution can make that due date much too early.
    if "tested" in m:
        return max(m.get("due") or 0, m["tested"] + DAY)
    return None  # Missing evidence must not certify a delayed pass.


def can_review(m, created, now):
    eligible = review_after(m)
    return eligible is not None and eligible <= created <= now


def retain_spacing(m, now):
    # An explanation or coached answer calls for another full gap, even
    # if the user opens a different question or restarts the desktop app.
    if m["level"] >= 4:
        m["review_after"] = max(review_after(m) or 0, now + DAY)


def apply(s, e, now):
    validate(e)
    op, c = e["op"], e["concept"]
    if op in ("preference", "goal"):
        s[op] = e["text"]
        return
    m = s["concepts"].setdefault(c, dict(level=0, self_report=False,
        errors=[], due=None, evidence=None))
    questions = s["questions"]
    key = e.get("question")
    s["last_concept"] = c
    if op == "understood":
        m["self_report"] = True
        return
    if op == "lesson":
        s["active"] = None
        s["position"] = e["position"]
        m["level"] = max(1, m["level"])
        return
    if op == "drill":
        require(key not in questions, "question ID already used")
        topic = e["topic"]
        if topic == "auto":
            candidates = [RETEST[x] for x in m["errors"] if x in RETEST]
            require(candidates, "no supported unresolved error")
            topic = candidates[0]
        require(m.get("topic", topic) == topic, "use a separate concept for a different topic")
        m["topic"] = topic
        # A component drill cannot certify the surrounding free-response exercise.
        linked = "recheck:"+topic if "recheck:"+topic in m["errors"] else None
        i = sum(q.get("spec", {}).get("topic") == topic for q in questions.values())
        seen = {q["text"] for q in questions.values()}
        while True:
            text = build_v1(topic, i)[0]
            if text not in seen:
                break
            i += 1
        kind = "basic"

        questions[key] = dict(concept=c, text=text, kind=kind, target=linked,
                              spec=dict(version=1, topic=topic, index=i),
                              generated=True, hint=0, attempts=0, status="open", created=now)
        s["active"] = key
        return
    if op in ("ask", "practice"):
        require(key not in questions, "question ID already used")
        if op == "practice":
            require("sign_comparison" in m["errors"], "no pending sign_comparison")
            e = dict(e, kind="transfer", target="sign_comparison",
                     text=variant(sum(q["generated"] for q in questions.values())))
        require(all(q["text"] != e["text"] for q in questions.values()),
                "reuse the original question ID with retry")
        target = e.get("target")
        if target:
            require(target in m["errors"], "unknown target")
        questions[key] = dict(concept=c, text=e["text"], kind=e["kind"], target=target,
                              generated=op == "practice", hint=0, attempts=0,
                              status="open", created=now)
        s["active"] = key
        return
    q = questions.get(key)
    require(q and q["concept"] == c and q["status"] == "open", "no matching open question")
    if op == "retry":
        s["active"] = key
        return
    require(key == s["active"], "retry the question before acting on it")
    if op == "grade":
        require("spec" in q, "grade requires a numeric drill")
        diagnosis = diagnose(q["spec"], e["answer"])
        q["diagnosis"] = diagnosis
        # Track the skill to retest. A numerical match alone cannot prove a misconception.
        e = dict(e, correct=diagnosis["correct"])
        if not e["correct"]:
            e["error"] = q["target"] or "recheck:"+q["spec"]["topic"]
        op = "attempt"
    elif op == "attempt":
        require("spec" not in q, "numeric drills must use grade")
    if op == "defer":
        s["active"] = None
    elif op == "hint":
        require(q["hint"] < 4, "await retry or explicit request for full solution")
        q["hint"] += 1
        retain_spacing(m, now)
    elif op == "reveal":
        retain_spacing(m, now)
        q.update(hint=5, status="shown")
        s["active"] = None
        m["level"] = max(1, m["level"])
        if "spec" in q:
            pending = "recheck:"+q["spec"]["topic"]
            if pending not in m["errors"]:
                m["errors"].append(pending)
            m["due"] = now
    elif op == "attempt":
        independent = q["attempts"] == 0 and q["hint"] == 0
        q["attempts"] += 1
        q["last_answer"] = e["answer"]
        if not e["correct"]:
            q.setdefault("mistakes", []).append(e["error"])
            if e["error"] not in m["errors"]:
                m["errors"].append(e["error"])
            q["hint"] = min(4, q["hint"]+1)
            m.update(level=1, due=now, evidence=e["id"])
            return
        q["status"] = "independent" if independent else "assisted"
        s["active"] = None
        if not independent:
            retain_spacing(m, now)
            if m["level"] < 3:
                m.update(level=2, evidence=e["id"], due=now)
                if "spec" in q:
                    pending = "recheck:"+q["spec"]["topic"]
                    if pending not in m["errors"]:
                        m["errors"].append(pending)
            return
        linked = q["target"]
        if linked in m["errors"]:
            m["errors"].remove(linked)
            for previous in questions.values():
                if (previous["concept"] == c and previous["status"] == "open"
                        and linked in previous.get("mistakes", [])):
                    previous["status"] = "superseded"
        if m["errors"]:
            return
        level = m["level"]
        delayed = q["kind"] == "review" and can_review(m, q["created"], now)
        if delayed:
            level = 5
        elif q["kind"] == "transfer" and level >= 3:
            level = max(level, 4)
        else:
            level = max(level, 3)
        # Only a fresh spaced pass earns a new seven-day interval.
        # Same-day practice should neither accelerate nor renew that reward.
        next_check = max(review_after(m) or 0, now + (7 if delayed else 1) * DAY)
        m.update(level=level, evidence=e["id"], due=next_check, review_after=next_check)


def summary(s, now):
    active = s["active"]
    pending = [k for k, q in s["questions"].items() if q["status"] == "open"]
    s["pending"] = pending
    s["review"] = [c for c, m in s["concepts"].items()
                   if m["due"] is not None and m["due"] <= now]
    s["next"] = "按课件继续；保留未完成练习"
    s["phase"] = "review" if s["review"] else "lesson"
    if active:
        q = s["questions"][active]
        s["next"] = f'{active} · {q["text"]} · {HINTS[q["hint"]]}'
        s["phase"] = "retry" if q["attempts"] else ("hinted" if q["hint"] else "practice")
        if q["hint"] == 1 and q.get("diagnosis", {}).get("prompt"):
            s["next"] = q["diagnosis"]["prompt"]
    elif s["review"]:
        s["next"] = "可先复练或继续课程：" + "、".join(s["review"])
    s["suggestions"] = [
        {"concept": c, "topic": RETEST[error], "reason": "待独立验证" if error.startswith("recheck:") else "辅助练习，仍需原场景验证"}
        for c, m in s["concepts"].items() for error in m["errors"]
        if error in RETEST
    ]
    return s


def ledger(path, course, event=None, history=False, now=None):
    require(course and course.strip() == course, "invalid course")
    path = Path(path)
    if event is not None:
        validate(event)
        path.parent.mkdir(parents=True, exist_ok=True)
    elif not path.exists():
        return [] if history else summary(fresh(course), time.time())
    db = sqlite3.connect(path)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE" if event is not None else "BEGIN")
            if event is not None:
                db.execute("""CREATE TABLE IF NOT EXISTS events
                    (course TEXT, id TEXT, stamp REAL, body TEXT, UNIQUE(course,id))""")
            now = time.time() if now is None else now
            s = fresh(course)
            rows = []
            seen = False
            for stamp, body in db.execute(
                    "SELECT stamp,body FROM events WHERE course=? ORDER BY rowid", (course,)):
                old = json.loads(body)
                if history:
                    rows.append(dict(at=stamp, event=old))
                apply(s, old, stamp)
                if event and old["id"] == event["id"]:
                    require(event == old, "event ID collision")
                    seen = True
            if event and not seen:
                apply(s, event, now)
                db.execute("INSERT INTO events VALUES (?,?,?,?)",
                           (course, event["id"], now, json.dumps(event, ensure_ascii=False)))
            return rows if history else summary(s, now)
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["record", "resume", "history"])
    parser.add_argument("course")
    parser.add_argument("--db", default="memories/mentor.sqlite3")
    args = parser.parse_args()
    try:
        e = json.load(sys.stdin) if args.action == "record" else None
        if args.action == "record":
            validate(e)
        result = ledger(args.db, args.course, e, args.action == "history")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, sqlite3.Error) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
