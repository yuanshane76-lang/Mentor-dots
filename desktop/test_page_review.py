"""Only self-authored in-memory documents and temporary local storage."""
import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from materials import Library
from page_review import inspect_page, parse_vision, render_page, vision_payload
from test_document_edges import mixed_pdf


class PageReview(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.lib = Library(home)
        self.enterContext(patch("follow.recognize", return_value="合成 OCR 文字"))
        self.upload = self.enterContext(patch("materials.cloud_parse", side_effect=AssertionError("no upload")))
        self.socket = self.enterContext(patch("socket.create_connection", side_effect=AssertionError("no network")))

    def tearDown(self):
        self.socket.assert_not_called()
        self.upload.assert_not_called()

    def doc(self, data, ext):
        self.lib.chunk(base64.b64encode(data), True)
        return self.lib.ingest("合成." + ext, dict(goal="points", minutes=30, start="2027-01-01"))["id"]

    def test_formulas_broken_glyphs_and_clean_page(self):
        self.assertEqual(inspect_page({}, 1, ["Conditional probability", "先确定已知条件，再看事件样本。"]), [])
        for lines, reason in [(["x = (a + b"], "错位"), (["x", "2", "=", "z"], "错位"),
                              (["x² + y² = r²"], "公式"), ([r"\frac{1}{x}"], "公式"),
                              (["abc\ufffd"], "乱码"), (["(cid:105)"], "乱码"),
                              (["Table 3. Data"], "图表"), (["图 2 收益率"], "图表"),
                              ([], "扫描页")]:
            with self.subTest(lines=lines):
                self.assertIn(reason, " ".join(inspect_page({}, 1, lines)))
        plan = dict(ocrPages=[2], illustrated=[2], unreadablePages=[3])
        self.assertEqual(inspect_page(plan, 1, ["普通文字"]), [])
        self.assertIn("OCR", " ".join(inspect_page(plan, 2, ["图片内容"])))
        self.assertIn("图表", " ".join(inspect_page(plan, 2, ["图片内容"])))
        self.assertIn("扫描页", " ".join(inspect_page(plan, 3, [])))

    def test_full_pdf_page_number_matches_local_preview(self):
        key = self.doc(mixed_pdf(), "pdf")
        doc = self.lib.get(key)
        image = render_page(self.lib, key, 4)
        self.assertEqual(image, "data:image/jpeg;base64," + self.lib.source(key, 4)["image"])
        self.assertNotEqual(image, render_page(self.lib, key, 3))
        self.assertIn("OCR", str(inspect_page(doc, 4, self.lib.source(key, 4)["lines"])))
        self.assertEqual(self.lib.get(key), doc)
        for page in (0, -1, True, 6):
            with self.assertRaises(ValueError):
                render_page(self.lib, key, page)
        with self.assertRaises(ValueError):
            render_page(self.lib, "missing", 1)

    def test_slide_selects_largest_picture_crops_and_flattens_transparent_pixels(self):
        slides = Presentation()
        slide = slides.slides.add_slide(slides.slide_layouts[5])
        slide.shapes.title.text = "本页有两张图片"
        for width, color in [(6, (255, 0, 0, 0)), (1, (0, 0, 255, 255))]:
            with Image.new("RGBA", (200, 100), color) as image:
                raw = io.BytesIO()
                image.save(raw, format="PNG")
                shape = slide.shapes.add_picture(io.BytesIO(raw.getvalue()), 0, 0, width=Inches(width))
                shape.crop_right = .25
        slides.slides.add_slide(slides.slide_layouts[5]).shapes.title.text = "仅有文字"
        output = io.BytesIO()
        slides.save(output)
        key = self.doc(output.getvalue(), "pptx")
        url = render_page(self.lib, key, 1)
        with Image.open(io.BytesIO(base64.b64decode(url.partition(",")[2]))) as decoded:
            self.assertEqual(decoded.size, (150, 100))
            self.assertEqual(decoded.getpixel((75, 50)), (255, 255, 255))
        with self.assertRaisesRegex(ValueError, "PDF"):
            render_page(self.lib, key, 2)

    def test_payload_attaches_exactly_the_preview_and_no_other_page_or_filename(self):
        key = self.doc(mixed_pdf(), "pdf")
        preview = render_page(self.lib, key, 2)
        body = vision_payload("qwen3-vl-plus", preview)
        self.assertEqual(body["model"], "qwen3-vl-plus")
        self.assertEqual(len(body["messages"]), 1)
        image, instruction = body["messages"][0]["content"]
        self.assertEqual(image, {"type": "image_url", "image_url": {"url": preview}})
        self.assertIn("上下标", instruction["text"])
        self.assertIn("uncertain", instruction["text"])
        self.assertNotIn(key, json.dumps(body))
        self.assertNotIn("合成.pdf", str(body))
        for invalid in ("https://example.invalid/image", "data:image/jpeg;base64,x", "file:///a"):
            with self.assertRaises(ValueError):
                vision_payload("qwen3-vl-plus", invalid)

    def test_transcript_preserves_notation_and_rejects_invalid_model_outputs(self):
        expected = {"text": "α ≤ β − x²\n" + r"\frac{x_i}{n} 〔存疑〕", "uncertain": "末项指数模糊"}
        raw = json.dumps(expected, ensure_ascii=False)
        self.assertEqual(parse_vision(raw), expected)
        self.assertEqual(parse_vision("```json\n" + raw + "\n```"), expected)
        for bad in (None, "{}", "not json", "s" * 32001, json.dumps({"text": "x"}),
                    json.dumps({"text": [], "uncertain": ""}), json.dumps({"text": "", "uncertain": "疑点"}),
                    json.dumps({"text": "x" * 8001, "uncertain": ""}),
                    json.dumps({"text": "x", "uncertain": "?" * 1001}),
                    json.dumps({"text": "x", "uncertain": "", "accepted": True})):
            with self.assertRaises(ValueError):
                parse_vision(bad)


if __name__ == "__main__":
    unittest.main()
