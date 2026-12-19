"""Model suggestions never mutate the learning ledger or authorize another request."""
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from desktop import Desktop
import sample_course


class StepAdvice(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.api=Desktop(Path(tmp.name),False)
        sample_course.begin(self.api)
        self.api._model='simulated'
        self.k=self.api._last
        self.call("chat",text="1/2")
        self.call("chat",text="我除以了全班人数")
    def call(self,op,**kw):
        return self.api.desk(op,dict(k=self.k,**kw))
    def test_once_and_minimal(self):
        before=self.call("get")['rooms'][self.k]
        p=self.call("stepPreview")
        self.assertEqual(set(p["context"]),{"题目","学生说明"})
        self.assertNotIn('运筹学',str(p))
        with patch('app.infer',return_value=json.dumps(dict(kind="denominator",evidence="全班人数"))) as spy:
            self.assertIn("error",self.call('stepCoach',consent="invalid"))
            spy.assert_not_called()
            a=self.call("stepCoach",consent=p['consent'])
            self.assertIn("范围",a["question"])
            self.assertEqual(a['quote'],"全班人数")
            self.assertEqual(json.loads(spy.call_args.args[1]["messages"][-1]["content"]),p["context"])
            self.assertIn("error",self.call("stepCoach",consent=p['consent']))
            self.assertEqual(spy.call_count,1)
        self.assertEqual(self.call("get")['rooms'][self.k],before)
    def test_context_change(self):
        p=self.call("stepPreview")
        self.call("chat",text="我是按全部数据计算的")
        with patch("app.infer") as spy:
            self.assertIn("error",self.call("stepCoach",consent=p["consent"]))
            spy.assert_not_called()
    def test_timeout_no_leak(self):
        for response in (TimeoutError("network"), '{"kind":"typo","evidence":"不存在的原话","answer":"3/17"}','{}'):
            p=self.call('stepPreview')
            with patch("app.infer",side_effect=[response]):
                a=self.call("stepCoach",consent=p["consent"])
                self.assertNotIn("3/17",str(a))
                self.assertFalse(a["quote"])
                self.assertTrue(self.call("get")["rooms"][self.k]["quiz"])
    def test_demo_cannot_enable_cloud(self):
        self.api._model=''
        p=self.call("stepPreview")
        with patch('app.infer') as spy:
            self.assertIn("error",self.call("stepCoach",consent=p['consent']))
            self.assertIn("error", self.api.library("import",dict(cloud=True)))
            spy.assert_not_called()
