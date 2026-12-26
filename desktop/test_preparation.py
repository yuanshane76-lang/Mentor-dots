"""One-action enrollment and asynchronous plan production, using private test profiles."""
import base64
from contextlib import closing
from datetime import datetime
from functools import partial
import json
from pathlib import Path
import sqlite3
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import patch

import app
from builder_fixture import LESSONS, respond
from desktop import Desktop
from model_settings import ModelRequestError, ModelSettings
from sample_course import deck


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(app,"ModelSettings",partial(ModelSettings,environ={"DSKEY":"fixture-auto-prep"})))
        self.net=self.enterContext(patch("socket.create_connection",side_effect=AssertionError("network disabled")))
        self.llm=self.enterContext(patch("app.infer",side_effect=lambda connection,payload:respond(payload)))
        self.api=Desktop(self.tmp,local_testing=True)
        self.api._school.simulated_time=datetime(2028,1,4,12)
        self.docs=[self.add(name,slides) for name,slides in LESSONS]
        self.scheduled=[]
        self.enterContext(patch("desktop.spawn",side_effect=lambda f,*a:self.scheduled.append((f,a))))

    def tearDown(self):
        self.net.assert_not_called()

    def add(self,name,slides):
        self.api._library.chunk(base64.b64encode(deck(slides)),True)
        return self.api._library.ingest(name+".pptx",dict(goal="points",minutes=45,start="2028-01-04"))["id"]

    def call(self,op="get",**data):
        result=self.api.desk(op,data)
        self.assertNotIn("error",result, result.get("error"))
        return result

    def enroll(self,**changes):
        args=dict(name="概率",ids=self.docs,quick=True,cloud=True,modelRevision=self.api.model_status()["revision"])
        state=self.call("enroll",**{**args,**changes})
        self.k=state["selected"]
        return state["rooms"][self.k]

    def finish(self):
        worker,args=self.scheduled.pop(0)
        worker(*args)
        return self.call(k=self.k)

    def test_first_invitation_uses_first_substantive_point_once(self):
        self.enroll()
        room=self.finish()["rooms"][self.k]
        self.assertTrue(room["opening"])
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="从一个小问题开始吧。")) as worker:
            self.api._bots.tick()
            self.api._bots.tick()
            self.assertEqual(worker.call_count,1)
            ctx=worker.call_args.args[1]["lesson"]
            self.assertEqual(ctx["后台事件"]["开场小点"],room["opening"]["line"])
            current=self.call(k=self.k)["rooms"][self.k]
            self.assertFalse(current["position"])
            self.assertFalse(current["proof"])
            self.assertTrue(current["opening"])

    def test_no_invite_after_person_started_first_lesson(self):
        self.enroll()
        room=self.finish()["rooms"][self.k]
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="来上课。")) as worker:
            self.call("startPrepared",k=self.k,uid=room["opening"]["uid"])
            self.api._bots.tick()
            self.assertEqual(worker.call_count,1)

    def test_single_upload_no_prompts_current_teacher_and_optional_exam(self):
        room=self.enroll(exam="2028-01-16T09:00",notes=["损坏文件 · 解析失败"])
        self.assertEqual(room["preparation"]["phase"],"running")
        self.assertEqual(room["exam"],"2028-01-16T09:00")
        self.assertEqual(len(room["messages"]),1)
        self.llm.assert_not_called()
        state=self.finish()
        room=state["rooms"][self.k]
        self.assertEqual(room["preparation"]["phase"],"ready")
        self.assertEqual(room["preparation"]["notes"],["损坏文件 · 解析失败"])
        self.assertEqual(room["outline"]["mode"],"wiki")
        self.assertEqual(len(room["messages"]),1)
        self.assertEqual(room["messages"][0]["text"], "学习计划已生成")
        self.assertTrue(state["proposal"]["plan"])
        self.assertTrue(all(x["k"]==self.k and x.get("goal") for x in state["proposal"]["plan"]))
        self.assertEqual(state["plan"],[])
        self.assertEqual(room["proof"],[])
        self.assertEqual(self.llm.call_count,6)
        for event in self.llm.call_args_list:
            content=event.args[1]["messages"][-1]["content"]
            self.assertNotIn("2028-",content)
            self.assertNotIn(".pptx",content)
            self.assertNotIn("fixture-",content)
            self.assertNotIn("解析失败",content)
        self.assertIn("error",self.api.desk("_prepare",dict(k=self.k,job=room["preparation"]["id"])))
        self.assertIn("error",self.api.desk("retryPreparation",dict(k=self.k,job=room["preparation"]["id"],
                                                             modelRevision=state["modelRevision"])) )

    def test_local_mode_missing_exam_and_stale_provider_never_send(self):
        a=self.enroll(ids=self.docs[:1],cloud=False)
        self.assertEqual((a["exam"],a["preparation"]["phase"]),("","local"))
        b=self.enroll(ids=self.docs[1:],modelRevision="stale",name="统计")
        self.assertEqual(b["preparation"]["phase"],"local")
        self.assertTrue(self.call()["proposal"]["plan"])
        self.assertFalse(self.scheduled)
        self.llm.assert_not_called()

    def test_cloud_failure_falls_back_then_explicit_retry(self):
        room=self.enroll()
        self.llm.side_effect=ValueError("remote-error-private")
        state=self.finish()
        self.assertNotIn("remote-error-private",str(state))
        self.assertTrue(state["proposal"]["plan"])
        self.assertEqual(state["rooms"][self.k]["preparation"]["phase"],"failed")
        self.llm.side_effect=lambda conn,payload:respond(payload)
        self.call("retryPreparation",k=self.k,job=room["preparation"]["id"],modelRevision=state["modelRevision"])
        self.assertEqual(self.finish()["rooms"][self.k]["preparation"]["phase"],"ready")

    def test_production_reopens_legacy_course_without_its_unconfirmed_local_plan(self):
        room = self.enroll(cloud=False)
        before = self.call(k=self.k)
        self.assertEqual(room["preparation"]["phase"], "local")
        self.assertTrue(before["proposal"]["plan"])
        reopened = Desktop(self.tmp)
        state = reopened.desk("get", dict(k=self.k))
        self.assertIsNone(state["proposal"])
        self.assertIsNone(state["rooms"][self.k]["opening"])
        self.assertEqual(state["rooms"][self.k]["ids"], self.docs)

    def test_production_rejects_local_enrollment_and_failed_preparation_has_no_plan(self):
        self.api.require_ai = self.api._school.ai_only = True
        route = self.api.model_status()
        args = dict(name="概率", ids=self.docs, quick=True, modelRevision=route["revision"])
        self.assertIn("error", self.api.desk("enroll", dict(args, cloud=False)))
        self.assertIn("error", self.api.desk("enroll", dict(args, modelRevision="stale")))
        self.assertEqual(list(self.call()["rooms"]), ["home"])
        self.enroll()
        self.llm.side_effect=ModelRequestError("连接模型服务失败或超时。")
        state=self.finish()
        room=state["rooms"][self.k]
        self.assertEqual(room["preparation"]["phase"],"failed")
        self.assertFalse(room["opening"])
        self.assertIsNone(state["proposal"])
        self.assertEqual(room["ids"],self.docs)

    def test_automatic_repair_only_repeats_the_invalid_stage(self):
        self.enroll()
        stages = []
        def send(connection, payload):
            stage = json.loads(payload["messages"][-1]["content"])["stage"]
            stages.append(stage)
            if stages.count(stage) == 1 and stage == "extract_review":
                return '{"accept":[false]}'
            return respond(payload)
        self.llm.side_effect = send
        prep = self.finish()["rooms"][self.k]["preparation"]
        self.assertEqual(prep["phase"], "ready")
        self.assertNotIn("coverage", prep)
        self.assertEqual(stages[:4], ["extract", "extract_review", "extract_review", "extract"])
        self.assertIn("无效序号", self.llm.call_args_list[2].args[1]["messages"][0]["content"])

    def test_invalid_first_batch_keeps_later_grounded_material(self):
        self.enroll()
        def send(connection, payload):
            if self.llm.call_count <= 2:
                return json.dumps({"nodes": [{"label": "not grounded"}]})
            return respond(payload)

        self.llm.side_effect = send
        state = self.finish()
        room = state["rooms"][self.k]
        self.assertEqual(room["preparation"]["phase"], "ready")
        self.assertEqual(room["preparation"]["reason"], "")
        self.assertIn("原文依据", self.llm.call_args_list[1].args[1]["messages"][0]["content"])
        self.assertEqual(room["preparation"]["coverage"], [{"doc": self.docs[0], "ranges": [[1, 2]],
                                                         "reason": "知识点与所标的原文对不上"}])
        self.assertGreater(room["outline"]["topics"], 0)

    def test_legacy_ready_card_projects_its_summary_without_rewriting_history(self):
        self.enroll()
        self.finish()
        summary = (
            "备课完成，课表草案已生成，等你确认。\n\n"
            "**草案概览**：先学条件概率，再看贝叶斯定理。\n\n"
            "**仍需核对的两处**：\n"
            "1. 有 1 批（页）原文在回看后仍未核对清楚，需要你确认该页的表述。\n"
            "2. 先修依据不明确，因此课表只按主题顺序排列。\n\n"
            "先用自己的话说明已知条件如何改变分母。\n\n"
            "课表草案还需你确认后才会执行。"
        )
        unverified = [[self.docs[0], 1, 2]]
        with closing(sqlite3.connect(self.api._school.path)) as db, db:
            state = json.loads(db.execute("SELECT body FROM school").fetchone()[0])
            state["rooms"][self.k]["preparation"].update(summary=summary, unverified=unverified)
            db.execute("UPDATE school SET body=?", (json.dumps(state),))
        displayed = self.call(k=self.k)["rooms"][self.k]["preparation"]
        self.assertEqual(displayed["coverage"], [{"doc": self.docs[0], "ranges": [[1, 2]]}])
        self.assertEqual(displayed["summary"],
                         "**学习路径**：先学条件概率，再看贝叶斯定理。\n\n"
                         "**学习顺序**：先修依据不明确，因此学习路径按主题组织。\n\n"
                         "先用自己的话说明已知条件如何改变分母。")
        with closing(sqlite3.connect(self.api._school.path)) as db:
            saved = json.loads(db.execute("SELECT body FROM school").fetchone()[0])
            saved_prep = saved["rooms"][self.k]["preparation"]
            self.assertEqual(saved_prep["summary"], summary)
            self.assertEqual(saved_prep["unverified"], unverified)

    def test_oversized_relation_list_does_not_discard_the_course(self):
        self.enroll()

        def reply(connection, payload):
            data = json.loads(payload["messages"][-1]["content"])
            if data["stage"] == "combine":
                return json.dumps({"merges": [{"ids": [0, 0], "reason": "重复提案"}] * 39,
                                   "edges": [], "suggestions": []})
            return respond(payload)

        self.llm.side_effect = reply
        state = self.finish()
        self.assertEqual(state["rooms"][self.k]["preparation"]["phase"], "ready")
        self.assertTrue(state["proposal"]["plan"])

    def test_invalid_relation_format_receives_validation_feedback(self):
        self.enroll()
        prompts = []

        def reply(connection, payload):
            data = json.loads(payload["messages"][-1]["content"])
            if data["stage"] == "combine":
                prompts.append(payload["messages"][0]["content"])
                if len(prompts) == 1:
                    return '{"merges":{}}'
            return respond(payload)

        self.llm.side_effect = reply
        state = self.finish()
        self.assertEqual(state["rooms"][self.k]["preparation"]["phase"], "ready")
        self.assertEqual(len(prompts), 2)
        self.assertIn("merges 必须是 JSON 数组", prompts[1])

    def test_retry_resumes_at_the_interrupted_relation_stage(self):
        room = self.enroll()

        def fail_on_relation(connection, payload):
            data = json.loads(payload["messages"][-1]["content"])
            if data["stage"] == "combine":
                raise ModelRequestError("连接模型服务失败或超时。")
            return respond(payload)

        self.llm.side_effect = fail_on_relation
        state = self.finish()
        self.assertEqual(state["rooms"][self.k]["preparation"]["phase"], "failed")
        self.api = Desktop(self.tmp, local_testing=True)
        self.api._school.simulated_time = datetime(2028,1,4,12)
        self.llm.reset_mock()
        self.llm.side_effect = lambda connection,payload: respond(payload)
        self.call("retryPreparation", k=self.k, job=room["preparation"]["id"],
                  modelRevision=self.api.model_status()["revision"])
        self.assertEqual(self.finish()["rooms"][self.k]["preparation"]["phase"], "ready")
        stages = [json.loads(call.args[1]["messages"][-1]["content"])["stage"]
                  for call in self.llm.call_args_list]
        self.assertEqual(stages, ["combine", "combine_review"])

    def test_transport_failure_reports_safe_reason_and_stops(self):
        self.enroll()
        self.llm.side_effect = ModelRequestError("连接模型服务失败或超时。")
        room = self.finish()["rooms"][self.k]
        self.assertEqual(room["preparation"]["phase"], "failed")
        self.assertIn("连接模型服务失败或超时", room["preparation"]["reason"])
        self.llm.assert_called_once()

    def test_stop_inflight_does_not_hold_school_lock_or_issue_review(self):
        room=self.enroll()
        started,release=Event(),Event()
        def send(connection,payload):
            started.set()
            release.wait(5)
            return respond(payload)
        self.llm.side_effect=send
        worker,args=self.scheduled.pop()
        thread=Thread(target=worker,args=args)
        thread.start()
        try:
            self.assertTrue(started.wait(5))
            self.call("seen",k="home")
            state=self.call("stopPreparation",k=self.k,job=room["preparation"]["id"])
            self.assertEqual(state["rooms"][self.k]["preparation"]["phase"],"stopped")
            self.assertTrue(state["proposal"])
        finally:
            release.set()
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.llm.call_count,1)
        self.assertEqual(self.call()["rooms"][self.k]["outline"]["mode"],"local")

    def test_reopen_does_not_replay_paid_work(self):
        self.enroll()
        reopened=Desktop(self.tmp,local_testing=True)
        room=reopened.desk("get",{})["rooms"][self.k]
        self.assertEqual(room["preparation"]["phase"],"failed")
        self.finish()
        self.llm.assert_not_called()

    def test_append_only_sends_new_doc_and_preserves_approved_plan(self):
        self.enroll(ids=self.docs[:1],exam="2028-01-16T09:00")
        first=self.finish()
        approved=self.call("approve",id=first["proposal"]["id"])
        self.llm.reset_mock()
        self.enroll(k=self.k,ids=self.docs[1:])
        state=self.finish()
        self.assertEqual(state["plan"],approved["plan"])
        self.assertEqual(state["version"],1)
        self.assertEqual(state["rooms"][self.k]["exam"],"2028-01-16T09:00")
        self.assertEqual(state["rooms"][self.k]["outline"]["topics"],4)
        self.assertTrue(state["proposal"])
        self.assertTrue(self.llm.called)
        for event in self.llm.call_args_list:
            self.assertNotIn("样本空间",event.args[1]["messages"][-1]["content"])

    def test_user_draft_and_rejection_win_over_background_work(self):
        self.enroll()
        draft=self.call("draft",minutes=20)["proposal"]
        self.call("reject",id=draft["id"])
        result=self.finish()
        self.assertIsNone(result["proposal"])
        self.assertEqual(result["rooms"][self.k]["preparation"]["phase"],"ready")

    def test_existing_course_is_opt_in_and_starts_the_actual_scheduled_page(self):
        prior=self.call("enroll",name="既有课程",ids=self.docs)
        self.k=prior["selected"]
        old=prior["rooms"][self.k]
        self.assertNotIn("preparation",old)
        self.assertFalse(self.scheduled)
        args=dict(k=self.k,ids=self.docs,revision=old["outline"]["revision"],
                  cloud=True,modelRevision=self.api.model_status()["revision"])
        self.assertIn("error",self.api.desk("prepareExisting",dict(args,ids=self.docs[:1])))
        self.call("prepareExisting",**args)
        self.assertIn("error",self.api.desk("prepareExisting",args))
        state=self.finish()
        first=state["proposal"]["plan"][0]
        self.call("select",k=self.k,doc=self.docs[-1],page=2)
        with patch.object(self.api._bots.worker, "ask", return_value=dict(reply="先读这一页的定义。")):
            start=self.call("startPrepared",k=self.k,uid=first["uid"])
        pos=start["rooms"][self.k]["position"]
        self.assertEqual((pos["doc"],pos["page"]),(first["doc"],first["page"]))
        self.assertEqual(start["plan"],[])
        self.assertEqual(start["rooms"][self.k]["proof"],[])

    def test_clear_revokes_outbound_work(self):
        self.enroll()
        self.call("clear",k=self.k)
        state=self.finish()
        self.assertNotIn("preparation",state["rooms"][self.k])
        self.llm.assert_not_called()

    def test_change_provider_before_worker_runs(self):
        self.enroll()
        self.call("modelChange",changes={"enabled":False},revision=self.api.model_status()["revision"])
        result=self.finish()
        self.assertTrue(result["proposal"])
        self.assertEqual(result["rooms"][self.k]["preparation"]["phase"],"failed")
        self.llm.assert_not_called()
