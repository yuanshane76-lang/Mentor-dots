"""Offline document OCR. Operate only on pages of the supplied file."""
import asyncio
import io
import re
import time
import unicodedata

MAX_SCANS = 24
MAX_SECONDS = 20
MAX_IMAGE_PIXELS = 24_000_000


def page_label(numbers):
    sample = "、".join(map(str, numbers[:8]))
    return f"第 {sample} 页" if len(numbers) <= 8 else f"第 {sample} 等 {len(numbers)} 页"


def image_from_slide(shape):
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(shape.image.blob)) as original:
        if original.width * original.height > MAX_IMAGE_PIXELS:
            raise ValueError("课件中的图片过大。")
        # Embedded pictures may retain text cropped out of the visible slide.
        image = ImageOps.exif_transpose(original)
        w, h = image.size
        left, top = round(w*max(0, shape.crop_left)), round(h*max(0, shape.crop_top))
        right, bottom = round(w*min(1, 1-shape.crop_right)), round(h*min(1, 1-shape.crop_bottom))
        return image.crop((left, top, right, bottom)).convert("RGB")


def clean_lines(lines):
    result = []
    for text in lines:
        text = text.replace("\x00", "").replace("\u200b", "").strip()
        if not text or not re.search(r"\w", text):
            continue
        # A standalone 3/17 can be the student's target fraction. Remove only
        # explicit pagination or isolated page numbers, not a bare ratio.
        if re.fullmatch(r"(?:page\s*\d+(?:\s*(?:/|of)\s*\d+)?|(?:第\s*)?\d{1,4}\s*页?)", text, re.I):
            continue
        if text in ("图片 · 核对原图及图例", "图表 · 读图并说明趋势", "核对本页原图或公式"):
            continue
        # Some PDF fonts lack a usable Unicode map. Do not teach their glyph codes.
        if len(re.findall(r"[\ufffd\ue000-\uf8ff]", text)) * 4 >= len(text):
            continue
        result.append(text)
    return result


def _normalized(text):
    return re.sub(r"\W", "", unicodedata.normalize("NFKC", text).casefold())


def _in_text_layer(line, known):
    body = _normalized(line)
    if body in known:
        return True
    if len(body) < 24 or len(known) < len(body) * .8:
        return False
    # Many searchable scans already have a hidden text layer. Avoid emitting
    # a second, slightly misspelled paragraph from the underlying bitmap.
    pieces = [body[i:i+4] for i in range(0, len(body)-3, 4)]
    return sum(piece in known for piece in pieces) >= .8 * len(pieces)


def _ocr_lines(text):
    # The zh-Hans engine often inserts spaces between every pair of Han characters.
    text = re.sub(r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])", "", text)
    return clean_lines(re.split(r"[\r\n•■●▪◆；]+", text))


async def _read(image, timeout):
    from follow import recognize
    return await asyncio.wait_for(recognize(image), timeout=timeout)


class Scans:
    """Queue lazy image renders, prioritizing pages without any readable text."""
    def __init__(self):
        self.illustrated=[]
        self.pending = {}
        self.warnings = []
        self.ocr_pages = []

    def warn(self, pages, message):
        if pages:
            self.warnings.append(page_label(sorted(pages)) + message)

    def apply(self, pages):
        deadline = time.monotonic() + MAX_SECONDS
        missed, limited, failed = [], [], []
        numbers = sorted(self.pending, key=lambda n: (bool(pages[n-1]), n))
        for i, n in enumerate(numbers):
            if i >= MAX_SCANS or time.monotonic() >= deadline:
                limited = numbers[i:]
                break
            try:
                with self.pending[n]() as image:
                    text = asyncio.run(_read(image, min(4, max(.1, deadline - time.monotonic()))))
            except Exception:
                # Non-Windows hosts, missing language packs or a damaged image.
                failed.append(n)
                continue
            lines = _ocr_lines(text or "")
            if not lines:
                missed.append(n)
                continue
            source = pages[n-1]
            known = _normalized(" ".join(source))
            added = [line for line in dict.fromkeys(lines) if not _in_text_layer(line, known)]
            if added:
                source.extend(added)
                self.ocr_pages.append(n)
        self.ocr_pages.sort()
        self.warn(self.ocr_pages, "含本地 OCR 文字，请核对原图、公式和数字。")
        self.warn(failed, "的图片读取或本机 OCR 失败，请检查 Windows OCR 语言包及原图。")
        self.warn(missed, "的图片未识别到正文，请核对原图。")
        self.warn(limited, f"超出单份材料本地 OCR 预算（{MAX_SCANS} 页或 {MAX_SECONDS} 秒），可分段导入。")
        self.pending.clear()
