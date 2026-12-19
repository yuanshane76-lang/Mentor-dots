import base64
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from pptx import Presentation
from materials import Library, tasks_for, parse_mineru


class Materials(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.lib=Library(self.home)
        self.opts=dict(goal="auto", minutes=30,start="2026-12-17")
        deck=Presentation()
        for title,body in [("单峰函数","单峰性；判断区间"),("黄金分割法","试探点；例题一")]:
            slide=deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text=title
            slide.placeholders[1].text=body
        raw=io.BytesIO()
        deck.save(raw)
        self.data=base64.b64encode(raw.getvalue())
        self.id=self.store()["id"]

    def store(self):
        self.lib.chunk(self.data, True)
        return self.lib.ingest("运筹.pptx",self.opts)

    def change(self,op,**data):
        p=self.lib.get(self.id)
        self.lib.update(self.id,p["version"],op,data)
        return self.lib.get(self.id)

    def test_real_pptx(self):
        p=self.lib.get(self.id)
        self.assertEqual(p["goal"],"points")
        self.assertEqual([t["page"] for t in p["tasks"]],[1,1,1,2,2,2])
        self.assertEqual(self.lib.source(self.id,2)["lines"][0],"黄金分割法")
        self.assertTrue(self.store()["duplicate"])

    def test_manage(self):
        self.change("done",index=0)
        self.change("down",index=0)
        p=self.change("configure",goal="points",start="2027-01-01",minutes=20)
        self.assertTrue(Library(self.home).get(self.id)["tasks"][1]["done"])
        self.change("pause")
        with self.assertRaises(ValueError):
            self.change("done",index=1)
        self.change("pause")
        p=self.change("configure",goal="custom",custom="只学试探点",start=p["start"],minutes=20)
        self.assertEqual([t["title"] for t in p["tasks"]],["试探点"])
        self.change("add",index=1,title="验证",detail="复做",page=2,minutes=8)
        self.change("edit",index=1,title="再验证",detail="复做",page=2,minutes=8)
        self.change("remove",index=1)
        self.change("delete")
        self.assertFalse(self.lib.list())

    def test_invalid_model_preserves_original(self):
        before=self.lib.get(self.id)
        with self.assertRaises(ValueError):
            self.lib.update(self.id,1,"ai",{},lambda p,t:[])
        self.assertEqual(self.lib.get(self.id),before)

    def test_stale(self):
        self.change("done",index=0)
        with self.assertRaises(ValueError):
            self.lib.update(self.id,1,"remove",dict(index=0))

    def test_signed_upload(self):
        import urllib.request
        from materials import SignedUpload
        handler=SignedUpload()
        urllib.request.build_opener(handler)
        req=urllib.request.Request("https://example.org/file",data=b"pdf",method="PUT")
        handler.https_request(req)
        self.assertFalse(req.has_header("Content-type"))
        self.assertEqual(req.get_header("Content-length"),"3")

    def test_mineru_zip(self):
        data=io.BytesIO()
        with zipfile.ZipFile(data,"w") as z:
            z.writestr("test/content_list.json",json.dumps([
                dict(type="text",text="Introduction",page_idx=0),
                dict(type="table",table_body="<td>分数</td>",page_idx=1),
                dict(type="image",image_caption=["图 1"],page_idx=2)]))
        pages=parse_mineru(data.getvalue())
        self.assertEqual(pages,[["Introduction"],["分数"],["图 1"]])
        self.assertEqual(len(tasks_for(pages,"overview","")),4)
        self.assertEqual(len(tasks_for(pages,"exam","")),3)


if __name__=="__main__":
    unittest.main()
