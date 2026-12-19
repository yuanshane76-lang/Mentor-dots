"""One course, generated examples, no filesystem, network, or model calls."""
from copy import deepcopy
from datetime import datetime, timedelta
import unittest

import faculty
import materials
import school
import study_route
import teaching


def node(key, name, *refs):
    return dict(id=key, label=name, aliases=[], goal=f"举例解释{name}", chapter="概率论",
                summary="示例", refs=[dict(doc=d, page=p, line=i, quote=q) for d, p, i, q in refs])


def edge(a, b):
    return dict(before=a, after=b)


class StudyRoute(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 5, 8, 0)
        self.pages = {"A": [["条件概率", "联合概率"]], "B": [["样本空间"], ["条件概率"]]}
        self.docs = {}
        for doc, pages in self.pages.items():
            tasks = materials.tasks_for(pages, "points", "")
            for i, task in enumerate(tasks):
                task["uid"] = f"{doc}-{i}"
            self.docs[doc] = dict(id=doc, goal="points", paused=False, count=len(pages), tasks=tasks)
        self.room = school.room("统计", ["A", "B"])
        teaching.initialize(self.room, "course")
        self.conditional = node("P", "条件概率", ("A", 1, 0, "条件概率"), ("B", 2, 0, "条件概率"))
        self.joint = node("J", "联合概率", ("A", 1, 1, "联合概率"))
        self.space = node("S", "样本空间", ("B", 1, 0, "样本空间"))
        self.graph = dict(nodes=[self.conditional, self.joint, self.space], edges=[edge("S", "P")])

    def network(self):
        return study_route.network(self.graph, self.room, self.docs, self.now)

    def question(self, doc, page, topic=None, assisted=False):
        ref = dict(doc=doc, page=page, uid=doc+"-"+str(page-1))
        teaching.start(self.room, ref, self.pages[doc], self.now, topic=topic)
        key = self.room["quiz"]["id"]
        item = self.room["learning"]["bank"][key]
        if assisted:
            teaching.act_question(self.room, "hint", dict(id=key), self.now)
        teaching.act_question(self.room, "answer", dict(id=key, typed=item["solution"]), self.now)

    def test_project_only_confirmed_edges_without_page_cycles(self):
        graph = dict(nodes=[self.space, self.joint, self.conditional],
                     edges=[edge("S", "P"), edge("J", "S"), edge("P", "J"),
                            edge("S", "P"), edge("unknown", "P")])
        arcs = study_route.order(graph)
        self.assertIn([["B", 1], ["A", 1]], arcs)
        self.assertIn([["B", 1], ["B", 2]], arcs)
        self.assertNotIn([["A", 1], ["B", 1]], arcs)
        self.assertEqual(len({str(row) for row in arcs}), len(arcs))
        self.assertTrue(all(a != b for a, b in arcs))
        self.assertEqual(study_route.order(dict(nodes=graph["nodes"], edges=[])), [])

    def test_preserve_uid_minutes_order_and_manual_text_in_teacher_bid(self):
        existing = school.tasks(self.room, self.docs)
        original = deepcopy((self.graph, existing))
        lessons = study_route.annotate(existing, self.graph)
        self.assertEqual((self.graph, existing), original)
        self.assertEqual([t["topicIds"] for t in lessons], [["P"], ["J"], ["S"], ["P"]])
        for t, old in zip(lessons, existing):
            self.assertEqual([t[k] for k in ("doc", "uid", "minutes", "page", "detail")],
                             [old[k] for k in ("doc", "uid", "minutes", "page", "detail")])
            self.assertIn(old["title"], t["title"])
            self.assertIn("举例解释", t["goal"])
        offered = faculty.bid("course", "9999", lessons, [], {"before": study_route.order(self.graph)})
        self.assertEqual(offered.items[0][0], "B-0")
        self.assertEqual(sum(item[1] for item in offered.items), sum(t["minutes"] for t in existing))
        manual = dict(existing[0], title="周末找老师讨论这个例题")
        review = dict(existing[0], title="独立复测 · 联合概率", review=True, concept="联合概率")
        special = dict(review, concept="专项 · 条件概率", title="独立复测 · 专项")
        for old, t in zip([manual, review, special], study_route.annotate([manual, review, special], self.graph)):
            self.assertEqual(t["title"], old["title"])
        self.assertEqual(study_route.annotate([review], self.graph)[0]["topicIds"], ["J"])
        self.assertFalse(study_route.annotate([special], self.graph)[0].get("topicIds"))

    def test_first_recommendation_prerequisite_and_pause_scope(self):
        original = deepcopy((self.graph, self.room, self.docs))
        net = self.network()
        self.assertEqual(original, (self.graph, self.room, self.docs))
        self.assertEqual(net["next"]["id"], "S")
        self.assertEqual(net["next"]["kind"], "learn")
        self.assertEqual(net["next"]["ref"]["line"], 0)
        self.assertEqual(net["points"]["P"]["missing"], ["S"])
        self.room["excluded"] = ["B"]
        self.assertFalse(self.network()["points"]["S"]["eligible"])
        self.assertEqual(self.network()["next"]["id"], "J")
        self.docs["A"]["paused"] = True
        self.assertIsNone(self.network()["next"])
        self.room["excluded"] = []
        self.assertEqual(self.network()["points"]["P"]["ref"]["doc"], "B")
        self.room["archive"] = True
        self.assertIsNone(self.network()["next"])

    def test_completed_reading_cloze_and_special_cannot_unlock_prerequisite(self):
        for t in self.docs["B"]["tasks"]:
            t["done"] = True
        self.question("A", 1, topic="conditional")
        # A recall and a standalone drill both refer to slides in this subject.
        self.pages["B"][0] = ["样本空间包含一次试验的全部可能结果。"]
        self.question("B", 1)
        net = self.network()
        self.assertEqual(net["summary"]["verified"], 0)
        self.assertEqual(net["points"]["P"]["missing"], ["S"])
        self.assertEqual(net["points"]["S"]["level"], 0)
        self.assertNotEqual(net["next"]["id"], "P")

    def test_real_answer_and_due_review_affect_only_one_node(self):
        self.question("A", 1)
        net = self.network()
        self.assertEqual(net["summary"]["verified"], 1)
        self.assertEqual(net["points"]["P"]["level"], 3)
        self.assertEqual(net["points"]["P"]["independent"], 1)
        self.assertEqual(net["points"]["J"]["level"], 0)
        self.assertEqual(net["next"]["id"], "S")
        self.now += timedelta(days=2)
        net = self.network()
        self.assertEqual(net["summary"]["reviewDue"], 1)
        self.assertEqual((net["next"]["id"], net["next"]["kind"]), ("P", "review"))
        self.assertEqual(net["next"]["concept"], "条件概率")
        self.docs["A"]["paused"] = True
        net = self.network()
        self.assertEqual(net["summary"]["verified"], 1)
        self.assertEqual(net["summary"]["reviewDue"], 0)
        self.assertFalse(net["points"]["P"]["canReview"])

    def test_assisted_pass_and_removed_evidence_are_not_verified(self):
        self.question("A", 1, assisted=True)
        net = self.network()
        self.assertEqual(net["points"]["P"]["level"], 2)
        self.assertFalse(net["summary"]["verified"])
        teaching.detach(self.room, {"A"})
        self.room["ids"] = ["B"]
        self.assertEqual(self.network()["points"]["P"]["level"], 0)
        self.assertEqual(self.network()["points"]["P"]["ref"]["doc"], "B")

    def test_chapter_continuation_yields_to_prerequisite_but_no_unconfirmed_edge(self):
        self.room["learning"]["position"] = dict(doc="A", page=1, i=1)
        self.assertEqual(self.network()["next"]["id"], "S")
        self.graph["edges"][0]["confirmed"] = False
        self.assertEqual(study_route.order(self.graph), [])
        self.assertEqual(self.network()["next"]["id"], "J")
        self.room["quiz"] = {"id": "active"}
        self.assertIsNone(self.network()["next"])

    def test_no_plan_credit_on_page_collision_and_archive_preserves_grades(self):
        self.question("A", 1)
        self.room["archive"] = True
        net = self.network()
        self.assertIsNone(net["next"])
        self.assertEqual(net["points"]["P"]["level"], 3)
        self.assertEqual(net["points"]["J"]["level"], 0)
        self.room["archive"] = False
        self.joint["aliases"] = ["条件概率"]
        net = self.network()
        self.assertEqual(net["summary"]["verified"], 0)

    def test_nonunique_page_routes_by_verbatim_excerpt_without_rewriting_custom_title(self):
        self.joint["refs"][0]["quote"] = "事件同时发生的概率"
        t = dict(school.tasks(self.room, self.docs)[0], title="例题 · 事件同时发生的概率如何计算？",
                 manual=True)
        result = study_route.annotate([t], self.graph)[0]
        self.assertEqual(result["topicIds"], ["J"])
        self.assertEqual(t["title"], result["title"])

    def test_empty_network(self):
        self.graph = {"nodes": [], "edges": []}
        self.assertEqual(self.network()["points"], {})
        self.assertIsNone(self.network()["next"])
        tasks = school.tasks(self.room, self.docs)
        self.assertEqual(study_route.annotate(tasks, self.graph), tasks)


if __name__ == "__main__":
    unittest.main()
