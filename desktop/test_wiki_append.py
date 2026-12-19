from copy import deepcopy
import unittest
from unittest.mock import patch

from builder_fixture import LESSONS, respond
import course_author as author
from course_builder import edited, Session
from course_graph import build_graph
from wiki_append import integrate


def concept(key, label, doc, *aliases):
    return dict(id=key, label=label, aliases=list(aliases), chapter="案例",
                goal="解释" + label, summary=label + "的含义",
                refs=[dict(doc=doc, page=1, line=0, quote=label)])


def wiki(*nodes, **fields):
    return dict(mode="wiki", nodes=list(nodes), warnings=[], checked=[n["id"] for n in nodes],
                edges=[], corrections=[], **fields)


def edge(before, after, doc):
    return dict(before=before, after=after, reason="先修", doc=doc, page=2,
                ref=dict(doc=doc, page=2, line=0, quote="先修"))


class WikiAppendTests(unittest.TestCase):
    def test_genuine_author_result_replaces_first_local_index(self):
        docs = {str(i): ({"id": str(i), "name": name}, pages)
                for i, (name, pages) in enumerate(LESSONS)}
        graph = build_graph(docs.values())
        j = Session("demo", "stamp", {"model": "fixture"}, docs, [p for p, _ in docs.values()])
        nodes = [n for group in author.segments(j.rows()) for n in author.extract(group, "fixture", respond)]
        j.finish(author.combine(nodes, "fixture", respond))
        generated = edited(j.draft, {})
        self.assertEqual(integrate(graph, generated, list(docs)), generated)
        self.assertEqual(integrate({}, generated, list(docs)), generated)
        self.assertFalse(generated["edges"])

    def test_keep_hand_edits_references_corrections_and_order_without_mutation(self):
        a = concept("a", "自己改的名字", "x", "样本空间")
        a.update(edited=True, goal="原有目标")
        a["refs"][0]["corrected"] = True
        prior = wiki(a, concept("b", "联合概率", "x"), objective="期末目标",
                     pendingDocs=["pending", "y"], model="old")
        prior["corrections"] = [dict(doc="x", page=1, text="手写校读")]
        prior["edges"] = [dict(before="a", after="b", manual=True, suggested=True, reason="手动添加")]
        new = wiki(concept("c", "Sample space", "y"), concept("d", "联合概率", "y"),
                   concept("e", "条件概率", "y"), model="new", objective="本次目标")
        new["edges"] = [edge("d", "c", "y"), edge("d", "e", "y")]
        original = deepcopy((prior, new))
        combined = integrate(prior, new, ["y"])
        self.assertEqual((prior, new), original)
        self.assertEqual([n["id"] for n in combined["nodes"]], ["a", "b", "e"])
        self.assertEqual(combined["objective"], "期末目标")
        self.assertEqual(combined["pendingDocs"], ["pending"])
        self.assertEqual(combined["corrections"], prior["corrections"])
        first = combined["nodes"][0]
        self.assertEqual(first["label"], "自己改的名字")
        self.assertEqual(first["goal"], "原有目标")
        self.assertTrue(first["refs"][0]["corrected"])
        self.assertEqual([r["doc"] for r in first["refs"]], ["x", "y"])
        self.assertEqual(combined["edges"], [prior["edges"][0], edge("b", "e", "y")])
        self.assertIn("循环", combined["warnings"][0])
        self.assertEqual(combined["checked"], ["a", "b", "e"])

    def test_retain_local_nodes_and_limit_new_references_to_reviewed_lines(self):
        local = build_graph([({"id": "old"}, [["样本空间"], ["条件概率"]]),
                             ({"id": "new"}, [["条件概率"], ["联合概率"]])])
        generated = wiki(concept("c", "条件概率", "new"))
        generated["nodes"][0]["refs"][0]["line"] = 2
        combined = integrate(local, generated, ["new"])
        a, b = combined["nodes"]
        self.assertTrue(a["local"])
        self.assertEqual(a["summary"], a["refs"][0]["quote"])
        self.assertTrue(a["goal"] and a["chapter"])
        self.assertFalse(b.get("local"))
        self.assertEqual([(r["doc"], r["line"]) for r in b["refs"]], [("old", 0), ("new", 2)])
        self.assertEqual(combined["checked"], [b["id"]])
        self.assertTrue(edited(combined, {"edits": {a["id"]: {"goal": "能举例"}}}))

    def test_do_not_bridge_abbreviations_ambiguous_names_or_conflicting_scope(self):
        old = wiki(concept("a", "主成分分析", "x", "PCA"),
                   concept("b", "一般方差", "x", "样本方差"),
                   concept("c", "图网络", "x"), concept("d", "图网络", "x"))
        new = wiki(concept("e", "独立术语", "y", "PCA"),
                   concept("f", "一般方差", "y", "总体方差"),
                   concept("g", "图网络", "y"))
        merged = integrate(old, new, ["y"])
        self.assertEqual(len(merged["nodes"]), 7)

    def test_shared_alias_or_many_to_one_match_does_not_collapse_distinct_concepts(self):
        old = wiki(concept("a", "最小二乘拟合", "x", "拟合方法"),
                   concept("b", "墨西哥帽", "x", "小波核"),
                   concept("c", "高斯小波", "x"))
        new = wiki(concept("d", "正交拟合", "y", "拟合方法"),
                   concept("e", "小波核", "y", "高斯小波"))
        self.assertEqual(len(integrate(old, new, ["y"])["nodes"]), 5)

    def test_invalid_sources_duplicate_ids_and_course_wide_limits(self):
        old = wiki(concept("a", "样本空间", "x"))
        new = wiki(concept("b", "联合概率", "y"), concept("c", "条件概率", "y"))
        for limit in ("MAX_REFS", "MAX_NODES"):
            with patch("wiki_append." + limit, 2), self.assertRaises(ValueError):
                integrate(old, new, ["y"])
        with self.assertRaises(ValueError):
            integrate(old, new, ["other"])
        new["edges"].append(edge("b", "c", "x"))
        with self.assertRaises(ValueError):
            integrate(old, new, ["y"])
        with self.assertRaises(ValueError):
            integrate(old, wiki(concept("a", "新术语", "y")), ["y"])
