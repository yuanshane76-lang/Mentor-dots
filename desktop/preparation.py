"""A single upload starts one teacher's preparation, independent of the active window."""
from datetime import datetime
import re
import uuid

import course_author as author
from course_builder import Session, edited
from materials import check
from model_settings import ModelRequestError

RUNNING = "正在制定教学计划"
INTERRUPTED = "上次备课被中断，可以用已导入的课件重新备课。"
FAILED = "AI 备课未完成，请重试。"
STOPPED = "备课已停止，可以用已导入的课件重新备课。"


# Older automatic plans saved the ranges as warning text in the course Wiki.
_LEGACY_COVERAGE = re.compile(r"^\d+ 批结果未通过核验，相关原页仍可阅读。$")
_LEGACY_RANGE = re.compile(r"^(.+) · 第 (\d+)–(\d+) 页所在批次的结果未通过验证。$")


def legacy_coverage(prep):
    return prep["phase"] == "ready" and bool(_LEGACY_COVERAGE.fullmatch(prep.get("reason", "")))


def coverage(prep, docs, warnings=()):
    sources = prep.get("unverified")
    if sources is None:
        ids_by_name = {docs[doc]["name"]: doc for doc in prep["added"] if doc in docs}
        sources = []
        for warning in warnings:
            match = _LEGACY_RANGE.fullmatch(warning)
            if match and match[1] in ids_by_name:
                sources.append((ids_by_name[match[1]], int(match[2]), int(match[3])))

    by_doc = {}
    for doc, first, last in sources:
        if doc in docs and 1 <= first <= last <= docs[doc]["count"]:
            by_doc.setdefault(doc, []).append((first, last))

    result = []
    for doc, source_ranges in by_doc.items():
        ranges = []
        for first, last in sorted(source_ranges):
            if ranges and first <= ranges[-1][1] + 1:
                ranges[-1][1] = max(ranges[-1][1], last)
            else:
                ranges.append([first, last])
        result.append(dict(doc=doc, ranges=ranges))
    return result


def apply_exam(room, args):
    if "exam" not in args:
        return
    exam = args["exam"]
    check(isinstance(exam,str), "请检查考试时间。")
    if exam:
        check(len(exam)==16 and datetime.strptime(exam,"%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M")==exam,
              "请检查考试时间。")
        check(not room["due"] or room["due"]<=exam[:10], "考试时间不能早于已设置的首轮完成日期。")
    room["exam"] = exam


def begin(room, added, docs, version, args):
    check(added and not room["archive"],"请在未归档的课程中添加新材料。")
    notes=args.get("notes") or []
    check(isinstance(notes,list),"导入说明格式有误。")
    p=room["preparation"]=dict(
        id=uuid.uuid4().hex, phase="running", step=RUNNING, added=added, version=version,
        revision=room.get("outline",{}).get("revision"), cloud=args.get("cloud") is True,
        requireAI=args.get("requireAI") is True,
        pages=sum(docs[i]["count"] for i in added),
        notes=[line[:280] for line in notes[:50] if isinstance(line,str)],
    )
    return p


def status_text(room, text):
    prep=room["preparation"]
    for msg in reversed(room["messages"]):
        if msg.get("preparation")==prep["id"]:
            msg["text"]=text
            return


def discard(room):
    if "preparation" in room:
        if room["preparation"]["phase"]=="running":
            status_text(room,"课程有变动，已停止之前的备课。")
        room.pop("preparation")


def current(room, job):
    p=room.get("preparation",{})
    return (bool(job) and p.get("id")==job and p["phase"]=="running" and not room["archive"]
            and all(i in room["ids"] for i in p["added"])
            and p["revision"]==room.get("outline",{}).get("revision"))


