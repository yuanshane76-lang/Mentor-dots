"""Desktop chat with OpenMausBot and the installed Office Skill, using loopback SSE."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import app
from bot_manager import TurnActivity
from desktop import Desktop
from model_settings import ModelSettings
from office_tools import WORKER
from sample_course import deck
from test_learning_model_flow import FixtureProvider, SOURCE, SplitReply, lesson, tool


DECK_NAME = "认识 Mentor-dots.pptx"
TITLE = "用一份课件开启学习"
HAS_OFFICE = (WORKER.parent / "node_modules/@huiliyi37/dsh-office").is_dir()


class ToolActivityTest(unittest.TestCase):
    def test_thinking_text_is_incremental_per_step_and_stops_with_turn(self):
        activity = TurnActivity()
        activity.event(dict(kind="thinking_start"))
        activity.event(dict(kind="thinking_delta", delta="测试片段甲"))
        first = activity.snapshot()
        activity.event(dict(kind="thinking_delta", delta="\n测试片段乙"))
        activity.event(dict(kind="thinking_end"))
        activity.event(dict(kind="thinking_start"))
        activity.event(dict(kind="thinking_delta", delta="第二段测试"))
        activity.append("公开答复", True)
        self.assertEqual(first["timeline"][0].get("reasoning"), "测试片段甲")
        self.assertEqual(activity.snapshot()["text"], "公开答复")
        self.assertEqual([row["reasoning"] for row in activity.finish()], ["测试片段甲\n测试片段乙", "第二段测试"])
        interrupted = TurnActivity()
        interrupted.event(dict(kind="thinking_start"))
        interrupted.event(dict(kind="thinking_delta", delta="已取消的测试消息"))
        interrupted.stop()
        self.assertNotIn("timeline", interrupted.snapshot())

    def test_thinking_budget_is_shared_by_all_steps_and_truncation_is_marked(self):
        activity = TurnActivity()
        for _ in range(2):
            activity.event(dict(kind="thinking_start"))
            activity.event(dict(kind="thinking_delta", delta="甲" * 24000))
            activity.event(dict(kind="thinking_end"))
        first, second = activity.finish()
        self.assertFalse(first.get("truncated"))
        self.assertTrue(second.get("truncated"))
        self.assertEqual(len(first["reasoning"]) + len(second["reasoning"]), 32000)

    def test_start_then_failure_updates_same_row(self):
        activity = TurnActivity()
        activity.event(dict(kind="start", call="tool-1", name="pptx_read", subject="课件.pptx"))
        self.assertEqual(activity.snapshot()["timeline"][0]["status"], "running")
        activity.event(dict(kind="end", call="tool-1", status="failed", summary="未找到文件"))
        row, = activity.finish()
        self.assertEqual((row["status"], row["subject"], row["summary"]), ("failed", "课件.pptx", "未找到文件"))


@unittest.skipUnless(SOURCE and HAS_OFFICE, "OpenMausBot or Office runtime unavailable")
class OfficeAgentFlow(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory(prefix="mentor-office-check-")))
        self.enterContext(patch.object(
            app, "ModelSettings", partial(ModelSettings, environ={"DSKEY": "fixture-office"})))
        self.provider = FixtureProvider()
        self.addCleanup(self.provider.close)
        self.open()

    def open(self):
        if hasattr(self, "api"):
            self.api._bots.close()
        self.api = Desktop(self.home)
        self.api._bots.worker.source = Path(SOURCE).resolve()
        self.api._connection = replace(self.api._connection, endpoint=self.provider.endpoint)
        self.addCleanup(self.api._bots.close)

    def call(self, op, k="home", **args):
        response = self.api.desk(op, dict(k=k, **args))
        self.assertNotIn("error", response)
        return response

    def chat(self, question, **args):
        return self.call("chat", text=question, **args)["rooms"]["home"]["messages"][-1]

    def assert_requests_complete(self):
        self.assertFalse(self.provider.errors)
        self.assertFalse(self.provider.moves)

    def test_thinking_request_works_with_prior_chat_history_and_model_switch(self):
        self.provider.extend("我可以解释课件，也能制作演示文稿。")
        self.chat("你能做什么？")
        for provider, model in (("deepseek", "deepseek-flash"), ("aliyun", "qwen-flash")):
            with self.subTest(provider=provider):
                self.api._connection = replace(self.api._connection, provider=provider, model=model)
                self.provider.extend("演示适合先说用途，再给一个具体例子。")
                self.chat("继续说说演示怎么做。")
                request = self.provider.requests[-1]
                if provider == "deepseek":
                    self.assertEqual(request["thinking"], {"type":"enabled"})
                else:
                    self.assertIs(request["enable_thinking"], True)
                self.assertFalse(any(row["role"] == "assistant" for row in request["messages"]))
                previous = lesson(request)["近期对话"][0]
                self.assertEqual(previous["question"], "你能做什么？")
                self.assertIn("解释课件", previous["reply"])
        self.assert_requests_complete()

    def test_provider_visible_thinking_streams_and_reopens_without_becoming_chat_history(self):
        for i, (provider, model) in enumerate((("deepseek", "deepseek-flash"), ("aliyun", "qwen-flash"))):
            with self.subTest(provider=provider):
                self.api._connection = replace(self.api._connection, provider=provider, model=model)
                marker = "模拟接口片段" + str(i)
                turn = str(i + 1) * 32
                release = Event()
                first_chunk_sent = Event()
                self.provider.extend(SplitReply(
                    marker, "正文", release, "reasoning_content", first_chunk_sent=first_chunk_sent))
                with ThreadPoolExecutor(max_workers=1) as pool:
                    result = pool.submit(self.chat, "测试思考区", clientTurn=turn)
                    try:
                        self.assertTrue(first_chunk_sent.wait(30), "The provider did not start streaming")
                        until = monotonic() + 6
                        while monotonic() < until:
                            live = self.call("teacherActivity", clientTurn=turn)
                            if live.get("timeline") and live["timeline"][0].get("reasoning"):
                                break
                            sleep(0.03)
                        else:
                            self.fail("The first reasoning chunk did not reach the timeline")
                        self.assertEqual(live["text"], "")
                        self.assertEqual(live["timeline"][0].get("reasoning"), marker)
                    finally:
                        release.set()
                    reply = result.result(timeout=5)
                self.assertEqual(reply["text"], "正文")
                self.assertEqual(reply["timeline"][0]["reasoning"], marker)
                self.open()
                restored = self.call("get")["rooms"]["home"]["messages"][-1]
                self.assertEqual(restored["timeline"][0]["reasoning"], marker)
                self.provider.extend("下一条回复")
                self.chat("下一条")
                self.assertNotIn(marker, str(self.provider.requests[-1]))
        self.assert_requests_complete()

    def test_creates_and_persists_upstream_office_artifacts(self):
        self.provider.extend("可以整理课程内容，交付演示文稿和复习材料。")
        self.chat("你能做什么？")
        engine = self.api._bots.worker.process

        def verify_readback(body):
            result = body["messages"][-1]["content"]
            self.assertIn(TITLE, str(result))
            self.assertNotIn("mentor-office-turn", str(result))
            return tool("docx_create", destination_path="学习计划.docx", title="学习计划",
                        content=[{"type":"paragraph", "text":"复习今天的知识点"}])

        self.provider.extend(
            tool("plan_work", steps=["整理产品的功能", "制作并检查演示文稿"]),
            tool("load_skill", skill="dsh-office"),
            tool("pptx_create", destination_path=DECK_NAME, title="认识 Mentor-dots",
                 slides=[{"type":"title", "title":TITLE},
                         {"type":"content", "title":"学习计划", "items":["理解材料", "安排复测"]}]),
            tool("pptx_read", file_path=DECK_NAME), verify_readback,
            tool("xlsx_write", file_path="复习清单.xlsx",
                 data=[["主题", "分钟"], [TITLE, 20], ["合计", {"formula":"SUM(B2:B2)"}]],
                 header_bold=True),
            tool("xlsx_recalc", file_path="复习清单.xlsx"),
            tool("pdf_create", destination_path="Review.pdf", title="Review", content="Open the slides."),
            tool("pdf_read", file_path="Review.pdf"),
            "已整理演示文稿、计划文档、复习清单和 PDF。",
        )
        reply = self.chat("给我生成介绍你的 PPT，并附一份 Word、Excel 和 PDF。", clientTurn="1"*32)
        self.assertEqual(reply["timeline"][0]["steps"], ["整理产品的功能", "制作并检查演示文稿"])
        self.assertEqual(len(reply["timeline"]), 9, reply)
        self.assertTrue(all(row["status"] == "done" for row in reply["timeline"]), reply)
        self.assertIs(self.api._bots.worker.process, engine)
        self.assertNotIn("pptx_create", [row["function"]["name"] for row in self.provider.requests[1]["tools"]])
        files = {row["name"]: row["id"] for row in reply["artifacts"]}
        self.assertEqual(len(files), 4)
        self.open()
        for name, part in [(DECK_NAME, "ppt/slides/slide1.xml"), ("学习计划.docx", "word/document.xml"),
                           ("复习清单.xlsx", "xl/sharedStrings.xml")]:
            path = self.api._school.office_file("home", files[name])
            with ZipFile(path) as archive:
                self.assertIn(part, archive.namelist())
                self.assertTrue(archive.read(part))
        self.assertTrue(self.api._school.office_file("home", files["Review.pdf"]).read_bytes().startswith(b"%PDF-"))

        save_to = self.home / "exported.pptx"
        with patch.object(self.api, "_windows", {"main": unittest.mock.Mock()}, create=True):
            self.api._windows["main"].create_file_dialog.return_value = (str(save_to),)
            self.call("saveOfficeFile", id=files[DECK_NAME])
        self.assertEqual(save_to.read_bytes(), self.api._school.office_file("home", files[DECK_NAME]).read_bytes())
        self.assert_requests_complete()

    def test_dot_can_use_attached_office_file_and_edit_a_new_copy(self):
        self.api.require_ai = False
        self.api._school.ai_only = False
        data = deck([("原标题", "这份课件是合成材料。")])
        self.api.library("chunk", {"first": True, "segment": b64encode(data).decode("ascii")})
        upload = self.api.library("import", {"name":"示例.pptx",
            "opts":{"goal":"points", "minutes":30, "start":"2028-01-04"}})
        self.assertNotIn("error", upload)
        material = upload["value"]
        room = self.api._school.call("enroll", {"name":"统计学", "ids":[material["id"]]})["selected"]
        self.assertNotEqual(room, "home")

        def check_tool_input(body):
            self.assertIn("原标题", str(body["messages"][-1]["content"]))
            return tool("pptx_edit", file_path="示例.pptx", output_path="修改稿.pptx",
                        operations=[{"find":"原标题","replace":"新版标题"}])

        self.provider.extend(tool("load_skill", skill="dsh-office"),
                             tool("pptx_read", file_path="示例.pptx"),
                             check_tool_input, "已生成修改稿。")
        state = self.call("chat", room, text="请把附件原标题改成新版标题。",
                          attachments=[{"name":"示例.pptx","data":b64encode(data).decode("ascii")}])
        user, reply = state["rooms"][room]["messages"][-2:]
        original = self.api._school.office_file(room, user["attachments"][0]["id"])
        edited = self.api._school.office_file(room, reply["artifacts"][0]["id"])
        self.assertEqual(original.read_bytes(), data)
        with ZipFile(edited) as archive:
            self.assertIn("新版标题", archive.read("ppt/slides/slide1.xml").decode("utf8"))
        with self.assertRaises(ValueError):
            self.api._school.office_file("home", reply["artifacts"][0]["id"])
        self.assert_requests_complete()

    def test_stopping_after_tool_output_keeps_draft_and_drops_pending_file(self):
        prompt = "请制作演示文稿"
        self.call("scratch", text=prompt, revision=0)
        release = Event()
        sent = Event()
        self.provider.extend(tool("load_skill", skill="dsh-office"),
                             tool("pptx_create", destination_path=DECK_NAME,
                                  slides=[{"type":"title", "title":TITLE}]),
                             SplitReply("正在检查排版。", "全部完成。", release, first_chunk_sent=sent))
        turn = "4"*32
        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(self.call, "chat", text=prompt, clientTurn=turn)
            try:
                self.assertTrue(sent.wait(35), self.provider.errors)
                until = monotonic() + 6
                while monotonic() < until:
                    view = self.call("teacherActivity", clientTurn=turn)
                    if view.get("text") == "正在检查排版。":
                        break
                    sleep(0.05)
                else:
                    self.fail("The model did not stream the first chunk")
                self.assertEqual(view["timeline"][1]["label"], "制作演示文稿")
                self.assertTrue(self.call("stopTeacher", clientTurn=turn)["stopped"])
                self.assertEqual(task.result(timeout=4), {"interrupted": True})
            finally:
                release.set()
        self.assertFalse((self.home / "office-files").exists())
        room = self.call("get")["rooms"]["home"]
        self.assertEqual(room["draft"], prompt)
        self.assertFalse(any(message["mine"] for message in room["messages"]))
        self.assert_requests_complete()
