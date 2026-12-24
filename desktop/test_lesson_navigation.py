"""Replay the chat controls against the real Pi bridge and an isolated SQLite profile."""
from base64 import b64encode
from contextlib import closing
from dataclasses import replace
from functools import partial
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import app
from desktop import Desktop
from model_settings import ModelSettings
from pi_worker import AGENT
from sample_course import deck
from test_learning_model_flow import FixtureProvider, NOW, lesson, tool
from walkthrough import tiny_pdf


def lesson_buttons():
    """Capture the operations the renderer actually binds to its quick buttons."""
    script = """
    const fs = require('node:fs'), vm = require('node:vm')
    const buttons = {}
    const capture = (label, op, args={}) => { buttons[label] = [op, args]; return '' }
    const ui = {btn:()=>'', lessonButton:capture, opBtn:capture,
                c:{position:{page:1}}, lessonOnline:()=>true}
    vm.runInNewContext(fs.readFileSync('return.js','utf8')+'\\nstepActions({lessonStep:true})',ui)
    process.stdout.write(JSON.stringify(buttons))
    """
    return json.loads(subprocess.check_output(
        ["node", "-e", script], cwd=Path(__file__).parent,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))


@unittest.skipUnless(shutil.which("node") and (AGENT.parent/"node_modules").is_dir(), "Pi runtime unavailable")
class LessonNavigation(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory(prefix="mentor-navigation-")))
        self.enterContext(patch.object(app, "ModelSettings", partial(ModelSettings, environ={"DSKEY":"fixture"})))
        self.provider = FixtureProvider()
        self.addCleanup(self.provider.close)
        self.open()
        self.api._library.chunk(b64encode(deck([
            ("输入", "编码器把原始图像转换为特征。"),
            ("处理", "去噪过程作用于特征。"),
            ("输出", "解码器把特征转换为图像。"),
        ])), True)
        self.doc = self.api._library.ingest("推理过程.pptx", dict(goal="points", minutes=30, start="2028-01-04"))
        self.k = self.api._school.call("enroll", dict(name="推理过程", ids=[self.doc["id"]]))["selected"]
        self.buttons = lesson_buttons()
        self.first = self.send("lesson", "## 编码器处理输入图像\n\n先把图像编码为特征。")

    def open(self):
        if hasattr(self, "api"):
            self.api._bots.close()
        self.api = Desktop(self.home)
        self.api._school.simulated_time = NOW
        self.api._connection = replace(self.api._connection, endpoint=self.provider.endpoint)
        self.addCleanup(self.api._bots.close)

    def saved(self):
        with closing(sqlite3.connect(self.api._school.path)) as db:
            return json.loads(db.execute("SELECT body FROM school").fetchone()[0])

    def send(self, op, reply, **args):
        self.provider.extend(reply)
        state = self.api.desk(op, dict(k=self.k, **args))
        self.assertNotIn("error", state)
        self.assertFalse(self.provider.errors)
        self.assertFalse(self.provider.moves, "The expected model call never occurred")
        return state["rooms"][self.k]

    def tap(self, label, answer):
        self.assertIn(label, self.buttons)
        op, args = self.buttons[label]
        return self.send(op, answer, **args)

    def test_start_has_no_student_quote_or_synthetic_question(self):
        first = lesson(self.provider.requests[0])
        self.assertFalse(first["本轮引用课件页"])
        self.assertIn("系统", first["课件来源"])
        self.assertNotIn("定位", first["本轮任务"])
        self.assertFalse(first.get("学生输入"))
        saved = self.saved()["rooms"][self.k]
        self.assertFalse(saved["bot"]["history"][0].get("question"))
        self.assertFalse(saved["messages"][-1]["lessonSource"].get("citation"))
        self.tap("继续", "## 处理\n\n去噪过程处理特征。")
        second = lesson(self.provider.requests[-1])
        self.assertFalse(second["本轮引用课件页"])
        self.assertEqual(second["学生输入"], "继续")
        self.assertEqual(second["上一轮讲的知识点"], "编码器处理输入图像")
        self.assertNotIn('"question": "lesson"', json.dumps(second))

    def test_citation_is_one_turn_only_and_does_not_advance_past_the_attached_page(self):
        page = dict(doc=self.doc["id"], page=1, room=self.k)
        cited = self.send("chat", "## 输入\n\n图像作为输入。", text="继续", readingPage=page)
        packet = lesson(self.provider.requests[-1])
        self.assertTrue(packet["本轮引用课件页"])
        self.assertEqual(packet["页码"], 1)
        self.assertIn("编码器", packet["当前页原文"])
        self.assertTrue(cited["messages"][-1]["lessonSource"]["citation"])
        self.open()
        plain = self.send("chat", "## 输入\n\n我们来看输入。", text="再解释一下")
        self.assertFalse(lesson(self.provider.requests[-1])["本轮引用课件页"])
        self.assertFalse(plain["messages"][-1]["lessonSource"].get("citation"))

    def test_two_examples_never_invent_a_difficulty_or_a_followup(self):
        for word in ("风景", "人物"):
            self.tap("换个例子", f"## 编码示例\n\n以{word}照片为例。")
        self.open()
        state = self.saved()
        room = state["rooms"][self.k]
        self.assertEqual(room["learning"]["position"], self.first["position"])
        self.assertEqual(room["bot"].get("notes", []), [])
        self.assertFalse(state.get("botInbox"))
        self.assertFalse(room["proof"])
        self.assertEqual(lesson(self.provider.requests[-1])["学生输入"], "换个例子")

    def test_shortcuts_leave_one_user_message_each_and_keep_the_composer_draft(self):
        self.api.desk("scratch", dict(k=self.k, text="尚未发送的另一条问题", revision=0))
        actions = ["换个例子", "没看懂", "继续"]
        for label in actions:
            self.tap(label, "## 编码器的输入\n\n请看这张图片。")
        self.open()
        room = self.saved()["rooms"][self.k]
        self.assertEqual([m["text"] for m in room["messages"] if m["mine"]], actions)
        self.assertEqual(room["draft"], "尚未发送的另一条问题")

    def test_only_explicit_help_counts_even_with_examples_in_between(self):
        self.tap("没看懂", "先看输入。")
        self.send("chat", "可以拿手写数字举例。", text="再举个例子吧")
        room = self.send("chat", "可以把输入和输出并排看。", text="还是没看懂，请换个例子")
        self.assertEqual(room["position"]["scaffold"], 2)
        state = self.saved()
        self.assertEqual([j["reason"] for j in state["botInbox"]], ["未解卡点"])
        self.assertFalse(room["proof"])

    def test_locate_and_example_keep_the_point_with_only_display_tools(self):
        for text in ("哪一步呀？", "能换个例子吗？"):
            with self.subTest(text=text):
                room = self.send("chat", "## 编码器处理输入图像\n\n输入图像要先经过编码器。", text=text)
                packet = self.provider.requests[-1]
                names = {t["function"]["name"] for t in packet.get("tools", [])}
                self.assertLessEqual(names, {"present_lesson", "show_steps"})
                self.assertFalse("dsh-office" in str(packet))
                data = lesson(packet)
                self.assertTrue(data.get("本轮任务"), "The teaching evaluator needs a named task")
                self.assertEqual(data["上一轮讲的知识点"], "编码器处理输入图像")
                self.assertNotIn("判断可引用", data)
                self.assertNotIn("已确认日程", data)
                self.assertEqual(room["position"], self.first["position"])
                self.assertEqual(room["messages"][-1]["lessonSource"]["page"], 1)

    def test_locating_during_a_quiz_does_not_submit_a_draft_or_hint(self):
        quiz = self.api.desk("quiz", dict(k=self.k, topic="conditional"))["rooms"][self.k]["quiz"]
        self.assertIsNotNone(quiz)
        self.api.desk("answerScratch", dict(k=self.k, id=quiz["id"], revision=0, text="我的答题草稿"))
        before = self.saved()["rooms"][self.k]
        room = self.send("chat", "请先确认题目问的是哪个对象。", text="哪一步？")
        after = self.saved()["rooms"][self.k]
        self.assertEqual(room["quiz"]["id"], quiz["id"])
        self.assertEqual(room["answerInput"]["text"], "我的答题草稿")
        for field in ("quiz", "proof", "learning"):
            self.assertEqual(after[field], before[field])
        packet = self.provider.requests[-1]
        self.assertFalse(packet.get("tools"))
        self.assertEqual(lesson(packet)["待答题"], quiz["q"])
        self.assertNotIn("我的答题草稿", str(packet))
        self.assertNotIn("上一轮讲的知识点", lesson(packet))

    def test_unauthorized_tool_result_rolls_back_advance_and_followup(self):
        before = self.saved()
        invalid = dict(reply="下次再讲。", actions={"schedule_followup":{"after_minutes":60, "reason":"复习"}})
        with patch.object(self.api._bots.worker, "ask", return_value=invalid):
            result = self.api.desk("chat", dict(k=self.k, text="继续"))
        self.assertIn("不可用的操作", result.get("error", ""))
        after = self.saved()
        self.assertEqual(after["rooms"][self.k], before["rooms"][self.k])
        self.assertEqual(after.get("botInbox"), before.get("botInbox"))

    @unittest.skipUnless((AGENT.parent/"node_modules/@huiliyi37/dsh-office").is_dir(), "dsh-office unavailable")
    def test_continue_after_word_stays_with_the_file_until_explicit_lesson_request(self):
        self.provider.extend(tool("load_skill", skill="dsh-office"),
                             tool("docx_create", destination_path="笔记.docx", title="课堂",
                                  content=[{"type":"paragraph", "text":"整理笔记"}]))
        file_turn = self.send("chat", "已制作课堂笔记。", text="把讲解做成 Word 笔记")
        self.assertEqual(file_turn["messages"][-1]["artifacts"][0]["name"], "笔记.docx")
        self.open()
        follow = self.send("chat", "想在笔记后面追加什么？", text="继续")
        self.assertEqual(follow["position"], self.first["position"])
        self.assertIn("笔记.docx", str(self.provider.requests[-1]))
        self.assertFalse(follow["messages"][-1].get("lessonStep"))
        resumed = self.send("chat", "## 去噪\n\n现在处理特征。", text="继续学")
        self.assertEqual(resumed["position"]["page"], 2)
        self.assertNotIn("笔记.docx", str(self.provider.requests[-1]))

    def test_continue_button_and_text_each_advance_once_without_writing_advice(self):
        for page in (2, 3):
            with self.subTest(page=page):
                reply = "## 处理特征\n\n去噪操作在特征上进行。" if page==2 else "## 解码\n\n解码器输出图像。"
                room = self.tap("继续", reply) if page==2 else self.send("chat", reply, text="继续")
                self.assertEqual(room["position"]["page"], page)
                self.assertFalse(room["proof"])
                packet = self.provider.requests[-1]
                self.assertEqual(lesson(packet)["页码"], page)
                self.assertFalse("dsh-office" in str(packet))
                names = {t["function"]["name"] for t in packet.get("tools", [])}
                self.assertLessEqual(names, {"present_lesson", "show_steps", "read_study_context", "load_skill"})
        self.assertEqual(len(self.saved()["rooms"][self.k]["learning"]["events"]), 3)

    def test_promise_for_continue_uses_the_same_source_as_the_next_real_step(self):
        turns = [self.first]
        for label in ("换个例子", "哪一步呀？"):
            turns.append(self.send("chat", "## 编码器的输入\n\n例如一张交通标志图。", text=label))
        turns.append(self.tap("继续", "## 处理特征\n\n去噪操作作用于特征。"))
        turns.append(self.tap("继续", "## 解码\n\n解码器输出图像。"))
        packets = [lesson(req) for req in self.provider.requests]
        for before, after in ((0,3), (1,3), (2,3), (3,4)):
            response = turns[before]["messages"][-1]
            self.assertEqual(response.get("lessonNextPage"), packets[after]["页码"])
            self.assertEqual(packets[before]["后续原文边界"], packets[after]["当前小点"])
            self.assertNotIn("点继续后", packets[before])
        self.assertIsNone(packets[-1]["后续原文边界"])
        self.assertNotIn("lessonNextPage", turns[-1]["messages"][-1])

    def test_last_wrapped_sentence_stops_without_replaying_local_teaching(self):
        # Replace the equal-length text run without changing the fixture's PDF offsets.
        raw = tiny_pdf().replace(b"Sample variance and the mean", b"Images)Tj 0 -26 Td (go in.  ")
        self.api._library.chunk(b64encode(raw), True)
        doc = self.api._library.ingest("abstract.pdf", dict(goal="overview", minutes=30, start="2028-01-04"))
        self.assertEqual(self.api._school.pages(doc["id"]), [["Images", "go in."]])
        self.k = self.api._school.call("enroll", dict(name="摘要", ids=[doc["id"]]))["selected"]
        first = self.send("lesson", "## 图像作为输入\n\n模型接收图像。")
        self.assertIsNone(lesson(self.provider.requests[-1])["后续原文边界"])
        requests = len(self.provider.requests)
        for op, args in (self.buttons["继续"], ("chat", {"text":"继续"})):
            state = self.api.desk(op, dict(k=self.k, **args))
            self.assertNotIn("error", state)
            room = state["rooms"][self.k]
            self.assertEqual(room["position"], first["position"])
            self.assertTrue(room["messages"][-1].get("lessonEnd"))
            self.assertEqual(len(self.provider.requests), requests)

    def test_finished_goal_cannot_be_advanced_by_either_entry(self):
        self.api.desk("setLearningIntent", dict(k=self.k, mode="finish", revision=self.first["goalBrief"]["revision"]))
        for op, args in (self.buttons["继续"], ("chat", {"text":"继续"})):
            room = self.send(op, "上次停在编码器处理输入图像。", **args)
            self.assertEqual(room["position"], self.first["position"])
            self.assertTrue(room["goalBrief"]["finished"])
            self.assertNotIn("后续原文边界", lesson(self.provider.requests[-1]))
            self.assertNotIn("lessonNextPage", room["messages"][-1])
            self.assertNotIn("schedule_followup", str(self.provider.requests[-1].get("tools")))

    def test_jump_to_another_page_does_not_replay_the_previous_title(self):
        self.api.desk("select", dict(k=self.k, doc=self.doc["id"], page=3))
        self.send("chat", "## 解码\n\n解码器恢复图像。", text="哪一步？")
        current = lesson(self.provider.requests[-1])
        self.assertNotIn("上一轮讲的知识点", current)
        self.assertEqual(current["页码"], 3)
        self.assertFalse("编码器处理输入图像" in str(self.provider.requests[-1]))
