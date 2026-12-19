"""Synthetic rooms only. Exercise the same ledger writes that School uses."""
from copy import deepcopy
from datetime import datetime, timedelta
import json
import unittest

import course_graph
import pedagogy
import portrait
import quizbank
from school import room
import teaching


class PortraitTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 4, 5, 10, 30)
        self.docs = {"d": dict(id="d", paused=False, goal="points", count=3,
                              tasks=[dict(uid=f"u{i}", page=i, done=True) for i in range(1, 4)])}
        self.pages = [["单峰函数的区间取舍"], ["条件概率"], ["资产的收益可以从多个方面衡量。"]]
        self.c = room("统计学", ["d"])
        teaching.initialize(self.c, "k")
        self.rooms = {"home": room("班主任", []), "k": self.c}

    def act(self, op, page=1, **kwargs):
        ref = dict(doc="d", page=page, uid=f"u{page}")
        teaching.handle(self.c, self.docs, lambda _: self.pages, ref, op, kwargs, self.now)

    def solve(self, page=1, **kwargs):
        self.act("quiz", page, **kwargs)
        key = self.c["quiz"]["id"]
        item = self.c["learning"]["bank"][key]
        if item["choices"]:
            self.act("answer", id=key, choice=item["choices"].index(item["solution"]))
        else:
            self.act("answer", id=key, typed=item["solution"])

    def data(self, graphs=None):
        return portrait.build_portrait({"rooms": self.rooms}, self.docs, self.now, graphs)

    def course(self):
        return self.data()["courses"][0]

    def test_empty_and_completed_materials_are_not_evidence(self):
        self.assertEqual(portrait.build_portrait({}, {}, self.now)["courses"], [])
        self.rooms["old"] = dict(self.c, archive=True)
        self.c["seen"].append(dict(doc="d", page=1))
        graph = course_graph.build_graph([(self.docs["d"], self.pages)])
        self.assertTrue(graph["nodes"])
        snapshot = deepcopy((self.rooms, self.docs, graph))
        result = self.data(lambda k, _: graph if k == "k" else self.fail(k))
        self.assertEqual(snapshot, (self.rooms, self.docs, graph))
        summary = result["summary"]
        self.assertEqual((summary["courses"], summary["documents"]), (1, 1))
        self.assertEqual(summary["levels"], [len(graph["nodes"]), 0, 0, 0, 0, 0])
        self.assertEqual((summary["verified"], summary["mastered"], summary["attempts"]), (0, 0, 0))
        self.assertIsNone(result["courses"][0]["review"])
        self.assertFalse(any(p["canReview"] for p in result["courses"][0]["points"]))
        self.assertTrue(result["advice"])

    def test_profile_is_course_scoped_and_self_report_is_not_a_pass(self):
        self.rooms["other"] = room("另一班", ["d"])
        self.act("profile", background="跨专业", style="慢一点", goal="理解直觉", depth="概览")
        self.act("lesson")
        self.act("selfReport", text="我懂了")
        first, second = self.data()["courses"]
        self.assertEqual(first["profile"]["goal"], "理解直觉")
        self.assertEqual(second["profile"]["goal"], "")
        self.assertEqual(first["points"][0]["level"], 1)
        self.assertTrue(first["points"][0]["selfReport"])
        self.assertEqual(first["summary"]["verified"], 0)
        self.assertEqual(second["points"], [])

    def test_real_progress_precedes_spaced_review_and_is_reversible(self):
        for level in (3, 4):
            self.solve()
            self.assertEqual(self.course()["points"][0]["level"], level)
        after_transfer = self.course()
        self.assertEqual(after_transfer["summary"]["mastered"], 0)
        self.assertEqual(after_transfer["points"][0]["intervalAt"], "2026-04-06T10:30")
        self.assertEqual(after_transfer["summary"]["reviewDue"], 0)
        self.now += timedelta(days=1)
        due = self.course()
        self.assertEqual(due["summary"]["reviewDue"], 1)
        self.assertEqual(due["review"], dict(concept=quizbank.BRANCH, doc="d", page=1, uid="u1"))
        self.act("reviewPoint", concept=due["review"]["concept"])
        key = self.c["quiz"]["id"]
        item = self.c["learning"]["bank"][key]
        self.act("answer", id=key, choice=item["choices"].index(item["solution"]))
        advanced = self.course()
        self.assertEqual(advanced["summary"]["mastered"], 1)
        self.assertEqual(advanced["summary"]["classroom"]["kinds"], dict(basic=1, transfer=1, review=1))
        self.assertEqual(advanced["points"][0]["evidence"][0]["answer"], item["solution"])
        self.act("quiz")
        key = self.c["quiz"]["id"]
        item = self.c["learning"]["bank"][key]
        self.act("answer", id=key, choice=1-item["choices"].index(item["solution"]))
        self.assertEqual(self.course()["summary"]["verified"], 0)
        self.assertTrue(self.course()["points"][0]["risk"])
        self.assertEqual(self.course()["points"][0]["level"], 1)

    def test_cloze_and_special_do_not_verify_the_current_deck(self):
        self.solve(3)
        self.solve(3, topic="variance")
        result = self.data({"k": {"nodes": [dict(id="v", label=quizbank.NAMES["variance"],
                                                    refs=[dict(doc="d", page=3)])]}})
        totals = result["summary"]
        self.assertEqual((totals["reading"]["attempts"], totals["reading"]["independent"]), (1, 0))
        self.assertEqual(totals["reading"]["verified"], 0)
        self.assertEqual(totals["classroom"]["verified"], 0)
        self.assertEqual(totals["special"]["verified"], 1)
        self.assertEqual(totals["levels"], [1, 0, 0, 1, 0, 0])
        self.assertEqual(totals["attempts"], 1)
        self.assertEqual(totals["recall"], 1)

    def test_diagnosis_is_retractable_and_hints_are_not_independent(self):
        self.act("quiz", 2)
        key = self.c["quiz"]["id"]
        self.act("answer", id=key, typed="3/32")
        p = self.course()["points"][0]
        self.assertEqual(p["evidence"][0]["answer"], "3/32")
        self.assertFalse(p["confirmed"])
        self.assertEqual(p["focus"], "")
        self.assertNotIn("3/17", json.dumps(self.data(), ensure_ascii=False))
        m = self.c["learning"]["state"]["concepts"][p["name"]]
        item = self.c["learning"]["bank"][key]
        pedagogy.set_focus(m, item, key, "base", "我数了所有人", self.now)
        self.assertEqual(self.course()["points"][0]["confirmed"]["quote"], "我数了所有人")
        self.assertEqual(self.course()["points"][0]["focus"], pedagogy.FOCUS["base"])
        self.act("correctDiagnosis", concept=p["name"])
        self.assertFalse(self.course()["points"][0]["confirmed"])
        self.act("answer", id=key, typed=item["solution"])
        point = self.course()["points"][0]
        self.assertEqual((point["level"], point["attempts"], point["helped"], point["independent"]), (2, 2, 1, 0))
        self.assertEqual(point["evidence"][0]["stage"], 1)
        self.assertTrue(point["due"])
        self.assertFalse(point["reviewDue"])
        self.assertEqual(self.course()["summary"]["verified"], 0)

    def test_demonstration_and_wrong_source_cannot_create_passes(self):
        self.act("quiz")
        self.act("reveal", id=self.c["quiz"]["id"])
        point = self.course()["points"][0]
        self.assertEqual(point["last"], "教师示范")
        self.assertEqual((point["level"], point["attempts"], point["helped"]), (1, 0, 0))
        self.solve()
        self.assertEqual(self.course()["summary"]["verified"], 1)
        for override in ({"detached": True}, {"legacy": True}, {"doc": "other"}):
            original = self.c["proof"][-1]
            self.c["proof"][-1] = dict(original, **override)
            self.assertEqual(self.course()["summary"]["verified"], 0)
            self.c["proof"][-1] = original
        self.now += timedelta(days=2)
        self.docs["d"]["paused"] = True
        self.assertEqual(self.course()["summary"]["verified"], 1)
        self.assertIsNone(self.course()["review"])
        self.assertFalse(self.course()["points"][0]["reviewDue"])
        self.docs["d"]["paused"] = False
        self.c["excluded"] = ["d"]
        self.assertIsNone(self.course()["review"])
        teaching.detach(self.c, {"d"})
        self.assertEqual(self.course()["points"], [])

    def test_many_graph_nodes_use_exact_unambiguous_alias_and_source(self):
        self.solve(2)
        nodes = [dict(id=str(i), label=f"主题 {i}", refs=[dict(doc="d", page=1, quote="原文不应复制")])
                 for i in range(1499)]
        nodes.append(dict(id="valid", label="Conditional probability", aliases=["条件概率"],
                          refs=[dict(doc="d", page=2)]))
        result = self.data({"k": {"nodes": nodes}})
        self.assertEqual(result["summary"]["topics"], 1500)
        self.assertEqual(result["summary"]["verified"], 1)
        self.assertNotIn("原文不应复制", json.dumps(result, ensure_ascii=False))
        self.assertEqual(result["summary"]["levels"][0], 1499)
        nodes[-1]["refs"][0]["page"] = 3
        self.assertEqual(self.data({"k": {"nodes": nodes}})["summary"]["levels"][0], 1500)
        nodes[-1]["refs"][0]["page"] = 2
        nodes[0].update(aliases=["条件概率"], refs=[dict(doc="d", page=2)])
        self.assertEqual(self.data({"k": {"nodes": nodes}})["summary"]["levels"][0], 1500)

    def test_english_translation_is_bound_to_its_course_page(self):
        self.pages[1] = ["Conditional probability"]
        self.solve(2)
        graph = course_graph.build_graph([(self.docs["d"], self.pages)])
        result = self.data({"k": graph})
        self.assertEqual(result["summary"]["topics"], len(graph["nodes"]))
        points = result["courses"][0]["points"]
        self.assertTrue(next(p for p in points if p["name"] == "条件概率")["graphId"])

    def test_history_is_bounded_without_losing_counts_or_pending_hints(self):
        self.act("quiz")
        key = self.c["quiz"]["id"]
        item = self.c["learning"]["bank"][key]
        self.act("hint", id=key)
        p = self.course()["points"][0]
        self.assertEqual((p["attempts"], p["hintStage"], p["level"]), (0, 1, 0))
        self.assertEqual(p["evidence"], [])
        for _ in range(10):
            self.act("answer", id=key, choice=1-item["choices"].index(item["solution"]))
        self.c["proof"].append(deepcopy(self.c["proof"][-1]))
        result = self.data()
        p = result["courses"][0]["points"][0]
        self.assertEqual((p["attempts"], p["helped"], len(p["evidence"])), (10, 10, 6))
        self.assertEqual(p["hintStage"], 4)
        self.assertEqual(result["summary"]["classroom"]["kinds"]["basic"], 10)
        self.assertEqual(result["summary"]["independent"], 0)

    def test_unsupported_grade_and_unanswered_recall(self):
        self.act("lesson", 3)
        p = self.course()["points"][0]
        self.assertTrue(p["recall"])
        self.assertEqual(p["attempts"], 0)
        self.assertEqual(p["label"], "原文待核对")
        self.act("lesson", 1)
        self.c["learning"]["state"]["concepts"][quizbank.BRANCH]["level"] = 5
        self.assertEqual(self.course()["summary"]["mastered"], 0)
        self.assertEqual(self.course()["summary"]["verified"], 0)

    def test_bad_cached_maps_never_hide_local_answers(self):
        self.solve()
        for graph in ([1], {"nodes": None}, {"nodes": [None, {}, {"label": "孤立概念", "refs": ["x"]}]}):
            with self.subTest(graph=graph):
                output = self.data({"k": graph})
                self.assertEqual(output["summary"]["verified"], 1)
                self.assertEqual(output["summary"]["topics"], 1)


if __name__ == "__main__":
    unittest.main()
