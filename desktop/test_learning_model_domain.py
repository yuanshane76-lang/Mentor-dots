"""Learning model ledger tests use real quiz events and temporary SQLite storage."""
from datetime import datetime, timedelta
import json
import sqlite3
import unittest

import teaching
from learning_model import LearningModel
from learning_model.mapping import candidates


NOW = datetime(2028, 1, 4, 10)
PROBABILITY = [["条件概率", "从满足条件的群体中抽取。"]]


def _room(doc, revision):
    room = dict(ids=[doc], name=doc, proof=[], messages=[], quiz=None, seen=[], unread=0,
                bookmark=None, archive=False, scope="", exam="", due="", outline={"revision": revision})
    teaching.initialize(room, doc)
    return room


def _graph(doc, title, aliases=()):
    return dict(nodes=[dict(id=doc+"-node", label=title, aliases=list(aliases),
                            refs=[dict(doc=doc, page=1, quote=title)], summary="分类评测" if doc=="evaluation" else "")],
                edges=[])


class LearningModelDomainTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE course_maps(course TEXT PRIMARY KEY, revision TEXT, body TEXT)")
        self.model = LearningModel(self.db)
        self.model.migrate()
        self.rooms = {key:_room(key, "v1") for key in ("probability","evaluation")}
        self.docs = {key:dict(id=key, name="私有课件 " + key, count=1, version=1, paused=False, goal="points",
                              tasks=[dict(page=1, uid=key+"-p1", done=False)]) for key in self.rooms}
        self.graphs = {}
        self.publish("probability","v1",_graph("probability","条件概率"))
        self.publish("evaluation","v1",_graph("evaluation","查准率",("precision",)))
        self.db.commit()

    def publish(self, course, revision, graph):
        self.rooms[course]["outline"]["revision"] = revision
        self.graphs[course] = graph
        self.db.execute("INSERT OR REPLACE INTO course_maps VALUES(?,?,?)", (course, revision, json.dumps(graph)))
        self.model.publish(course, revision, graph, self.rooms[course]["ids"])

    def submit(self, mode, *, index=0):
        room = self.rooms["probability"]
        at = NOW + timedelta(minutes=index)
        if room.get("quiz"):
            teaching.handle(room,self.docs,lambda _:PROBABILITY,dict(doc="probability",page=1,uid="probability-p1"),
                            "defer",dict(id=room["quiz"]["id"]),at)
        ref = dict(doc="probability",page=1,uid="probability-p1")
        def call(op, **args):
            teaching.handle(room,self.docs,lambda _:PROBABILITY,ref,op,args,at)
        call("quiz")
        key = room["quiz"]["id"]
        item = room["learning"]["bank"][key]
        if mode == "assisted":
            call("hint",id=key)
        call("answer",id=key,typed="1/99" if mode == "wrong" else item["solution"])
        self.model.sync_course("probability",room,self.docs)

    def context(self, course="evaluation", **options):
        options.setdefault("now", NOW)
        return self.model.context(course,self.rooms[course],self.docs,self.graphs[course],rooms=self.rooms,
                                  ref=dict(doc=course,page=1),**options)

    def test_independent_proof_relevant_but_not_a_transferred_grade(self):
        before = self.context()
        self.assertEqual([],before["related_experience"])
        self.model.authorize("probability",["probability"])
        self.submit("independent")
        after = self.context()
        self.assertEqual("precision",after["capability"])
        self.assertEqual([],after["local_evidence"])
        self.assertEqual(["独立通过"],[r["status"] for r in after["related_experience"]])
        self.assertFalse(self.rooms["evaluation"]["proof"])
        self.assertFalse(self.model.dependencies_valid(before["dependency_stamp"],self.rooms,self.docs,now=NOW))
        self.assertTrue(self.model.dependencies_valid(after["dependency_stamp"],self.rooms,self.docs,now=NOW))
        self.assertNotIn("probability", json.dumps(after["related_experience"],ensure_ascii=False))
        self.assertEqual("probability",self.context(outgoing=False)["related"][0]["doc"])

    def test_assisted_and_failed_attempts_do_not_transfer(self):
        for mode in ("assisted","wrong"):
            with self.subTest(mode=mode):
                self.rooms["probability"] = _room("probability","v1")
                self.model.rebuild_evidence()
                self.submit(mode)
                self.assertEqual([],self.context(outgoing=False)["related"])
                self.assertEqual(1,len(self.context("probability")["local_evidence"]))

    def test_ungranted_expired_paused_and_detached_sources_are_hidden(self):
        self.submit("independent")
        self.assertEqual([],self.context()["related_experience"])
        self.assertTrue(self.context(outgoing=False)["related"])
        self.model.authorize("probability",["probability"])
        self.assertEqual([],self.context(now=NOW+timedelta(days=91))["related_experience"])
        self.assertTrue(self.context()["related_experience"])
        self.model.revoke_authorization("probability",["probability"])
        self.assertEqual([],self.context()["related_experience"])
        self.model.authorize("probability",["probability"])
        self.docs["probability"]["paused"] = True
        self.assertFalse(self.context()["related_experience"])
        self.docs["probability"]["paused"] = False
        self.rooms["probability"]["ids"] = []
        self.assertFalse(self.context()["related_experience"])
        self.model.sync_course("probability",self.rooms["probability"],self.docs)
        self.assertEqual([],self.model.authorization("probability",["probability"]))

    def test_mapping_revocation_survives_same_source_republish(self):
        self.submit("independent")
        self.model.authorize("probability",["probability"])
        self.model.set_binding("probability","probability-node","v1")
        self.assertFalse(self.context()["related_experience"])
        self.publish("probability","v2",self.graphs["probability"])
        self.assertFalse(self.context()["related_experience"])

    def test_terms_need_context_and_preserve_concept_id_across_published_nodes(self):
        self.assertEqual((),candidates("Precision", "浮点数"))
        self.assertEqual(("precision",),candidates("Precision", "混淆矩阵"))
        self.assertEqual(("conditional",),candidates("Conditional Probability"))
        old = self.db.execute("SELECT concept FROM lm_occurrence WHERE course='probability'").fetchone()[0]
        graph = _graph("probability","Conditional Probability")
        graph["nodes"][0]["id"] = "different-node"
        self.publish("probability","v2",graph)
        updated = self.db.execute("SELECT node,concept FROM lm_occurrence WHERE course='probability'").fetchone()
        self.assertEqual(("different-node",old),updated)

    def test_claims_require_local_evidence_and_remain_withdrawn(self):
        context = self.context()
        with self.assertRaises(ValueError):
            self.model.propose_claim("evaluation","可能混淆条件","injected",context)
        context["refs"]["u1"] = dict(kind="statement",id="spoken",course="evaluation",
                                       quote="这像是把图缩小", doc="evaluation",page=1)
        first = self.model.propose_claim("evaluation","可能把潜空间当作缩略图","u1",context)
        stale = self.context()["dependency_stamp"]
        self.assertTrue(self.context()["active_claims"])
        updated = self.model.correct_claim("evaluation",first["id"],first["revision"],action="withdraw")
        self.assertEqual("withdrawn",updated["state"])
        self.assertFalse(self.model.dependencies_valid(stale,self.rooms,self.docs,now=NOW))
        self.assertFalse(self.context()["active_claims"])
        context["refs"]["u1"]["id"] = "second-message"
        self.assertIsNone(self.model.propose_claim("evaluation","再贴一次标签","u1",context))
        self.model.correct_claim("evaluation",first["id"],updated["revision"],action="forget")
        self.assertEqual([],self.context(outgoing=False)["claims"])
        self.assertFalse(self.rooms["evaluation"]["proof"])

    def test_open_ended_capability_reuses_a_unique_published_goal(self):
        graph = _graph("evaluation","潜空间去噪")
        graph["nodes"][0].update(summary="在低维特征表示中执行迭代去噪，再由解码器重建图像。",
                                 goal="能解释计算位置数与端到端延迟的差异")
        self.publish("evaluation","v2",graph)
        self.model.set_intent("evaluation","介绍潜空间去噪，准备面试","session",0)
        context = self.context("evaluation", question="潜空间去噪为什么节省计算？")
        self.assertTrue(context["capability"].startswith("apply:local:"))
        self.assertIn("能解释计算位置数与端到端延迟的差异",context["unknowns"])
        self.assertFalse(context["local_evidence"])
        self.assertFalse(context["related_experience"])
        gap = self.model.gaps("evaluation",self.rooms["evaluation"],self.docs,graph,now=NOW)
        self.assertEqual(dict(doc="evaluation",page=1,uid="evaluation-p1"), gap["suggested"])
        graph["nodes"][0]["id"] = "new-node-after-reparse"
        self.publish("evaluation","v3",graph)
        self.assertEqual(context["capability"],self.context("evaluation")["capability"])

    def test_corrected_text_keeps_its_page_and_roles(self):
        context = self.context()
        context["refs"]["u1"] = dict(kind="statement",id="first",quote="它像一张缩略图",
                                       doc="evaluation",page=1,version=1)
        claim = self.model.propose_claim("evaluation","可能把比喻理解为定义","u1",context)
        correction = self.model.correct_claim("evaluation",claim["id"],claim["revision"],
                                              text="这里只是在打比方",action="edit")
        self.assertEqual(("evaluation",1),(correction["doc"],correction["page"]))
        self.assertEqual([{"text":"这里只是在打比方","status":"本人更正"}],
                         self.context()["learner_corrections"])
        self.assertFalse(self.context()["active_claims"])
        self.docs["evaluation"]["version"] = 2
        self.assertFalse(self.context()["learner_corrections"])

    def test_intent_session_finish_restore_and_default(self):
        revision = self.model.set_intent("evaluation","长期练习模型评测","course",0)
        revision = self.model.set_intent("evaluation","这次速览论文","session",revision)
        reading = self.context()["intent"]
        self.assertEqual("session",reading["mode"])
        revision = self.model.set_intent("evaluation",mode="finish",revision=revision)
        self.assertTrue(self.context()["intent"]["finished"])
        self.assertFalse(self.model.gaps("evaluation",self.rooms["evaluation"],self.docs,
                                        self.graphs["evaluation"])["unknowns"])
        revision = self.model.set_intent("evaluation",mode="restore",revision=revision)
        self.assertEqual("长期练习模型评测",self.context()["intent"]["text"])
        revision = self.model.set_intent("evaluation",mode="default",revision=revision)
        self.assertEqual("material",self.context()["intent"]["mode"])
        with self.assertRaises(ValueError):
            self.model.set_intent("evaluation","过期改写","course",revision-1)

    def test_goal_presets_and_notes_are_kept_separately_on_legacy_profiles(self):
        self.db.execute("DROP TABLE lm_intent")
        self.db.execute("""CREATE TABLE lm_intent (
            course TEXT PRIMARY KEY, saved TEXT, session TEXT, revision INTEGER,
            finished INTEGER, use_default INTEGER)""")
        self.db.execute("INSERT INTO lm_intent VALUES('evaluation','熟悉分类指标','',7,0,0)")
        self.model.migrate()
        self.assertEqual(self.context()["intent"]["text"],"熟悉分类指标")

        revision = self.model.set_intent("evaluation","只看分类模型的指标","session",7,preset="overview")
        current = self.context()["intent"]
        self.assertEqual((current["selection"], current["text"]),("overview","快速读懂 · 只看分类模型的指标"))
        self.assertIn("主要结论",current["strategy"])
        self.assertIn("局限",current["finish_condition"])
        self.model.migrate()

        revision = self.model.set_intent("evaluation",mode="restore",revision=revision)
        self.assertEqual(self.context()["intent"]["text"],"熟悉分类指标")
        revision = self.model.set_intent("evaluation",mode="course",revision=revision,preset="exam")
        self.assertIn("复测",self.context()["intent"]["strategy"])
        self.assertEqual(self.context()["intent"]["text"],"考前复习")
        with self.assertRaises(ValueError):
            self.model.set_intent("evaluation",mode="course",revision=revision,preset="invalid")

    def test_index_replay_is_idempotent_preserves_intent_and_rolls_back(self):
        self.db.execute("BEGIN")
        self.submit("independent")
        self.assertEqual(1,self.db.execute("SELECT count(*) FROM lm_observation").fetchone()[0])
        self.db.rollback()
        self.assertEqual(0,self.db.execute("SELECT count(*) FROM lm_observation").fetchone()[0])
        self.model.sync_course("probability",self.rooms["probability"],self.docs)
        self.model.sync_course("probability",self.rooms["probability"],self.docs)
        self.model.set_intent("probability","考前复习","course",0)
        self.model.rebuild_evidence()
        self.model.sync_course("probability",self.rooms["probability"],self.docs)
        self.assertEqual(1,self.db.execute("SELECT count(*) FROM lm_observation").fetchone()[0])
        self.assertEqual("考前复习",self.model.intent_record("probability")[0])
        self.db.execute("DROP TABLE lm_observation")
        self.model.migrate()
        self.model.sync_course("probability",self.rooms["probability"],self.docs)
        self.assertEqual(1,self.db.execute("SELECT count(*) FROM lm_observation").fetchone()[0])
        self.assertEqual("考前复习",self.model.intent_record("probability")[0])
