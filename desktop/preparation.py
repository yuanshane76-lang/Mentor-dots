"""A single upload starts one teacher's preparation, independent of the active window."""
from datetime import datetime
import re
import uuid

import course_author as author
from course_builder import Session, edited
from materials import check
from model_settings import ModelRequestError
from preparation_agent import PROMPT, PreparationTools, ValidationError

RUNNING = "正在制定教学计划"
INTERRUPTED = "上次备课被中断，可以用已导入的课件重新备课。"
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
    def __init__(self, school, status, sender, exiting, planner=None):
        self.school=school
        self.status=status
        self.sender=sender
        self.exiting=exiting
        self.planner=planner

    def recover(self, state):
        # A process restart must never replay a paid request.
        for k,c in state["rooms"].items():
            p=c.get("preparation",{})
            if p.get("phase")=="running":
                self.school.call("_prepare",dict(k=k,job=p["id"],phase="failed",reason=INTERRUPTED))

    def run(self, k, room, route):
        job=room["preparation"]
        stage = "整理本次上传的课件"

        def update(**fields):
            if self.exiting():
                raise Interrupted
            result = self.school.call("_prepare", dict(k=k, job=job["id"], **fields))
            if result is False:
                raise Interrupted
            return result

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
            signature = [
                1, job["revision"], route["providerLabel"], route["model"], bool(room.get("exam")),
                [[doc, plan["version"]] for doc, (plan, _) in docs.items()],
            ]
            saved = update(loadCheckpoint=True)
            if (saved.get("signature") != signature or
                    (saved.get("extracted") == len(groups) and not saved.get("nodes"))):
                saved = dict(signature=signature, extracted=0, nodes=[], unverified=[],
                             related=0, relations=[], rejected=0, unreconciled=0, calls=0)
            session.nodes = saved["nodes"]
            rejected_batches = saved["unverified"]
            count = saved["calls"]
            total = len(groups)

            def checked(payload):
                nonlocal count
                check_route()
                count += 1
                update(step="正在" + stage,calls=count)
                answer=send(payload)
                check_route()
                return answer

            def checkpoint(**fields):
                saved.update(fields, calls=count)
                update(checkpoint=saved)

            def step(label):
                nonlocal stage
                stage = label
                update(step="正在" + stage, calls=count)

            def review_materials(limit):
                first = saved["extracted"]
                for index in range(first, min(total, first + limit)):
                    group = groups[index]
                    doc = group[0]["doc"]
                    step(f"梳理知识点 · 第 {index+1}/{total} 批")
                    target = objective(docs[doc][0], bool(room.get("exam")))
                    try:
                        rows = author.extract(group, route["model"], checked, target)
                    except author.BatchOutputError:
                        rejected_batches.append((doc, group[0]["page"], group[-1]["page"]))
                    else:
                        session.nodes.extend(rows)
                        check(len(session.nodes) <= author.MAX_NODES, "候选过多。")
                    checkpoint(extracted=index+1)
                return dict(已核对批数=saved["extracted"], 总批数=total,
                            知识点数=len(session.nodes), 需回看原文批数=len(rejected_batches))

            wiki = None
            profile = None
            draft = None

            def build_graph():
                nonlocal wiki
                if saved["extracted"] != total:
                    raise ValidationError("正文还有未核对的批次，请先用 review_materials 继续。")
                if not session.nodes:
                    raise ValidationError("没有可核对的知识点。请学生检查原课件正文，再发起备课。")
                if wiki is None:
                    batches = author.global_preview(session.nodes)
                    for index in range(saved["related"], len(batches)):
                        step(f"核对知识点关联 · 第 {index+1}/{len(batches)} 组")
                        try:
                            rows, rejected = author.relation_batch(session.nodes, batches[index], route["model"], checked)
                        except author.BatchOutputError as error:
                            def repair(payload):
                                system, *messages = payload["messages"]
                                prompt = system["content"] + "\\n重新核对输出。上次校验提示：" + str(error)
                                return checked(dict(payload, messages=[dict(system, content=prompt), *messages]))
                            try:
                                rows, rejected = author.relation_batch(session.nodes, batches[index], route["model"], repair)
                            except author.BatchOutputError:
                                rows, rejected = [], 0
                                saved["unreconciled"] += 1
                        saved["relations"].extend(rows)
                        checkpoint(related=index+1, rejected=saved["rejected"] + rejected)
                    graph = author.assemble(session.nodes, saved["relations"], saved["rejected"])
                    if saved["unreconciled"]:
                        graph["warnings"].append("部分知识点的关联未能核对，已保留通过核验的知识点。")
                    for doc, start, end in rejected_batches:
                        pages = str(start) if start == end else f"{start}–{end}"
                        graph["warnings"].append(f"{docs[doc][0]['name']} · 第 {pages} 页有部分内容未纳入知识网络。")
                    session.calls = count
                    session.finish(graph)
                    wiki = edited(session.draft,{})
                return dict(知识点=len(wiki["nodes"]), 有据先修关系=len(wiki["edges"]),
                            待查原页批数=len(rejected_batches),
                            首批知识点=[node["label"] for node in wiki["nodes"][:5]])

            def build_profile():
                nonlocal profile
                if wiki is None:
                    raise ValidationError("请先整理知识网络。")
                step("整理学习画像")
                profile = update(graph=wiki, preview="profile")
                return profile

            def draft_plan():
                nonlocal draft
                if profile is None:
                    raise ValidationError("请先调用 build_learning_profile 核对已有学习证据。")
                step("制定学习计划")
                draft = update(graph=wiki, preview="plan")
                return draft

            reply = ""
            if self.planner:
                tools = PreparationTools(dict(review_materials=review_materials, build_knowledge_graph=build_graph,
                                              build_learning_profile=build_profile, draft_learning_plan=draft_plan))
                context = dict(kind="preparation", session=f"{k}/preparation/{job['id']}", history=[], prompt=PROMPT,
                               lesson=dict(本轮任务="为新提交的材料备课", 课件份数=len(docs),
                                           已核对批数=saved["extracted"], 总批数=total,
                                           学习目标=list(dict.fromkeys(objective(plan,bool(room.get("exam"))) for plan,_ in docs.values()))))
                try:
                    packet = self.planner(route, context, tools.request)
                except ValueError:
                    if draft is None:
                        raise
                    # The tool already produced a verified draft. A failure
                    # to write the closing message must not discard it.
                    packet = {}
                if draft is None:
                    if saved["extracted"] == total and not session.nodes:
                        raise ValidationError("没有提取到可核对的知识点，请检查课件正文后重试。")
                    raise ValidationError("老师尚未完成备课工具流程，可以从核验进度继续。")
                reply = packet.get("reply", "").strip()[:650]
                count += packet.get("calls", 0)
                wiki["calls"] = count
            else:
                review_materials(total)
                build_graph()
                build_profile()
                draft_plan()
            step("保存知识网络与课表草案")
            check_route()
            update(phase="ready", graph=wiki, invite=bool(route.get("teachers")) and not self.planner,
                   unverified=rejected_batches, summary=reply)
        except Interrupted:
            return
        except Exception as exc:
            # Only known diagnostics can reach the conversation.
            if self.status()["revision"] != route["revision"]:
                reason = "模型设置已变化，请确认当前模型后重试。"
            elif isinstance(exc, (ModelRequestError, ValidationError)):
                reason = str(exc)
            elif isinstance(exc, author.BatchOutputError):
                reason = "模型返回的知识网络未通过核验，请重试。"
            else:
                reason = f"{stage}时遇到问题，可以从已核验的进度重试。"
            try:
                update(phase="failed", reason=reason)
            except Interrupted:
                pass
