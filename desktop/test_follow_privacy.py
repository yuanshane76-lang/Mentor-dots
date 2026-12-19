"""Permissions and race checks. All window identities and pixels here are fixtures."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import follow
from desktop import Desktop
from sample_course import populate


class WindowConsent(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app=Desktop(Path(temp.name),False)
        self.key=populate(self.app,datetime.now())
        rooms=self.app._school.call()["rooms"]
        self.other=next(k for k in rooms if k not in ("home",self.key))
        self.doc=rooms[self.key]["ids"][0]
        self.primary=(101,201,"第一份示例课件.pptx")
        self.secondary=(102,202,"第二份示例课件.pptx")
        self.rows={101:self.primary,102:self.secondary}
        self.watch=self.app._watch
        def mock(*args,**kw):
            obj=patch(*args,**kw)
            self.addCleanup(obj.stop)
            return obj.start()
        self.choices=mock("desktop.choices",return_value=[self.primary,self.secondary])
        mock("follow.identity",side_effect=self.rows.get)
        mock("follow.gui.IsWindow",return_value=True)
        mock("follow.gui.IsIconic",return_value=False)
        self.foreground=mock("follow.ctypes.windll.user32.GetForegroundWindow",return_value=101)
        self.grab=mock("follow.grab",return_value=object())
        self.ocr=mock("follow.recognize",return_value="已知 B 已发生，只在满足 B 的人里面计算比例")

    def request(self):
        return {"k":self.key,"doc":self.doc,"index":0,"grant":self.app.desk("windows",{"k":self.key})["grant"]}

    def test_grant_is_bound_to_the_snapshot(self):
        old=self.request()
        self.choices.return_value=[self.secondary,self.primary]
        self.request()
        self.assertEqual(self.app.desk("followStart", old)["watch"]["title"],self.primary[2])
        self.assertIn("error",self.app.desk("followStart",old))
        self.assertEqual(self.watch.session["row"],self.primary)
        self.grab.assert_not_called()

    def test_invalid_index_expired_and_cross_subject(self):
        for bad in [{"index":-1},{"index":True},{"index":2},{"k":self.other},
                    {"doc":"unrelated"},{"grant":"not-issued"}]:
            with self.subTest(bad=bad):
                self.assertIn("error",self.app.desk("followStart",dict(self.request(),**bad)))
        with patch("desktop.time.monotonic",return_value=500):
            expired=self.request()
        with patch("desktop.time.monotonic",return_value=621):
            self.assertIn("error",self.app.desk("followStart",expired))
        self.assertIsNone(self.watch.session)
        self.grab.assert_not_called()

    def test_stale_title_and_reused_handle(self):
        for row in [(101,201,"改名.pptx"),(101,209,self.primary[2])]:
            self.rows[101]=row
            self.assertIn("error",self.app.desk("followStart",self.request()))
            self.assertIsNone(self.watch.session)
        self.grab.assert_not_called()

    def test_revocation_and_session_loss(self):
        self.app.desk("followStart",self.request())
        self.foreground.return_value=0
        self.assertIsNone(self.watch.step())
        self.assertIsNone(self.watch.session)
        self.foreground.return_value=101
        self.app.desk("followStart",self.request())
        stale=self.request()
        self.app.desk("stop",{})
        self.assertIn("error",self.app.desk("followStart",stale))
        self.assertIsNone(self.watch.step())
        self.grab.assert_not_called()

    def test_revoked_during_capture_or_ocr(self):
        self.app.desk("followStart",self.request())
        self.grab.side_effect=lambda _: self.watch.stop()
        self.assertIsNone(self.watch.step())
        self.ocr.assert_not_called()
        self.grab.side_effect=None
        self.app.desk("followStart",self.request())
        self.assertIsNone(self.watch.step())
        self.assertEqual(self.watch.session["candidate"],1)
        async def revoke(_):
            self.watch.stop()
            return "已知 B 已发生，只在满足 B 的人里面计算比例"
        self.ocr.side_effect=revoke
        self.assertIsNone(self.watch.step())
        self.assertIsNone(self.watch.session)

    def test_only_consented_window_captured(self):
        self.app.desk("followStart",self.request())
        self.app.desk("hold",{})
        self.assertIsNone(self.watch.step())
        self.grab.assert_not_called()
        self.app.desk("hold",{})
        self.assertIsNone(self.watch.step())
        self.assertEqual(self.watch.step()["page"],1)
        self.rows[101]=(101,201,"标题改变.pptx")
        self.assertIsNone(self.watch.step())
        self.assertIsNone(self.watch.session)
        self.assertEqual([c.args[0] for c in self.grab.call_args_list],[101,101])
