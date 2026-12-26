"""Run source-linked Wiki planning through the Desktop bridge, with no live services."""
from datetime import timedelta
import unittest


class WikiPlan(unittest.TestCase):
    def setUp(self):
        # Reuse the isolated temporary school, generated PPTX, simulated author
        # and reviewer, and network/upload assertions of the builder fixture.
        from test_course_builder import CourseBuilderTests
        self.fx = CourseBuilderTests()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.addCleanup(self.fx.tearDown)
        self.call = self.fx.ok
        session = self.fx.start()
        wiki = self.fx.draft(session)
        ids = {node["label"]: node["id"] for node in wiki["nodes"]}
        self.topic = ids["条件概率"]
        self.dependent = ids["样本空间"]
        # Deliberately reverse lecture order. This checks manual precedence,
        # not the pedagogical appropriateness of these synthetic dependencies.
        self.link = dict(before=self.topic, after=self.dependent)
        self.call("buildApply", token=session["token"], links=[self.link], choices=[])

    def draft_plan(self):
        return self.call("draft", k="home", minutes=60)["proposal"]

    def test_confirmed_order_and_edited_goals_require_fresh_approval(self):
        view = self.call("courseMap")
        self.assertEqual(view["network"]["next"]["id"], self.topic)
        self.assertEqual(view["network"]["points"][self.dependent]["missing"], [self.topic])
        nodes = {node["id"]: node for node in view["graph"]["nodes"]}
        self.assertTrue(view["graph"]["edges"][0]["manual"])
        draft = self.draft_plan()
        tasks = draft["plan"]
        self.assertEqual(len({t["uid"] for t in tasks}), 8)
        self.assertEqual(sum(t["minutes"] for t in tasks), 48)
        self.assertEqual(tasks[0]["topicIds"], [self.topic])
        for t in tasks:
            node = nodes[t["topicIds"][0]]
            self.assertIn(node["label"], t["title"])
            self.assertEqual(t["goal"], node["goal"])
            self.assertIn((t["doc"], t["page"]), {(r["doc"], r["page"]) for r in node["refs"]})
        self.assertFalse(self.call("get")["plan"])
        approved = self.call("approve", k="home", id=draft["id"])
        self.assertEqual(approved["plan"], tasks)

        older = self.draft_plan()
        editing = self.fx.start("buildEdit")
        change = dict(label="条件概率与样本限定", goal="说明为何以满足条件的总数为分母")
        self.call("buildApply", token=editing["token"], choices=[0], edits={self.topic: change})
        state = self.call("get")
        self.assertIsNone(state["proposal"])
        self.assertIn("error", self.fx.call("approve", k="home", id=older["id"]))
        self.assertEqual((state["version"], state["plan"]), (approved["version"], tasks))
        fresh = self.draft_plan()
        self.assertIn(change["label"], fresh["plan"][0]["title"])
        self.assertEqual(fresh["plan"][0]["goal"], change["goal"])
        self.assertEqual([t["uid"] for t in tasks], [t["uid"] for t in fresh["plan"]])
        self.assertEqual(self.call("get")["plan"], tasks)
        self.assertEqual(self.fx.model.call_count, 6)

    def test_renamed_topic_keeps_quiz_evidence_and_resolves_a_booked_retest(self):
        self.call("modelChange", revision=self.fx.api.model_status()["revision"], changes=dict(enabled=False))
        edit = self.fx.start("buildEdit")
        change = dict(label="条件概率与样本限定", goal="说明为何以满足条件的总数为分母")
        self.call("buildApply", token=edit["token"], choices=[0], edits={self.topic: change})
        view = self.call("courseMap")
        ref = view["network"]["next"]["ref"]
        self.call("teachPoint", topic=self.topic, revision=view["revision"], **ref)
        taught = self.call("courseMap")["network"]
        self.assertEqual(taught["points"][self.topic]["level"], 1)
        self.assertEqual(taught["summary"]["verified"], 0)
        q = self.call("quiz")["rooms"][self.fx.k]["quiz"]
        self.call("answer", id=q["id"], typed="3/17")
        passed = self.call("courseMap")["network"]
        self.assertEqual(passed["points"][self.topic]["level"], 3)
        self.assertFalse(passed["points"][self.dependent]["missing"])
        self.assertEqual(passed["summary"]["mastered"], 0)

        for level, kind, answer, reason in [(4, "transfer", "4/20", "只看触发提示的20笔"),
                                            (5, "review", "5/23", "只看触发提示的23笔")]:
            self.fx.api._school.simulated_time += timedelta(days=1, minutes=1)
            network = self.call("courseMap")["network"]
            due = network["next"]
            self.assertEqual((due["kind"], due["id"], due["concept"]),
                             ("review", self.topic, "条件概率"))
            self.assertEqual(network["focus"]["id"], self.topic)
            self.assertEqual((network["nextLesson"]["kind"], network["nextLesson"]["id"]), ("step", self.topic))
            draft = self.draft_plan()
            review = draft["plan"][0]
            self.assertTrue(review["review"])
            self.assertEqual(review["topicIds"], [self.topic])
            self.assertEqual(review["goal"], change["goal"])
            self.assertIn(change["label"], review["topicTitle"])
            self.assertEqual(review["minutes"], 5)
            saved = self.call("approve", k="home", id=draft["id"])
            self.assertEqual(saved["plan"][0]["uid"], review["uid"])
            q = self.call("reviewPoint", concept=due["concept"])["rooms"][self.fx.k]["quiz"]
            self.assertEqual(q["kind"], kind)
            result = self.call("answer", id=q["id"], typed=answer, reason=reason)
            self.assertNotIn(review["uid"], [t["uid"] for t in result["plan"]])
            net = self.call("courseMap")["network"]
            self.assertEqual(net["points"][self.topic]["level"], level)
            self.assertEqual(net["summary"]["reviewDue"], 0)
        self.assertEqual(net["summary"]["mastered"], 1)
        self.assertEqual(net["points"][self.topic]["independent"], 3)
        self.assertEqual(net["points"][self.dependent]["level"], 0)
        self.assertEqual(self.fx.model.call_count, 6)

    def test_cycle_rejection_preserves_live_wiki_and_pending_plan(self):
        draft = self.draft_plan()
        view = self.call("courseMap")
        edit = self.fx.start("buildEdit")
        reply = self.fx.call("buildApply", token=edit["token"], choices=[0],
                             links=[dict(before=self.dependent, after=self.topic)])
        self.assertIn("循环", reply["error"])
        self.assertEqual(view, self.call("courseMap"))
        self.assertEqual(self.call("get")["proposal"]["id"], draft["id"])


if __name__ == "__main__":
    unittest.main()
