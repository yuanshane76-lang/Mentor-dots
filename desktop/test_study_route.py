"""One course, generated examples, no filesystem, network, or model calls."""
from copy import deepcopy
from datetime import datetime, timedelta
import unittest

import course_path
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

    def test_main_path_outranks_an_unverified_bookmark_and_can_teach_unscheduled_pages(self):
        self.graph.update(mode="wiki", edges=[], studyPath=[
            dict(title="术语与范围", outcome="用自己的话说出样本空间。", topics=["S", "P"]),
        ])
        self.room["learning"]["position"] = dict(doc="A", page=1, i=1)
        self.docs["B"]["tasks"] = self.docs["B"]["tasks"][1:]
        net = self.network()
        self.assertTrue(net["points"]["J"]["current"])
        self.assertEqual(net["next"]["id"], "S")
        self.assertEqual((net["next"]["ref"]["page"], net["next"]["ref"]["uid"]), (1,""))
        self.assertEqual(net["summary"]["verified"], 0)
        self.assertEqual(study_route.order(self.graph), [])
        self.assertEqual(net["pathProgress"],dict(active="J",next="S",visited=0))
        self.assertEqual([net["points"][i]["pathState"] for i in ("S","P")], ["next","locked"])
        self.room["messages"].append(dict(botReply=True,lessonPoint="S"))
        net = self.network()
        self.assertEqual(net["pathProgress"],dict(active="S",next="P",visited=1))
        self.assertEqual([net["points"][i]["pathState"] for i in ("S","P")], ["current","next"])
        self.assertEqual(net["summary"]["verified"], 0)
        self.room["excluded"] = ["B"]
        self.assertEqual(self.network()["next"]["id"], "P")

    def test_reply_marks_only_the_named_concept_without_changing_reading_position(self):
        before = dict(doc="A",page=1,i=1)
        query = dict(op="chat",question="能讲讲条件概率吗？")
        self.assertEqual(course_path.discussion_point(self.graph,query,before,"条件概率的分母","先缩小样本空间。"),"P")
        self.assertIsNone(course_path.discussion_point(self.graph,dict(op="chat",question="你能帮我做什么？"),
                                                       before,"可以帮你学习","例如讲条件概率。"))
        self.assertEqual(before,dict(doc="A",page=1,i=1))

    def test_prerequisite_does_not_unlock_later_path_points(self):
        self.graph.update(mode="wiki", studyPath=[dict(title="概率", outcome="解释不同的概率。", topics=["P", "J"])])
        net = self.network()
        self.assertEqual(net["next"]["id"], "S")
        self.assertIsNone(net["pathProgress"]["next"])
        self.assertEqual([net["points"][ident]["pathState"] for ident in ("P", "J")], ["locked", "locked"])

    def test_continuation_stays_on_a_grounded_step_then_follows_the_path(self):
        self.pages["A"] = [["条件概率", "先确定已经发生的事件。", "这一行属于其他主题。", "联合概率"]]
        self.graph.update(mode="wiki", edges=[], studyPath=[dict(title="概率", outcome="", topics=["P", "J"])])
        self.conditional["refs"].append(dict(doc="A",page=1,line=1,quote=self.pages["A"][0][1]))
        self.joint["refs"][0]["line"] = 3
        self.room["bookmark"] = dict(doc="B",page=1,uid="B-0")
        self.room["learning"]["position"] = dict(doc="A",page=1,i=0,topic="P")
        self.room["messages"].append(dict(botReply=True,lessonPoint="J"))
        plan = study_route.network(self.graph,self.room,self.docs,self.now,self.pages.__getitem__)
        self.assertEqual(plan["focus"]["id"],"P")
        self.assertEqual((plan["next"]["id"],plan["next"]["kind"],plan["next"]["ref"]["line"]),("P","step",1))
        self.assertIsNone(plan["pathProgress"]["next"])
        self.room["messages"].clear()
        self.room["learning"]["position"]["i"] = 1
        plan = study_route.network(self.graph,self.room,self.docs,self.now,self.pages.__getitem__)
        self.assertEqual((plan["next"]["id"],plan["next"]["ref"]["line"]),("J",3))
        self.assertEqual(plan["summary"]["verified"],0)
        self.assertEqual(self.room["bookmark"]["doc"],"B")

    def test_old_lesson_titles_keep_their_visual_trail_after_new_discussion(self):
        self.graph.update(mode="wiki", edges=[], studyPath=[dict(title="概率", outcome="", topics=["P", "J", "S"])])
        self.room["messages"].extend([
            dict(botReply=True, lessonStep=True, lessonTopic="条件概率的分母"),
            dict(botReply=True, lessonTopic="联合概率"),
            dict(botReply=True, lessonPoint="S"),
        ])
        net = self.network()
        self.assertEqual(net["pathProgress"], dict(active="S", next="J", visited=2))
        self.assertEqual(net["points"]["P"]["pathState"], "visited")
        self.assertEqual(net["summary"]["verified"], 0)

    def test_original_sections_group_batches_and_put_an_abstract_metric_with_results(self):
        pages = [["Abstract", "检验指标", "核心方法"],
                 ["1 Introduction", "研究背景", "2 Model Architecture", "组件介绍"],
                 ["3 Results", "结果说明", "References"]]
        features = [node("M", "检验指标", ("A", 1, 1, "检验指标")),
                    node("C", "核心方法", ("A", 1, 2, "核心方法")),
                    node("D", "组件介绍", ("A", 2, 3, "组件介绍")),
                    node("R", "结果说明", ("A", 3, 1, "结果说明"))]
        features[0]["chapter"] = "评价指标"
        original = dict(nodes=features, edges=[])
        path = course_path.derive(original, [(dict(id="A", goal="overview"),pages)])
        self.assertEqual([unit["title"] for unit in path], ["问题与动机", "模型架构", "主要结果"])
        self.assertEqual([unit["topics"] for unit in path], [["C"], ["D"], ["M","R"]])
        self.assertEqual(original["edges"], [])


if __name__ == "__main__":
    unittest.main()
