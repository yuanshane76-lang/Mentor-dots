"""Exercise the real desktop bridge and request builder without any HTTP traffic."""
import io
import json
import tempfile
import unittest
from datetime import datetime
from functools import partial
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import app
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import populate


DEEPSEEK = "https://api.deepseek.com/chat/completions"
ALIYUN = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"


class ModelRoutes(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(app, "ModelSettings", partial(ModelSettings, environ={})))
        self.connect = self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("no network")))
        opener = self.enterContext(patch("app.urllib.request.build_opener"))
        self.opener = opener
        self.http = opener.return_value.open
        self.http.side_effect = lambda *args, **kwargs: self.response("OK")
        self.api = Desktop(self.home)

    def tearDown(self):
        self.connect.assert_not_called()

    @staticmethod
    def response(text):
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": text}}]}).encode())

    def options(self):
        return self.api.desk("modelOptions", {})

    def change(self, **changes):
        state = self.api.desk("modelChange", dict(changes=changes, revision=self.options()["status"]["revision"]))
        self.assertNotIn("error", state)
        self.assertNotIn("fixture-private", str(state))
        return state["status"]["revision"]

    def course(self):
        self.api._school.simulated_time = datetime(2027, 1, 4, 18)
        k = populate(self.api, self.api._school.simulated_time)
        ref = self.api.desk("get", {"k": k})["rooms"][k]["next"]
        return dict(k=k, doc=ref["doc"], page=ref["page"], question="已知条件是什么意思？")

    def test_switch_and_disable_use_fixed_probe_only(self):
        self.assertFalse(self.options()["settings"]["configured"])
        self.assertIn("error", self.api.desk("probeModel", self.api.model_status()))
        for name, url, model in (("deepseek", DEEPSEEK, "deepseek-flash"), ("aliyun", ALIYUN, "qwen-plus")):
            key = "fixture-private-" + name
            version = self.change(provider=name, apiKey=key, enabled=True)
            self.assertEqual(self.api.model_status()["model"], model)
            result = self.api.desk("probeModel", dict(revision=version, model="other", endpoint="https://example.invalid",
                                                        messages=[dict(role="user", content="不应发送的材料")]))
            self.assertEqual(result, {"ok": True})
            self.assertIsInstance(self.opener.call_args.args[0], app.NoRedirect)
            request = self.http.call_args.args[0]
            self.assertEqual(request.full_url, url)
            self.assertEqual(request.get_header("Authorization"), "Bearer " + key)
            self.assertEqual(request.get_header("Content-type"), "application/json")
            body = dict(model=model, stream=False, max_tokens=16, messages=[dict(role="user", content="请只回复 OK")])
            if name == "aliyun":
                body["enable_thinking"] = False
            else:
                body["thinking"] = {"type": "disabled"}
            self.assertEqual(json.loads(request.data), body)
            self.change(enabled=False)
            self.assertIn("error", self.api.desk("probeModel", self.api.model_status()))
            self.assertEqual(self.api.models(), [])
        self.assertEqual(self.http.call_count, 2)
        self.api = Desktop(self.home)
        self.assertFalse(self.options()["settings"]["enabled"])
        self.change(provider="deepseek", enabled=True)
        self.assertTrue(self.api.desk("probeModel", self.api.model_status())["ok"])
        self.assertEqual(self.http.call_args.args[0].get_header("Authorization"), "Bearer fixture-private-deepseek")
        self.change(clearKey=True)
        self.assertFalse(self.options()["settings"]["configured"])
        self.assertTrue(self.options()["settings"]["providers"]["aliyun"]["configured"])

    def test_same_model_new_service_or_key_invalidates_each_preview(self):
        self.change(enabled=True, provider="deepseek", model="qwen-plus", apiKey="fixture-private-A")
        args = self.course()
        k = args["k"]
        for text in ("1/2", "我除以了全班人数"):
            self.api._school.call("chat", dict(k=k, text=text))
        # Generic page questions are blocked during a live quiz. Use the
        # separate operations research class for that preview.
        rooms = self.api.desk("get", {"k": k})["rooms"]
        other = next(room for room in rooms if room not in ("home", k))
        ref = rooms[other]["next"]
        args = dict(k=other, doc=ref["doc"], page=ref["page"], question="怎样比较左右两个函数值？")
        for service, key in (("aliyun", "fixture-private-B"), ("aliyun", "fixture-private-C")):
            old = self.api.model_status()
            previews = [
                ("ai", args, self.api.desk("preview", args)),
                ("mapReview", dict(k=k, index=0), self.api.desk("mapPreview", dict(k=k))),
                ("stepCoach", dict(k=k), self.api.desk("stepPreview", dict(k=k))),
            ]
            new = self.change(provider=service, model=old["model"], apiKey=key)
            self.assertNotEqual(old["revision"], new)
            self.assertEqual(self.api.model_status()["model"], old["model"])
            for operation, params, preview in previews:
                with self.subTest(service=service, operation=operation):
                    self.assertIn("consent", preview)
                    reply = self.api.desk(operation, dict(params, consent=preview["consent"]))
                    self.assertIn("error", reply)
            self.assertIn("error", self.api.desk("probeModel", old))
            self.assertIn("error", self.api.desk("modelChange", dict(revision=old["revision"], changes={"enabled": False})))
            self.http.assert_not_called()
        fresh = self.api.desk("preview", args)
        self.assertNotIn("error", self.api.desk("ai", dict(args, consent=fresh["consent"])))
        self.http.assert_called_once()
        req = self.http.call_args.args[0]
        self.assertEqual(req.full_url, ALIYUN)
        self.assertEqual(req.get_header("Authorization"), "Bearer fixture-private-C")
        self.assertEqual(json.loads(json.loads(req.data)["messages"][1]["content"]), fresh["context"])

    def test_material_page_and_plan_require_current_model_revision(self):
        args = self.course()
        plan = self.api._library.get(args["doc"])
        old = self.change(provider="deepseek", model="qwen-plus", enabled=True, apiKey="fixture-private-A")
        current = self.change(provider="aliyun", model="qwen-plus", apiKey="fixture-private-B")
        page = dict(id=plan["id"], page=args["page"], goal="自测", question=args["question"])
        update = dict(id=plan["id"], version=plan["version"])
        for operation, params in (("coach", page), ("ai", update)):
            self.assertIn("error", self.api.library(operation, params))
            self.assertIn("error", self.api.library(operation, dict(params, modelRevision=old)))
        self.http.assert_not_called()
        self.assertEqual(self.api._library.get(plan["id"]), plan)
        self.assertEqual(self.api.library("coach", dict(page, modelRevision=current)), {"value": "OK"})
        tasks = [dict(index=i+1, title="自测", detail="举一个例子") for i in range(len(plan["tasks"]))]
        self.http.side_effect = lambda *a, **kw: self.response(json.dumps(dict(tasks=tasks)))
        result = self.api.library("ai", dict(update, modelRevision=current))
        self.assertNotIn("error", result)
        saved = self.api._library.get(plan["id"])
        self.assertTrue(saved["ai"])
        self.assertEqual(saved["version"], plan["version"] + 1)
        self.assertEqual(self.http.call_count, 2)
        body = json.loads(self.http.call_args.args[0].data)
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertIs(body["enable_thinking"], False)
        self.assertNotIn("thinking", body)

    def test_settings_changed_in_flight_discard_reply_and_leave_plan_untouched(self):
        args = self.course()
        version = self.change(provider="deepseek", apiKey="fixture-private-A", enabled=True)
        plan = self.api._library.get(args["doc"])

        def switch(*a, **kw):
            self.change(apiKey="fixture-private-B")
            return self.response("本次结果不应被采用")

        self.http.side_effect = switch
        result = self.api.library("ai", dict(id=plan["id"], version=plan["version"], modelRevision=version))
        self.assertIn("未采用", result["error"])
        self.assertEqual(self.api._library.get(plan["id"]), plan)
        self.http.assert_called_once()

    def test_remote_errors_redact_credentials_and_bodies(self):
        marker = "fixture-private-error"
        revision = self.change(provider="aliyun", enabled=True, apiKey=marker)
        for issue in (HTTPError(ALIYUN, 401, marker, {}, io.BytesIO(marker.encode())),
                      TimeoutError(marker), io.BytesIO(marker.encode()), self.response(None)):
            self.http.side_effect = [issue]
            result = self.api.desk("probeModel", {"revision": revision})
            self.assertEqual(set(result), {"error"})
            self.assertNotIn(marker, result["error"])
            self.assertNotIn(ALIYUN, result["error"])
            if isinstance(issue, HTTPError):
                self.assertIn("密钥", result["error"])
        self.assertNotIn(marker, str(self.options()))

    def test_isolated_window_cannot_use_previously_saved_credentials(self):
        self.change(provider="aliyun", enabled=True, apiKey="fixture-private-A")
        self.api = Desktop(self.home, enable=False)
        self.assertTrue(self.options()["settings"]["isolated"])
        status = self.api.model_status()
        self.assertFalse(status["model"])
        self.assertIn("error", self.api.desk("probeModel", status))
        self.assertIn("error", self.api.desk("modelChange", dict(changes={"enabled": True}, revision=status["revision"])))
        self.http.assert_not_called()


if __name__ == "__main__":
    unittest.main()