def objective(plan, has_exam):
    preset={
        "overview":"速览论文。抓住研究问题、方法、结论和局限，能复述即可，不展开逐式推导。",
        "exam":"考前自测。按考点设计可以独立完成的辨析、计算或应用目标。",
        "points":"逐点学习。按原页依次梳理基础概念、适用条件和能独立完成的操作。",
    }
    target=preset.get(plan.get("goal"),"按课件原文组织可独立练习的知识点。")
    return target+(" 优先能检验是否会做的题型与易错条件。" if has_exam else "")


class Interrupted(Exception):
    pass


class Teacher:
    """Only rows selected in this upload can leave the computer. No session-wide grants."""
    def __init__(self, school, status, sender, exiting):
        self.school=school
        self.status=status
        self.sender=sender
        self.exiting=exiting

    def recover(self, state):
        # A process restart must never replay a paid request.
        for k,c in state["rooms"].items():
            p=c.get("preparation",{})
            if p.get("phase")=="running":
                self.school.call("_prepare",dict(k=k,job=p["id"],phase="failed",reason=INTERRUPTED))

    def run(self, k, room, route):
        job=room["preparation"]
        def update(**fields):
            if self.exiting():
                raise Interrupted
            if not self.school.call("_prepare",dict(k=k,job=job["id"],**fields)):
                raise Interrupted

        def check_route():
            if self.status()["revision"]!=route["revision"]:
                raise ValueError("模型设置已更改。")

        try:
            update(step="正在整理本次上传的课件")
            check_route()
            docs={doc:(self.school.lib.get(doc),self.school.pages(doc)) for doc in job["added"]}
            groups=author.segments(docs.values())
            if not groups:
                update(phase="failed",reason="课件中没有可用的正文，可在课件中核对图片页。")
                return
            send=self.sender(route["revision"])
            session=Session(k,job["revision"],route,docs,
                            [dict(id=i,name=plan["name"]) for i,(plan,_) in docs.items()])
            total=len(groups)
            count=0
            rejected_batches = []

            def checked(payload):
                nonlocal count
                # Validate before *each* send, including review and global integration.
                count+=1
                check_route()
                update(step=stage,calls=count)
                answer=send(payload)
                check_route()
                return answer

            for i,group in enumerate(groups,1):
                doc=group[0]["doc"]
                stage=f"正在梳理知识点 · 第 {i}/{total} 批"
                target=objective(docs[doc][0],bool(room.get("exam")))
                try:
                    rows = author.extract(group, route["model"], checked, target)
                except author.BatchOutputError:
                    rejected_batches.append((doc, group[0]["page"], group[-1]["page"]))
                    continue
                session.nodes.extend(rows)
                check(len(session.nodes)<=author.MAX_NODES,"候选过多。")
            if not session.nodes:
                update(phase="failed", reason="模型未提取到可核对的知识点，请核对课件后重试。")
                return
            stage="正在核对跨讲概念与先修顺序"
            graph=author.combine(session.nodes,route["model"],checked)
            for doc, start, end in rejected_batches:
                pages = str(start) if start == end else f"{start}–{end}"
                graph["warnings"].append(f"{docs[doc][0]['name']} · 第 {pages} 页有部分内容未纳入知识网络。")
            session.calls=count
            session.finish(graph)
            # Inferred order is advisory. Automatically use only evidenced prerequisites.
            wiki=edited(session.draft,{})
            update(step="正在结合考试时间和空档排课" if room["exam"] else "正在按可用时间排课")
            check_route()
            update(phase="ready", graph=wiki, invite=bool(route.get("teachers")),
                   unverified=rejected_batches)
        except Interrupted:
            return
        except Exception as exc:
            # Only known diagnostics can reach the conversation.
            if self.status()["revision"] != route["revision"]:
                reason = "模型设置已变化，请确认当前模型后重试。"
            elif isinstance(exc, ModelRequestError):
                reason = str(exc)
            elif isinstance(exc, author.BatchOutputError):
                reason = "模型返回的知识网络未通过核验，请重试。"
            else:
                reason = FAILED
            try:
                update(phase="failed", reason=reason)
            except Interrupted:
                pass
