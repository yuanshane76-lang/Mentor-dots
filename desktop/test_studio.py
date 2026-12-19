import tempfile
import unittest
from pathlib import Path
import app


class School(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.ui=app.Studio(self.path, enable=False)
        self.s=self.ui.action()

    def act(self,op,x=""):
        self.s=self.ui.action(op,x,self.s["qid"])

    def test_feedback(self):
        self.act("choose","L")
        self.assertEqual(self.s["hint"],1)
        self.act("probe","y")
        self.assertIn("再看",self.s["feedback"])
        self.act("probe","x")
        self.assertEqual(self.s,app.Studio(self.path,enable=False).action())
        self.act("choose","R")
        self.assertEqual(self.s["level"],2)
        self.act("new")
        self.act("choose","L")
        self.assertEqual(self.s["level"],3)

    def test_seven(self):
        for turn in range(1,8):
            self.assertEqual(self.s['spec']['turn'],turn)
            self.act("choose",app.check(self.s["spec"]))
            if turn<7:
                self.act("next")
        with self.assertRaises(ValueError):
            self.act("next")

    def test_hint(self):
        self.act("chat","为什么能复用")
        self.act("choose","R")
        self.assertEqual(self.s["status"],"assisted")

    def test_reveal(self):
        self.act("show")
        self.assertEqual(self.s["status"],"shown")
        with self.assertRaises(ValueError):
            self.act("choose","R")
        self.assertEqual(self.s["level"],1)

    def test_variants(self):
        for i in range(1,101):
            spec=app.exercise(i)
            self.assertEqual(app.check(spec),"L" if i%2 else "R")
            self.assertLess(max(app.point_data(spec)["curve"]),0)

    def test_rollback(self):
        with self.assertRaises(ValueError):
            self.ui.action("new","","not-a-valid-id")
        self.assertEqual(self.ui.action(),self.s)

    def test_rejected(self):
        self.ui._model="fixture"
        self.ui._reason=lambda *args:"0.5"
        self.act("new")
        self.assertEqual(self.s["spec"]["h"],.34)
        self.assertTrue(any("驳回" in r[2] for r in self.s["logs"]))


if __name__=="__main__":
    unittest.main()
