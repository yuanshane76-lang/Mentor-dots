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


class SlideMatching(unittest.TestCase):
    def test_partial_ocr_matches_only_without_competition(self):
        # Eight consecutive characters give six trigrams on a twenty-trigram
        # slide. The absolute score (1.34) alone would reject this case.
        page="中国大学生学习时间管理任务安排和考试时间计划"
        query="中国大学生学习时"
        self.assertEqual(len(follow.grams(page)),20)
        self.assertEqual(len(follow.grams(query)),6)
        self.assertEqual(follow.locate(query,[[page],["条件概率与样本空间"]]),1)
        self.assertIsNone(follow.locate(query[:-1],[[page]]))
        self.assertIsNone(follow.locate(query,[[page+"额外文字"]]))
        self.assertIsNone(follow.locate(query+"无关窗口界面和其他应用程序的目录栏",[[page]]))

    def test_common_heading_cannot_win_by_shorter_body(self):
        heading="中国大学生学习时间管理"
        pages=[[heading],[heading,"这是其他章节的正文，长度明显多于上一页，只读到页眉不应跳转"]]
        self.assertIsNone(follow.locate(heading,pages))
        self.assertIsNone(follow.locate(heading,[pages[0],pages[0]]))
        self.assertIsNone(follow.locate("第一节课",pages))

    def test_two_distinctive_pages_require_manual_choice(self):
        left="中国大学生学习时间管理"
        right="条件概率和样本空间计算"
        self.assertIsNone(follow.locate(left+" "+right,[[left],[right]]))
        self.assertEqual(follow.locate(left,[[left],[right]]),1)
        self.assertEqual(follow.locate(right,[[left],[right]]),2)

    def test_weak_secondary_candidate_blocks_recovery(self):
        left="abcdefgh"+"ijklmnopqrstuv"
        right="1234567890uvwxyz987654321"
        self.assertIsNone(follow.locate("abcdefgh123456",[[left],[right]]))
