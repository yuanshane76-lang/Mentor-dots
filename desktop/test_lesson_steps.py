"""Offline, original lessons. The student only sees the chat, never the slides."""
import base64
from datetime import datetime
from pathlib import Path
import tempfile
import unittest

from materials import Library
from sample_course import deck
from school import School
import teaching
from lesson_steps import paper_span, preview


class LessonSteps(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2028, 1, 4, 18)
        self.room = dict(scope="", messages=[], proof=[], quiz=None, unread=0)
        teaching.initialize(self.room, "my-subject")
        self.seed = dict(doc="file", page=1, uid="p1")

    def lesson(self, pages, **changes):
        self.pages = pages
        self.doc = dict(name="讲义.pdf", goal="points", tasks=[
            dict(page=n, uid=f"p{n}", done=False) for n in range(1, len(pages)+1)])
        self.doc.update(changes)
        self.room["learning"]["position"] = dict(**self.seed, i=0)

    def say(self, intent="continue"):
        teaching.teach(self.room, self.room.get("bookmark", self.seed), self.pages,
                       {"file": self.doc}, self.now, intent)
        return self.room["messages"][-1]["text"]

    def test_import_and_start_in_one_click(self):
        lib = Library(Path(self.enterContext(tempfile.TemporaryDirectory())))
        slides = [("第六讲 运筹学 Operations Research", "1"), ("目录", "2"),
                  ("运筹学", "可行解必须满足每一条约束条件。\n目标函数用来比较可行解的优劣。\n3")]
        lib.chunk(base64.b64encode(deck(slides)), True)
        doc = lib.ingest("讲义.pptx", dict(goal="points", minutes=45, start="2028-01-04"))["id"]
        school = School(lib)
        state = school.call("enroll", dict(ids=[doc], name="运筹学", quick=True, cloud=False), self.now)
        k = state["selected"]
        proposal = state["proposal"]
        first = proposal["plan"][0]
        room = school.call("startPrepared", dict(k=k, uid=first["uid"]), self.now)["rooms"][k]
        self.assertEqual((room["position"]["page"], room["position"]["i"]), (3, 1))
        self.assertIn("可行解必须满足每一条约束条件。", room["messages"][-1]["text"])
        self.assertNotIn("目标函数", room["messages"][-1]["text"])
        room = school.call("chat", dict(k=k, text="继续"), self.now)["rooms"][k]
        self.assertIn("目标函数用来比较", room["messages"][-1]["text"])
        self.assertFalse(room["proof"])

    def test_cover_with_supported_topic_date_and_spaced_contents(self):
        self.lesson([["第一讲 条件概率", "主讲：唐老师", "2026年12月"],
                     ["本章 目录", "1. 样本空间", "2. 条件概率"],
                     ["课堂活动", "条件概率是给定事件已经发生时的概率。"]])
        self.assertEqual(preview(self.doc, self.pages)["page"], 3)

    def test_short_bilingual_cover_and_overview(self):
        self.lesson([["运筹学", "Linear programming"], ["线性规划", "满足全部约束的点称为可行解。"]],
                    goal="overview")
        first = preview(self.doc, self.pages)
        self.assertEqual((first["page"], first["i"]), (2, 1))
        chat = self.say("ask")
        self.assertIn("速览", chat)
        self.assertIn(first["question"], chat)

    def test_online_paper_continuation_skips_wrapped_source_lines(self):
        self.lesson([["The image is processed before it reaches the",
                      "original classifier.",
                      "The classifier uses its existing weights to predict a category."]],
                    ext="pdf", goal="overview", deck=False)
        self.room["_agentTeaching"] = True
        self.room["learning"]["position"] = None
        self.assertEqual(paper_span(self.doc,self.pages,1,0),
                         (1,"The image is processed before it reaches the original classifier."))
        for intent, expected in (("ask",0),("stuck",0),("continue",2)):
            teaching.teach(self.room,self.seed,self.pages,{"file":self.doc},self.now,intent)
            self.assertEqual(self.room["learning"]["position"]["i"],expected)
        self.assertFalse(self.room["proof"])

    def test_visual_missing_and_formula_boundaries(self):
        self.lesson([["如图 2 所示，横纵坐标分别代表什么？", "x + y ≤ 6"]])
        self.assertIn("原页", self.say("ask"))
        self.assertIn("图例", self.say("stuck"))
        self.assertIn("刚好等于", self.say())
        self.assertIn("横线", self.say("stuck"))

    def test_preview_first_point_help_and_finish(self):
        self.lesson([["第 6 讲 运筹学 Operations Research", "张老师", "1"],
                     ["目录", "1. 可行解", "2. 最优解", "2"],
                     ["运筹学", "可行解 Feasible solution", "可行解是满足所有约束条件的解。", "3"],
                     ["运筹学", "最优解 Optimal solution", "最优解使目标函数在可行域内取到最优值。", "4"]])
        first = preview(self.doc, self.pages)
        self.assertEqual((first["page"], first["i"]), (3, 2))
        chat = self.say("ask")
        for needle in ("讲义.pdf", "第 3 页", "？", first["line"], first["question"]):
            self.assertIn(needle, chat)
        self.assertEqual(self.room["bookmark"]["uid"], "p3")
        history = [chat]
        for step in (1, 2, 3):
            reply = self.say("stuck")
            self.assertNotIn(reply, history)
            self.assertIn(first["line"], reply)
            self.assertTrue(self.room["messages"][-1]["lessonStep"])
            self.assertEqual(self.room["learning"]["position"]["scaffold"], step)
            history.append(reply)
        self.assertIn("最优解使目标函数", self.say())
        self.assertEqual(self.room["learning"]["position"]["scaffold"], 0)
        self.assertIn("第 4 页", self.say())
        self.assertTrue(self.room["messages"][-1]["lessonEnd"])
        self.assertEqual(len(self.room["learning"]["events"]), 2)
        self.assertFalse(self.room["proof"])

    def test_contiguous_scope_does_not_jump_over_unassigned_material(self):
        self.lesson([["", "若气压下降，则沸点降低。"], ["下一章的解答"], ["其他章节"]])
        self.doc["tasks"].pop(1)
        self.assertIn("气压", self.say("ask"))
        self.assertIn("范围", self.say())
        self.assertEqual(self.room["bookmark"]["page"], 1)
        self.assertEqual(len(self.room["learning"]["events"]), 1)

    def test_gap_no_lesson_for_an_empty_page_and_no_made_up_readings(self):
        self.lesson([["图表 · 读图并说明趋势"], [], ["供给量随价格提高而增加。"]],
                    unreadablePages=[1, 2])
        self.doc["tasks"].pop(1)
        msg = self.say("ask")
        self.assertIn("原图", msg)
        self.assertIn("第 3 页", msg)
        self.assertEqual(len(self.room["learning"]["events"]), 1)

    def test_missing_page(self):
        self.lesson([["图片 · 核对原图及图例", "1"]])
        self.assertIsNone(preview(self.doc, self.pages))
        self.assertIn("原页", self.say("ask"))
        self.assertFalse(self.room["learning"]["events"])
        self.assertIsNone(self.room["learning"]["position"])

    def test_titles_repeated_in_margins_and_express_anchors(self):
        self.lesson([["定量研究", "价格弹性", "价格弹性描述价格变动带来的需求量变化。", "本课讲义"],
                     ["定量研究", "价格弹性", "需求量变动百分比除以价格变动百分比。", "本课讲义"]])
        self.assertIn("价格弹性描述", self.say("ask"))
        self.assertIn("需求量变动百分比", self.say())
        self.room["learning"]["position"] = dict(**self.seed, i=1)
        self.room["bookmark"] = self.seed
        self.assertIn("价格弹性", self.say("anchor"))
        self.assertEqual(self.room["learning"]["position"]["i"], 1)
        self.assertIn("价格弹性", self.say("stuck"))
        self.assertEqual(self.room["learning"]["position"]["i"], 1)

    def test_known_concept_and_ocr(self):
        self.lesson([["条件概率", "P(A|B) = P(A∩B) / P(B)"]], ocrPages=[1])
        msg = self.say("ask")
        self.assertIn("OCR", msg)
        self.assertIn("自编", msg)
        self.assertIn("8 人", self.say("stuck"))
        second = self.say("stuck")
        self.assertIn("分母", second)
        self.assertNotIn("1/4", second)
        self.assertIn("1/4", self.say("detail"))
        self.assertEqual(self.room["learning"]["position"]["i"], 0)
        self.assertEqual(self.room["learning"]["state"]["concepts"]["条件概率"]["level"], 1)
