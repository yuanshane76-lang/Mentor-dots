"""Synthetic imports only. Run with --live to also exercise this PC's Windows OCR."""
import base64
import io
import json
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import pypdfium2 as pdf
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches

import materials
from sample_course import deck
from walkthrough import tiny_pdf


def picture(live=False):
    image = Image.new("RGB", (1200, 800), "white")
    draw = ImageDraw.Draw(image)
    if live:
        font = ImageFont.truetype("msyh.ttc", 56)
        draw.text((55, 110), "条件概率  Conditional probability", fill="black", font=font)
        draw.text((55, 220), "学会选择分母的范围", fill="black", font=font)
    else:
        draw.text((55, 110), "Probability", fill="black")
    data = io.BytesIO()
    image.save(data, format="JPEG", quality=95)
    return data.getvalue()


def mixed_pdf(live=False):
    """Native text, native plus raster, blank page, raster only, then native."""
    raw = picture(live)
    out = io.BytesIO()
    with pdf.PdfDocument(tiny_pdf()) as native, pdf.PdfDocument.new() as doc:
        doc.import_pages(native)
        doc.import_pages(native)
        doc.new_page(600, 800).close()
        doc.new_page(600, 800).close()
        doc.import_pages(native)
        for i in (1, 3):
            with closing(doc[i]) as page:
                obj = pdf.PdfImage.new(doc)
                obj.load_jpeg(io.BytesIO(raw), inline=True)
                obj.set_matrix(pdf.PdfMatrix(540, 0, 0, 360, 30, 200))
                page.insert_obj(obj)
                page.gen_content()
        doc.save(out)
    return out.getvalue()


def mixed_slides(live=False):
    slides = Presentation()
    page = slides.slides.add_slide(slides.slide_layouts[5])
    page.shapes.title.text = "条件概率 Conditional probability"
    img = page.shapes.add_picture(io.BytesIO(picture(live)), Inches(1), Inches(2), width=Inches(8))
    img.crop_right = .25
    slides.slides.add_slide(slides.slide_layouts[6])
    out = io.BytesIO()
    slides.save(out)
    return out.getvalue()


def cloud_zip(blocks):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("lessons/lesson_content_list.json", json.dumps(blocks))
    return buf.getvalue()


