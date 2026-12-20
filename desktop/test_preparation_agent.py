"""Run a course teacher through real Pi and the MCP pipe against a fixture provider."""
import base64
from dataclasses import replace
from datetime import datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import app
from builder_fixture import LESSONS, respond
from desktop import Desktop
from model_settings import ModelSettings
from pi_worker import AGENT
from sample_course import deck


@unittest.skipUnless(shutil.which("node") and (AGENT.parent/"node_modules").exists(), "Pi runtime unavailable")
class PreparationAgentTests(unittest.TestCase):
    def test_pi_reads_tool_feedback_and_publishes_unapproved_draft(self):
        moves = [
            ("draft_learning_plan", {}),
            ("review_materials", {"batches": 1}),
            ("review_materials", {"batches": 1}),
            ("build_knowledge_graph", {}),
            ("build_learning_profile", {}),
            ("draft_learning_plan", {}),
        ]
        requests = []

        class Provider(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(body)
                index = len(requests) - 1
                if index < len(moves):
                    name, arguments = moves[index]
                    delta = {"role": "assistant", "tool_calls": [{
                        "index": 0, "id": f"stage_{index}", "type": "function",
                        "function": {"name": name, "arguments": json.dumps(arguments)}
                    }]}
                    reason = "tool_calls"
                else:
                    delta = {"role": "assistant", "content": "这节先从第一个概念开始，课表等你确认。"}
                    reason = "stop"
                packet = {"id": "fixture", "object": "chat.completion.chunk", "created": 1,
                          "model": "deepseek-flash", "choices": [
                              {"index": 0, "delta": delta, "finish_reason": reason}]}
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(("data: " + json.dumps(packet) + "\n\ndata: [DONE]\n\n").encode())

        server = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(app, "ModelSettings", partial(ModelSettings, environ={"DSKEY": "fixture"})))
        self.enterContext(patch("app.infer", side_effect=lambda connection,payload: respond(payload)))
        api = Desktop(home)
        self.addCleanup(api._bots.close)
        api._connection = replace(api._connection, endpoint=f"http://127.0.0.1:{server.server_port}/v1/chat/completions")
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
        self.assertEqual(len(requests), 7)
        self.assertIn("请先调用 build_learning_profile", str(requests[1]["messages"][-1]))
        self.assertFalse(api._bots.worker.pending)
