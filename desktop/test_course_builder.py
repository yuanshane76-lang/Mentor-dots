"""Run the public Desktop bridge against a real isolated school and simulated replies."""
import base64
from collections import Counter
from functools import partial
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app
from builder_fixture import respond, seed
from desktop import Desktop
from model_settings import ModelSettings
from test_document_edges import mixed_pdf


class CourseBuilderTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = {"DSKEY": "fixture-text", "DASHSCOPE_API_KEY": "fixture-vision"}
        self.enterContext(patch.object(app, "ModelSettings", partial(ModelSettings, environ=self.env)))
        self.net = self.enterContext(patch("socket.create_connection", side_effect=AssertionError("no network")))
        self.upload = self.enterContext(patch("materials.cloud_parse", side_effect=AssertionError("no upload")))
        self.model = self.enterContext(patch.object(app, "infer", side_effect=self.reply))
        self.api = Desktop(self.path,local_testing=True)
        self.k = seed(self.api)

    def tearDown(self):
        self.net.assert_not_called()
        self.upload.assert_not_called()

    @staticmethod
    def reply(connection, payload):
        if payload["model"] == "qwen3-vl-plus":
            return json.dumps(dict(text="模型待核对的转写", uncertain="存在模糊字符"))
        return respond(payload)

    def call(self, op, **kwargs):
        # The JS caller sees a serialization, never mutable references to drafts.
        out = self.api.desk(op, {"k": self.k, **kwargs})
        return json.loads(json.dumps(out))

    def ok(self, op, **kwargs):
        result = self.call(op, **kwargs)
        self.assertNotIn("error", result, op + ": " + result.get("error", ""))
        return result

    def start(self, op="buildStart"):
        return self.ok(op, revision=self.ok("courseMap")["revision"])

    def run_args(self, session, index=0):
        return dict(token=session["token"], ticket=session["ticket"], index=index, objective="能区分分子和分母")

    def draft(self, session):
        for i in range(len(session["groups"]) + 1):
            result = self.ok("buildRun", **self.run_args(session, i))
        self.assertEqual(result["stage"], "edit")
        return result["draft"]

    def configure(self, **changes):
        return self.ok("modelChange", changes=changes, revision=self.api.model_status()["revision"])

    def test_consent_and_batch_order_cannot_be_replayed(self):
        view = self.ok("courseMap")
        self.assertIn("error", self.call("buildStart", revision="wrong"))
        previous = self.start()
        current = self.start()
        self.assertEqual(len(current["groups"]), 2)
        self.assertNotIn("fixture-", str(current))
        self.assertIn("error", self.call("buildRun", **self.run_args(previous)))
        self.assertIn("error", self.call("buildApply", token=current["token"]))
        args = self.run_args(current)
        for changed in (dict(ticket=None), dict(ticket=previous["ticket"]), dict(index=1), dict(index=False),
                        dict(objective="长" * 501),dict(objective="https://example.invalid")):
            self.assertIn("error", self.call("buildRun", **{**args, **changed}))
        self.model.assert_not_called()
        first = self.ok("buildRun", **args)
        self.assertEqual((first["stage"], first["index"], first["calls"]), ("extract", 1, 2))
        self.assertIn("error", self.call("buildRun", **args))
        self.assertEqual(self.model.call_count, 2)
        self.assertEqual(self.ok("courseMap")["revision"], view["revision"])

    def test_provider_credentials_disable_and_material_changes_revoke_old_tickets(self):
        for change in (dict(apiKey="fixture-replaced"), dict(clearKey=True), dict(provider="aliyun"),
                       dict(enabled=False)):
            preview = self.start()
            self.configure(**change)
            self.assertIn("error", self.call("buildRun", **self.run_args(preview)))
        self.assertIn("error", self.call("buildRun", **self.run_args(self.start())))
        self.configure(enabled=True)
        preview = self.start()
        doc = self.api._library.get(preview["files"][0]["id"])
        result = self.api.library("delete", dict(id=doc["id"], version=doc["version"]))
        self.assertNotIn("error", result)
        self.assertIn("error", self.call("buildRun", **self.run_args(preview)))
        latest = self.start()
        self.ok("archive")
        self.assertIn("error", self.call("buildRun", **self.run_args(latest)))
        self.model.assert_not_called()

    def test_cancel_during_first_call_stops_review_and_remaining_batches(self):
        view = self.ok("courseMap")
        session = self.start()

        def cancel(connection, payload):
            self.assertIn("error", self.call("buildRun", **self.run_args(session)))
            self.ok("buildStop", token=session["token"])
            return respond(payload)

        self.model.side_effect = cancel
        self.assertIn("error", self.call("buildRun", **self.run_args(session)))
        self.assertIn("error", self.call("buildRun", **self.run_args(session, 1)))
        self.model.assert_called_once()
        self.assertEqual(self.ok("courseMap"), view)

    def test_retry_second_batch_does_not_repeat_accepted_first_batch(self):
        session = self.start()
        self.ok("buildRun", **self.run_args(session))
        self.model.side_effect = ValueError("模拟第二批暂不可用")
        self.assertIn("error", self.call("buildRun", **self.run_args(session, 1)))
        self.assertIn("error", self.call("buildRun", **self.run_args(session, 2)))
        self.model.side_effect = self.reply
        self.assertEqual(self.ok("buildRun", **self.run_args(session, 1))["stage"], "combine")
        draft = self.ok("buildRun", **self.run_args(session, 2))["draft"]
        self.assertEqual((len(draft["nodes"]), draft["calls"]), (4, 7))
        requests = [json.loads(c.args[1]["messages"][-1]["content"]) for c in self.model.call_args_list]
        self.assertEqual(Counter(r["stage"] for r in requests),
                         dict(extract=3, extract_review=2, combine=1, combine_review=1))
        self.assertEqual(requests[2], requests[3])
        self.assertNotEqual(requests[0]["lines"], requests[2]["lines"])
        self.assertIn("error", self.call("buildRun", **self.run_args(session, 2)))
        self.assertEqual(self.model.call_count, 7)

    def test_publish_validate_edits_preserve_citations_and_edit_again_offline(self):
        before = self.ok("courseMap")
        session = self.start()
        draft = self.draft(session)
        self.assertEqual(self.ok("courseMap"), before)
        self.assertEqual(len(draft["suggestions"]), 3)
        token = session["token"]
        node = draft["nodes"][0]
        key = node["id"]
        for bad in (dict(choices=[-1]), dict(choices=[True]), dict(edits={"unknown": {}}),
                    dict(edits={key: {"goal": " "}}),
                    dict(edits={n["id"]: dict(remove=True) for n in draft["nodes"]})):
            self.assertIn("error", self.call("buildApply", token=token, **bad))
        self.assertEqual(self.ok("courseMap"), before)
        edit = dict(label="样本空间与随机事件", refs=[dict(quote="伪造引文")])
        applied = self.ok("buildApply", token=token, edits={key: edit}, choices=[0])
        self.assertNotEqual(applied["revision"], before["revision"])
        self.assertIn("error", self.call("buildApply", token=token))
        self.assertIn("error", self.call("buildEdit", revision=before["revision"]))
        self.api = Desktop(self.path,local_testing=True)
        graph = self.ok("courseMap")["graph"]
        topic = graph["nodes"][0]
        self.assertEqual(topic["label"], edit["label"])
        self.assertIn(node["label"], topic["aliases"])
        self.assertEqual(topic["refs"], node["refs"])
        self.assertTrue(topic["edited"])
        self.assertEqual(graph["objective"], "能区分分子和分母")
        self.assertEqual(len(graph["edges"]), 1)
        self.assertTrue(graph["edges"][0]["suggested"])
        self.configure(enabled=False)
        again = self.start("buildEdit")
        self.assertTrue(again["editing"])
        self.assertEqual(len(again["draft"]["suggestions"]), 1)
        self.ok("buildApply", token=again["token"], edits={key: dict(summary="课内例题已核对")}, choices=[])
        saved = self.ok("courseMap")["graph"]
        self.assertEqual(saved["nodes"][0]["summary"], "课内例题已核对")
        self.assertEqual(saved["edges"], [])
        self.assertEqual(self.model.call_count, 6)

    def visual_course(self):
        with patch("follow.recognize", return_value="本地 OCR 占位"):
            self.api._library.chunk(base64.b64encode(mixed_pdf()), True)
            doc = self.api._library.ingest("公式课件.pdf", dict(goal="points", minutes=30, start="2027-01-01"))
        self.k = self.ok("enroll", k="home", ids=[doc["id"]], name="公式核对")["selected"]
        return doc["id"]

    def test_vision_sends_exactly_one_authorized_page_then_edit_and_undo(self):
        doc = self.visual_course()
        session = self.start()
        token = session["token"]
        self.assertTrue(any(f["page"] == 4 for f in session["flags"]))
        self.assertIn("error", self.call("buildPage", token=token, doc="foreign", page=1))
        self.assertIn("error", self.call("buildPage", token=token, doc=doc, page=6))
        old = self.ok("buildPage", token=token, doc=doc, page=2)
        page = self.ok("buildPage", token=token, doc=doc, page=4)
        self.assertEqual(page["model"], "qwen3-vl-plus")
        self.assertIn("error", self.call("buildRead", token=token, picture=old["picture"]))
        self.model.assert_not_called()
        read = self.ok("buildRead", token=token, picture=page["picture"], image="https://example.invalid")
        self.assertIn("存", read["uncertain"])
        self.assertIn("error", self.call("buildRead", token=token, picture=page["picture"]))
        self.model.assert_called_once()
        route, payload = self.model.call_args.args
        self.assertEqual((route.provider, route.model, route.key), ("aliyun", "qwen3-vl-plus", "fixture-vision"))
        self.assertEqual(self.api.model_status()["providerLabel"], "DeepSeek")
        parts = payload["messages"][0]["content"]
        self.assertEqual([p["image_url"]["url"] for p in parts if p["type"] == "image_url"], [page["image"]])
        self.assertNotIn(doc, str(payload))
        corrected = self.ok("buildCorrect", token=token, picture=read["picture"], text="方差\n方差衡量离散程度。")
        self.assertNotEqual(corrected["ticket"], session["ticket"])
        self.assertIn("方差衡量离散程度", str(corrected["groups"]))
        self.assertNotIn("模型待核对的转写", str(corrected["groups"]))
        self.assertNotIn("方差", str(self.api._library.source(doc, 4)["lines"]))
        self.assertIn("error", self.call("buildRun", **self.run_args(session)))
        again = self.ok("buildPage", token=token, doc=doc, page=4)
        undo = self.ok("buildCorrect", token=token, picture=again["picture"], text="")
        self.assertEqual(undo["corrected"], [])
        self.assertEqual(undo["groups"], session["groups"])
        self.assertIn("error", self.call("buildRun", **self.run_args(corrected)))
        self.model.assert_called_once()

    def test_only_confirmed_page_text_reaches_the_wiki_and_source_remains_intact(self):
        doc = self.visual_course()
        original = self.api._library.source(doc, 4)["lines"]
        session = self.start()
        token = session["token"]
        page = self.ok("buildPage", token=token, doc=doc, page=4)
        self.ok("buildRead", token=token, picture=page["picture"])
        # Close the correction preview without accepting the model text.
        self.assertFalse(self.ok("buildPage", token=token, doc=doc, page=4)["correction"])
        old = self.draft(session)
        self.assertEqual(old["corrections"], [])
        self.ok("buildStop", token=token)
        session = self.start()
        token = session["token"]
        page = self.ok("buildPage", token=token, doc=doc, page=4)
        read = self.ok("buildRead", token=token, picture=page["picture"])
        text = "总体方差\n总体方差衡量离散程度。"
        accepted = self.ok("buildCorrect", token=token, picture=read["picture"], text=text)
        draft = self.draft(accepted)
        self.assertFalse(self.ok("courseMap")["graph"].get("corrections"))
        for call in self.model.call_args_list:
            route, payload = call.args
            if route.provider == "deepseek":
                self.assertNotIn("模型待核对的转写", str(payload))
                self.assertNotIn("data:image", str(payload))
        topic = next(n for n in draft["nodes"] if n["label"] == "总体方差")
        self.assertTrue(all(r["doc"] == doc and r["page"] == 4 and r["corrected"] for r in topic["refs"]))
        self.ok("buildApply", token=token, choices=[], edits={})
        self.api = Desktop(self.path,local_testing=True)
        saved = self.ok("courseMap")["graph"]
        self.assertEqual(saved["corrections"], [dict(doc=doc, page=4, text=text, append=False)])
        self.assertEqual(self.api._library.source(doc, 4)["lines"], original)

    def test_no_vision_fallback_and_no_use_after_route_change(self):
        doc = self.visual_course()
        session = self.start()
        args = dict(token=session["token"], doc=doc, page=4)
        preview = self.ok("buildPage", **args)
        self.configure(provider="aliyun", clearKey=True)
        self.assertIn("error", self.call("buildRead", token=session["token"], picture=preview["picture"]))
        self.configure(provider="deepseek", enabled=True)
        args["token"] = self.start()["token"]
        page = self.ok("buildPage", **args)
        self.assertTrue(page["image"])
        self.assertEqual(page["model"], "")
        self.assertIn("error", self.call("buildRead", token=args["token"], picture=page["picture"]))
        self.model.assert_not_called()

    def test_changed_revision_blocks_publication_even_without_desktop_revoke(self):
        session = self.start()
        self.draft(session)
        revision = self.ok("courseMap")["revision"]
        # Simulate another window committing a replacement without touching this job.
        after = self.api._school.call("resetMap", dict(k=self.k, revision=revision))
        self.assertNotEqual(after["revision"], revision)
        self.assertIn("error", self.call("buildApply", token=session["token"]))
        self.assertEqual(self.ok("courseMap")["revision"], after["revision"])


if __name__ == "__main__":
    unittest.main()