class DocumentEdges(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = materials.Library(Path(tmp.name))

    def ingest(self, raw, ext="pdf", cloud=False):
        self.lib.chunk(base64.b64encode(raw), True)
        result = self.lib.ingest("自编." + ext, dict(goal="points", minutes=30, start="2027-01-01"), cloud=cloud)
        return self.lib.get(result["id"])

    def test_real_pdf_page_numbers_and_ocr_source(self):
        with patch("materials.cloud_parse") as upload, patch("follow.recognize", return_value="条 件 概 率 Probability") as ocr:
            plan = self.ingest(mixed_pdf())
            upload.assert_not_called()
        self.assertEqual(ocr.await_count, 2)
        self.assertEqual(plan["count"], 5)
        self.assertEqual(plan["ocrPages"], [2, 4])
        self.assertEqual(plan["unreadablePages"], [3])
        self.assertEqual([t["page"] for t in plan["tasks"]], [1, 2, 2, 4, 5])
        src = self.lib.source(plan["id"], 2)
        self.assertEqual(src["lines"], ["Sample variance and the mean", "条件概率 Probability"])
        self.assertTrue(src["ocr"] and src["image"])
        self.assertTrue(self.lib.source(plan["id"], 3)["unreadable"])

    def test_ocr_budget_prioritizes_scan_over_graph_and_does_not_shift_pages(self):
        with patch("document_ocr.MAX_SCANS", 1), patch("follow.recognize", return_value="Sample space"):
            plan = self.ingest(mixed_pdf())
        self.assertEqual(plan["ocrPages"], [4])
        self.assertIn("第 2 页超出", " ".join(plan["parseWarnings"]))
        self.assertEqual(self.lib.source(plan["id"], 2)["lines"], ["Sample variance and the mean"])

    def test_ocr_failure_keeps_good_pages_and_no_placeholder_tasks(self):
        with patch("follow.recognize", side_effect=RuntimeError("language pack unavailable")):
            plan = self.ingest(mixed_pdf())
        self.assertEqual(plan["unreadablePages"], [3, 4])
        self.assertIn("语言包", " ".join(plan["parseWarnings"]))
        for goal in ("exam", "overview", "points"):
            self.lib.update(plan["id"], plan["version"], "configure",
                            dict(goal=goal, minutes=30, start="2027-01-01"))
            plan = self.lib.get(plan["id"])
            self.assertTrue(all(t["page"] in (1, 2, 5) for t in plan["tasks"]))
        self.assertFalse(materials.tasks_for([["图片 · 核对原图及图例"], []], "points", ""))

    def test_unreadable_scan_or_malformed_file_does_not_write_or_upload(self):
        out = io.BytesIO()
        Image.new("RGB", (400, 400), "white").save(out, format="PDF")
        with patch("follow.recognize", return_value=""), patch("materials.cloud_parse") as cloud:
            with self.assertRaisesRegex(ValueError, "OCR"):
                self.ingest(out.getvalue())
            with self.assertRaisesRegex(ValueError, "PDF"):
                self.ingest(b"%PDF-1.4 broken", cloud=True)
            with self.assertRaisesRegex(ValueError, "PPTX"):
                self.ingest(b"PK broken", "pptx", cloud=True)
            with patch("pypdfium2.PdfDocument", side_effect=pdf.PdfiumError("password", pdf.raw.FPDF_ERR_PASSWORD)):
                with self.assertRaisesRegex(ValueError, "密码"):
                    self.ingest(tiny_pdf(), cloud=True)
            cloud.assert_not_called()
        self.assertFalse(self.lib.list())
        self.assertEqual(self.ingest(tiny_pdf())["count"], 1)

    def test_slide_text_kept_and_ocr_respects_crop(self):
        async def recognize(image):
            self.assertEqual(image.size, (900, 800))
            return "已 知 条 件 Given B"
        with patch("follow.recognize", new=recognize):
            plan = self.ingest(mixed_slides(), "pptx")
        self.assertEqual(plan["ocrPages"], [1])
        self.assertEqual(plan["unreadablePages"], [2])
        self.assertEqual(self.lib.source(plan["id"], 1)["lines"], ["条件概率 Conditional probability", "已知条件 Given B"])

    def test_cloud_gap_swap_partial_and_trailing_fall_back_to_correct_slides(self):
        pages = [("Conditional probability", "限定范围"), ("Linear regression", "系数"),
                 ("Expectation", "mean"), ("Independent work", "自测"), ("Final note", "例题")]
        with patch("materials.cloud_parse", return_value=[["Linear regression"], ["Conditional probability"],
                                                           [], ["Independent work"]]):
            plan = self.ingest(deck(pages), "pptx", True)
        self.assertEqual(plan["count"], 5)
        self.assertEqual([self.lib.source(plan["id"], i)["lines"] for i in range(1, 6)], list(map(list, pages)))
        info = " ".join(plan["parseWarnings"])
        for phrase in ("第 1、2 页", "第 3、5 页", "第 4 页"):
            self.assertIn(phrase, info)

    def test_cloud_missing_pages_use_native_or_ocr_and_good_pages_are_not_rescanned(self):
        with patch("materials.cloud_parse", return_value=[[], ["Sample variance and the mean", "条件概率"], [], []]), \
             patch("follow.recognize", return_value="条件概率") as ocr:
            plan = self.ingest(mixed_pdf(), cloud=True)
        self.assertEqual(ocr.await_count, 1)
        self.assertEqual(plan["ocrPages"], [4])
        self.assertEqual(plan["count"], 5)
        self.assertEqual(self.lib.source(plan["id"], 2)["lines"], ["Sample variance and the mean", "条件概率"])
        self.assertEqual(self.lib.source(plan["id"], 5)["lines"], ["Sample variance and the mean"])

    def test_cloud_unrelated_text_is_not_substituted_for_native_text(self):
        with patch("materials.cloud_parse", return_value=[["此处是另一份文档的无关片段"]]):
            plan = self.ingest(tiny_pdf(), cloud=True)
        self.assertEqual(self.lib.source(plan["id"], 1)["lines"], ["Sample variance and the mean"])
        self.assertIn("无法与对应原页核实", " ".join(plan["parseWarnings"]))

    def test_bare_fraction_is_not_a_page_number(self):
        plan = self.ingest(deck([("概率的计算", "3/17；第 5 页；4/100；Page 1 of 12")]), "pptx")
        self.assertEqual(self.lib.source(plan["id"], 1)["lines"], ["概率的计算", "3/17", "4/100"])

    def test_cloud_wrong_range_and_malformed_blocks_rejected(self):
        with patch("materials.cloud_parse", return_value=[["first"], ["wrong"]]):
            with self.assertRaisesRegex(ValueError, "页码"):
                self.ingest(tiny_pdf(), cloud=True)
        self.assertFalse(self.lib.list())
        for bad in (None, [], dict(page_idx=True), dict(page_idx=-1), dict(page_idx=2, list_items=[None])):
            with self.assertRaises(ValueError):
                materials.parse_mineru(cloud_zip([bad]))

    def test_cloud_equation_table_and_missing_page(self):
        pages = materials.parse_mineru(cloud_zip([
            dict(type="equation", text="a < b and c > d", page_idx=0),
            dict(type="table", table_caption=["Table A"], table_body="<table><tr><td>收入</td><td>10</td></tr></table>", page_idx=2),
            dict(type="image", page_idx=3)]))
        self.assertEqual(pages, [["a < b and c > d"], [], ["Table A", "收入 10"], []])


def verify_live():
    """Opt-in hardware check with real Windows OCR. No external files or network."""
    with tempfile.TemporaryDirectory() as tmp:
        lib = materials.Library(Path(tmp))
        for ext, data, expected in (("pdf", mixed_pdf(True), [2, 4]), ("pptx", mixed_slides(True), [1])):
            lib.chunk(base64.b64encode(data), True)
            ref = lib.ingest("自编." + ext, dict(goal="points", minutes=30, start="2027-01-01"))
            plan = lib.get(ref["id"])
            print(ext, plan["count"], plan["ocrPages"], plan["unreadablePages"], plan["parseWarnings"])
            assert plan["ocrPages"] == expected
            for n in expected:
                page = lib.source(ref["id"], n)
                print(n, page["lines"])
                assert "条件概率" in page["lines"][-1]


if __name__ == "__main__":
    if "--live" in sys.argv:
        verify_live()
    else:
        unittest.main()
