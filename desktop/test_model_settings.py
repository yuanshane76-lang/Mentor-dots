import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from model_settings import ModelSettings


class NoLookup(dict):
    def get(self, *args, **kwargs):
        raise AssertionError("isolated windows must not inspect the environment")


class ModelSettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "profile"
        self.path = self.home / "model-settings.json"
        self.env = {}
        self.settings = self.reopen()

    def reopen(self):
        return ModelSettings(self.home, environ=self.env)

    def test_clean_start_no_credential_or_file(self):
        state = self.settings.public()
        self.assertEqual((state["provider"], state["model"]), ("deepseek", "deepseek-flash"))
        self.assertEqual(state["providers"]["aliyun"]["models"], ["qwen-plus", "qwen-flash"])
        self.assertFalse(state["enabled"])
        self.assertFalse(state["configured"])
        self.assertIsNone(self.settings.active())
        self.assertFalse(self.home.exists())

    def test_environment_priority_persistent_off_and_clear(self):
        self.env.update(DEEPSEEK_API_KEY="one", DSKEY="two", DASHSCOPE_API_KEY="three")
        self.assertEqual(self.settings.active().key, "one")
        del self.env["DEEPSEEK_API_KEY"]
        self.assertEqual(self.settings.active().key, "two")
        state = self.settings.update({"enabled": False})
        self.assertTrue(state["configured"])
        self.assertIsNone(self.reopen().active())
        self.assertNotIn("two", self.path.read_text())
        self.assertNotIn("three", self.path.read_text())
        self.settings.update({"provider": "aliyun", "enabled": True})
        self.assertEqual(self.reopen().active().key, "three")
        self.settings.update({"clearKey": True})
        self.assertIsNone(self.reopen().active())
        self.assertEqual(self.reopen().public()["providers"]["aliyun"]["source"], "none")
        self.settings.update({"useEnv": True})
        self.assertEqual(self.reopen().active().key, "three")

    def test_only_dashscope_configured_uses_official_endpoint(self):
        self.env["DASHSCOPE_API_KEY"] = "fixture-aliyun"
        active = self.settings.active()
        self.assertEqual((active.provider, active.model), ("aliyun", "qwen-plus"))
        self.assertEqual(active.endpoint, "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions")
        self.settings.update({"provider": "deepseek"})
        self.assertIsNone(self.settings.active())

    def test_isolated_instance_never_touches_disk_or_environment(self):
        isolated = ModelSettings(self.home, enable=False, environ=NoLookup())
        with patch.object(Path, "open", side_effect=AssertionError("disk access")):
            state = isolated.public()
            self.assertTrue(state["isolated"])
            self.assertFalse(state["enabled"])
            self.assertIsNone(isolated.active())
            with self.assertRaises(ValueError):
                isolated.update({"enabled": True})
        self.assertFalse(self.home.exists())

    def test_reject_untrusted_settings_before_writing(self):
        self.env.update(DEEPSEEK_API_KEY="fixture-preferred", DSKEY="fixture-secret-local")
        for payload in ({"provider": "untrusted"}, {"endpoint": "https://example.invalid"},
                        {"model": "not a name"}, {"model": "sk-synthetic"},
                        {"model": "fixture-secret-local"}, {"model": "a" * 40},
                        {"enabled": "false"}, {"clearKey": 1}, {"model": ["foo"]},
                        {"apiKey": "fixture-secret\r\nX-Header:test"},
                        {"apiKey": "fixture-secret", "clearKey": True},
                        {"apiKey": "fixture-secret", "model": "fixture-secret"}):
            with self.subTest(field=next(iter(payload))):
                with self.assertRaises(ValueError) as error:
                    self.settings.update(payload)
                self.assertNotIn("fixture-secret", str(error.exception))
                self.assertFalse(self.path.exists())

    def test_corrupt_preferences_block_env_fallback_and_overwrite(self):
        self.env["DSKEY"] = "fixture-default"
        self.home.mkdir()
        self.path.write_bytes(b"not json")
        self.assertTrue(self.settings.public()["error"])
        self.assertIsNone(self.settings.active())
        with self.assertRaises(ValueError):
            self.settings.update({"provider": "aliyun"})
        self.assertEqual(self.path.read_bytes(), b"not json")

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_real_dpapi_independent_secrets_custom_models_and_clear(self):
        self.env["DSKEY"] = "fixture-env"
        self.settings.update({"apiKey": "fixture-private-A", "model": "deepseek-v4-pro", "enabled": True})
        a = self.reopen().active()
        self.assertEqual(a.endpoint, "https://api.deepseek.com/chat/completions")
        self.assertEqual(a.key, "fixture-private-A")
        self.assertNotIn(a.key, repr(a))
        with self.assertRaises(ValueError):
            self.settings.update({"provider": "aliyun", "model": a.key})
        self.settings.update({"provider": "aliyun", "apiKey": "fixture-private-B", "model": "qwen-custom-2.1"})
        state = self.reopen().update({"apiKey": ""})
        self.assertEqual(state["providers"]["aliyun"]["source"], "saved")
        self.assertEqual(state["model"], "qwen-custom-2.1")
        self.assertEqual(self.reopen().active().key, "fixture-private-B")
        self.assertNotIn("fixture-", json.dumps(state))
        self.assertNotIn("fixture-", self.path.read_text())
        self.settings.update({"provider": "deepseek", "clearKey": True, "enabled": False})
        self.assertEqual(self.reopen().active().key, "fixture-private-B")
        self.assertEqual(self.reopen().public()["providers"]["deepseek"]["model"], "deepseek-v4-pro")
        self.assertFalse(self.reopen().public()["providers"]["deepseek"]["configured"])
        with self.assertRaisesRegex(ValueError, "环境变量"):
            self.settings.update({"provider": "aliyun", "useEnv": True})
        self.assertEqual(self.reopen().active().key, "fixture-private-B")

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_provider_binding_and_recover_after_decryption_failure(self):
        self.env["DSKEY"] = "fixture-fallback"
        self.settings.update({"provider": "aliyun", "apiKey": "fixture-ali", "enabled": True})
        data = json.loads(self.path.read_text())
        data["providers"]["deepseek"]["secret"] = data["providers"]["aliyun"]["secret"]
        data["provider"] = "deepseek"
        self.path.write_text(json.dumps(data))
        self.assertIsNone(self.reopen().active())
        self.assertTrue(self.settings.public()["error"])
        self.assertFalse(self.settings.update({"enabled": False})["enabled"])
        self.settings.update({"apiKey": "fixture-new"})
        self.assertIsNone(self.reopen().active())
        self.settings.update({"enabled": True})
        self.assertEqual(self.reopen().active().key, "fixture-new")
        self.settings.update({"provider": "aliyun"})
        self.assertEqual(self.reopen().active().key, "fixture-ali")

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_failed_encryption_or_replace_leaves_no_partial_files(self):
        self.settings.update({"apiKey": "fixture-original", "enabled": True})
        before = self.path.read_bytes()
        for target in ("win32crypt.CryptProtectData", "model_settings.os.replace"):
            with patch(target, side_effect=OSError("fixture-private")):
                with self.assertRaises(ValueError) as error:
                    self.settings.update({"apiKey": "fixture-private"})
            self.assertNotIn("fixture-private", str(error.exception))
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(list(self.home.iterdir()), [self.path])


if __name__ == "__main__":
    unittest.main()
