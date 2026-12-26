"""Run a course Dot through OpenMausBot and MCP against a fixture provider."""
import base64
from dataclasses import replace
from datetime import datetime
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import app
from builder_fixture import LESSONS, respond
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import deck
from test_learning_model_flow import FixtureProvider, SOURCE, tool


@unittest.skipUnless(SOURCE, "OpenMausBot runtime unavailable")
class PreparationAgentTests(unittest.TestCase):
    def test_dot_reads_tool_feedback_and_publishes_unapproved_draft(self):
        provider = FixtureProvider()
        self.addCleanup(provider.close)
        provider.extend(
            tool("draft_learning_plan"), tool("review_materials", batches=1),
            tool("review_materials", batches=1), tool("build_knowledge_graph"),
            tool("build_learning_profile"),
            tool("draft_learning_plan", units=[dict(title="第一组",outcome="举一个例子。",topics=[999])]),
            tool("draft_learning_plan", units=[dict(title="先弄懂样本空间",outcome="列出一次试验的所有结果。",topics=[1]),
                                                dict(title="再计算事件概率",outcome="用手头的表说明事件怎样发生。",topics=[2])]),
            "这节先从第一个概念开始，课表等你确认。",
        )
        home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(app, "ModelSettings", partial(ModelSettings, environ={"DSKEY": "fixture"})))
        self.enterContext(patch("app.infer", side_effect=lambda connection,payload: respond(payload)))
        api = Desktop(home)
        api._bots.worker.source = Path(SOURCE).resolve()
        self.addCleanup(api._bots.close)
        api._connection = replace(api._connection, endpoint=provider.endpoint)
        api._school.simulated_time = datetime(2028, 1, 4, 12)
        ids = []
        for name, slides in LESSONS:
            api._library.chunk(base64.b64encode(deck(slides)),True)
            doc = api._library.ingest(name+".pptx", dict(goal="points",minutes=45,start="2028-01-04"))
            ids.append(doc["id"])
        with patch("desktop.spawn") as launch:
            state = api.desk("enroll", dict(name="概率", ids=ids, quick=True, cloud=True,
                                          modelRevision=api.model_status()["revision"]))
        self.assertNotIn("error", state)
        task, *args = launch.call_args.args
        task(*args)
        key = state["selected"]
        finished = api.desk("get", {"k": key})
        room = finished["rooms"][key]
        self.assertEqual(room["preparation"]["phase"], "ready", room["preparation"].get("reason"))
        self.assertIn("等你确认", room["preparation"]["summary"])
        self.assertEqual(room["outline"]["mode"], "wiki")
        self.assertTrue(finished["proposal"]["plan"])
        self.assertFalse(finished["plan"])
        self.assertFalse(room["proof"])
        graph = api.desk("courseMap", {"k": key})["graph"]
        self.assertEqual([unit["title"] for unit in graph["studyPath"]], ["先弄懂样本空间", "再计算事件概率"])
        self.assertEqual(next(node["label"] for node in graph["nodes"] if node["id"] == graph["studyPath"][0]["topics"][0]),
                         "样本空间")
        self.assertEqual(len(provider.requests), 8)
        self.assertIn("请先调用 build_learning_profile", str(provider.requests[1]["messages"][-1]))
        self.assertIn("编号需要来自本轮课程本体返回的清单", str(provider.requests[-2]["messages"][-1]))
        self.assertFalse(provider.errors or provider.moves)
        self.assertFalse(api._bots.worker.bridge.turns)
        self.assertFalse(api._bots.worker.bridge.mcp)
