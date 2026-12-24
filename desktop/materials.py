"""Mentor-dots material ingestion. No dependency on any other desktop application."""
import base64
import hashlib
import html
import io
import json
import math
import os
import re
import sqlite3
import threading
import time
import urllib.request
import zipfile
import uuid
from contextlib import closing
from datetime import date
from urllib.parse import urlsplit
from document_ocr import Scans, clean_lines, image_from_slide

MB = 1024*1024
LIMIT = 100*MB
PDF_LOCK = threading.Lock()
GOALS = ("overview", "points", "exam", "custom")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def split_text(text):
    return [re.sub(r"\s+", " ", x).strip(" \t•■●▪◆") for x in
            re.split(r"[\r\n•■●▪◆；]+", text) if x.strip(" \t•■●▪◆")]


def archive(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    check(len(z.infolist()) <= 4096 and sum(x.file_size for x in z.infolist()) <= 256*MB,
          "压缩文件过大，请分成几个较小文件。")
    return z


def pptx_pages(raw, scans=None):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    own = scans is None
    if own:
        scans = Scans()
    try:
        with archive(raw) as z:
            check("ppt/presentation.xml" in z.namelist(), "不是有效的 PPTX 文件。")
    except zipfile.BadZipFile as exc:
        raise ValueError("PPTX 文件损坏，请重新导出。") from exc
    try:
        deck = Presentation(io.BytesIO(raw))
        area = (deck.slide_width or 1) * (deck.slide_height or 1)

        def read(shapes, pictures):
            for shape in sorted(shapes, key=lambda s: (s.top or 0, s.left or 0)):
                if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                    yield from read(shape.shapes, pictures)
                elif shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        yield from split_text(paragraph.text)
                elif shape.has_table:
                    for row in shape.table.rows:
                        yield " | ".join(c.text.strip() for c in row.cells)
                elif shape.has_chart and shape.chart.has_title:
                    yield from split_text(shape.chart.chart_title.text_frame.text)
                elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    pictures.append(shape)

        pages = []
        multiple = []
        for n, slide in enumerate(deck.slides, 1):
            pictures = []
            lines = clean_lines(read(slide.shapes, pictures))
            pages.append(lines)
            if (pictures or any(not shape.has_text_frame or shape.has_chart or shape.has_table
                                or shape.shape_type in (MSO_SHAPE_TYPE.AUTO_SHAPE,MSO_SHAPE_TYPE.GROUP)
                                for shape in slide.shapes)):
                scans.illustrated.append(n)
            # Skip small logos. An image-only slide may be a scan with wide margins.
            candidates = sorted(pictures, key=lambda p: p.width * p.height, reverse=True)
            if lines:
                candidates = [p for p in candidates if p.width * p.height >= .18 * area]
            if candidates:
                scans.pending[n] = lambda p=candidates[0]: image_from_slide(p)
                if len(candidates) > 1:
                    multiple.append(n)
        scans.warn(multiple, "含多张大图，本地只识别最大一张，请核对其他图片。")
    except Exception as exc:
        raise ValueError("无法读取 PPTX。请确认文件未损坏、未加密，或用 PowerPoint 另存为新文件。") from exc
    if own:
        scans.apply(pages)
    return pages


def _pdf_image(raw, index, crop=(0, 0, 0, 0)):
    import pypdfium2 as pdf
    # Keep PDFium and its native buffers within the lock, release before Windows OCR.
    with PDF_LOCK, pdf.PdfDocument(raw) as doc, closing(doc[index]) as page:
        size = max(page.get_size())
        check(math.isfinite(size) and size > 0, "PDF 页面尺寸无效。")
        with closing(page.render(scale=1650/size, crop=crop, limit_image_cache=True)) as bmp:
            return bmp.to_pil().convert("RGB")


def _scan_crop(page, width, height, image_type):
    """Select a raster region on a page with native text such as a heading."""
    if not width or not height:
        return None
    candidates = []
    for obj in page.get_objects(filter=[image_type]):
        x1, y1, x2, y2 = obj.get_bounds()
        if (x2-x1)*(y2-y1) >= .18*width*height:
            if obj.level or page.get_rotation():
                return (0, 0, 0, 0)
            x, y, right, top = page.get_bbox()
            candidates.append((max(0, x1-x), max(0, y1-y), max(0, right-x2), max(0, top-y2)))
    return tuple(map(min, zip(*candidates))) if candidates else None


def pdf_pages(raw, scans=None):
    import pypdfium2 as pdf
    own = scans is None
    if own:
        scans = Scans()
    pages, wide, failed = [], 0, []
    try:
        with PDF_LOCK, pdf.PdfDocument(raw) as doc:
            check(len(doc) <= 10000, "PDF 页数过多，请拆分后导入。")
            for i in range(len(doc)):
                lines = []
                try:
                    with closing(doc[i]) as page:
                        w, h = page.get_size()
                        wide += w > h * 1.15
                        with closing(page.get_textpage()) as tp:
                            lines = clean_lines(split_text(tp.get_text_bounded()))
                        if lines:
                            crop = _scan_crop(page, w, h, pdf.raw.FPDF_PAGEOBJ_IMAGE)
                        elif next(page.get_objects(), None) is not None:
                            crop = (0, 0, 0, 0)
                        else:
                            crop = None
                        if crop is not None:
                            scans.pending[i+1] = lambda index=i, area=crop: _pdf_image(raw, index, area)
                except (pdf.PdfiumError, UnicodeError):
                    # Do not shift later page numbers when one page cannot be read.
                    failed.append(i+1)
                    if not lines:
                        scans.pending[i+1] = lambda index=i: _pdf_image(raw, index)
                pages.append(lines)
    except pdf.PdfiumError as exc:
        if exc.err_code == pdf.raw.FPDF_ERR_PASSWORD:
            raise ValueError("PDF 受密码保护。请使用你有权打开的无密码副本。") from exc
        raise ValueError("无法读取 PDF。请确认文件完整，或从原文档重新导出 PDF。") from exc
    scans.warn(failed, "的 PDF 原文提取不完整，请核对原页。")
    if own:
        scans.apply(pages)
    return pages, wide >= len(pages)*.65


def pdf_preview(raw, index):
    with _pdf_image(raw, index) as image:
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=87)
        return base64.b64encode(out.getvalue()).decode()


def parse_mineru(raw):
    try:
        with archive(raw) as z:
            names = [n for n in z.namelist() if re.search(r"(?:^|/)(?:[^/]+_)?content_list\.json$", n, re.I)]
            check(len(names) == 1, "MinerU 未返回唯一的正文文件，请检查解析结果。")
            check(z.getinfo(names[0]).file_size <= 16*MB, "MinerU 正文过大，请拆分材料。")
            blocks = json.loads(z.read(names[0]))
    except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("MinerU 返回的文件无法解读，请重试或改用本地解析。") from exc
    check(isinstance(blocks, list) and len(blocks) <= 50000, "解析结果不完整或过大。")
    pages = []
    for b in blocks:
        check(isinstance(b, dict), "MinerU 返回的段落结构无效。")
        i = b.get("page_idx")
        check(type(i) is int and 0 <= i < 10000, "解析结果缺少有效页码。")
        while len(pages) <= i:
            pages.append([])
        if b.get("type") in ("header", "footer", "page_number"):
            continue
        for key in ("text", "list_items", "table_caption", "table_body", "image_caption"):
            text = b.get(key)
            if not text:
                continue
            if isinstance(text, list):
                check(all(isinstance(s, str) for s in text), "MinerU 返回的段落结构无效。")
                text = "\n".join(text)
            check(isinstance(text, str), "MinerU 返回的段落结构无效。")
            if key == "table_body":
                text = re.sub(r"</tr\s*>", "\n", text, flags=re.I)
                text = re.sub(r"</?(?:table|thead|tbody|tr|th|td|br)\b[^>]*>", " ", text, flags=re.I)
            pages[i].extend(split_text(html.unescape(text)))
    return [clean_lines(lines) for lines in pages]


def merge_cloud(local, remote, scans):
    """Align by source page number, never by position in a compacted list."""
    check(len(remote) <= len(local), "云端返回的页码超出原件范围，请改用本地解析。")
    # Page indices can be wrong even when counts agree. Reject a heading that
    # uniquely identifies a different page and has no support on this one.
    def key(line):
        return re.sub(r"\W", "", line.casefold())[:120]
    anchors = {}
    for n, lines in enumerate(local, 1):
        for line in lines[:4]:
            label = key(line)
            if (len(label) >= 6 or len(re.findall(r"[\u3400-\u9fff]", label)) >= 3) and anchors.setdefault(label, n) != n:
                anchors[label] = None
    missing, conflicts, partial = [], [], []
    for n, native in enumerate(local, 1):
        cloud = clean_lines(remote[n-1]) if n <= len(remote) else []
        if not cloud:
            if native:
                missing.append(n)
            continue
        matches = {anchors.get(key(line)) for line in cloud[:4]} - {None}
        if matches and n not in matches:
            conflicts.append(n)
            continue
        cloud_keys, native_keys = {key(x) for x in cloud}, {key(x) for x in native}
        # A missing title, although text is present, can indicate a shifted
        # upload response. Require at least one common source fragment when
        # there is enough searchable text to cross-check the returned page.
        combined = "".join(map(key, cloud))
        source = "".join(map(key, native))
        if len(source) >= 12 and not any(source[i:i+4] in combined for i in range(min(len(source)-3, 160))):
            conflicts.append(n)
            continue
        if cloud_keys < native_keys:
            partial.append(n)
            continue
        local[n-1] = cloud
        scans.pending.pop(n, None)
    scans.warn(partial, "的云端正文只覆盖部分原文，保留本地原页。")
    scans.warn(missing, "缺少云端正文，已用本地原页补齐。")
    scans.warn(conflicts, "的云端内容无法与对应原页核实，已保留本地解析。")


class SignedUpload(urllib.request.HTTPSHandler):
    def https_request(self, req):
        req=super().https_request(req)
        # The signed OSS URL expects an empty Content-Type field.
        if req.get_method()=="PUT":
            req.remove_header("Content-type")
        return req


class StopRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def cloud_parse(raw,ext,token):
    check(bool(token),"请在本次导入提供 MinerU Token 或配置 MINERU_API_KEY。")
    opener=urllib.request.build_opener(StopRedirect(), SignedUpload())
    def request(url, method, body=None, api=False):
        u=urlsplit(url)
        hosts={"mineru.net","mineru.oss-cn-shanghai.aliyuncs.com"}
        if method=="GET":
            hosts.add("cdn-mineru.openxlab.org.cn")
        check(u.scheme=="https" and u.hostname in hosts and not u.username and not u.password and u.port in (None,443),
              "解析服务返回了未受信任的地址。")
        headers={"Authorization":"Bearer "+token, "Content-Type":"application/json"} if api else {}
        req=urllib.request.Request(url,method=method,data=body,headers=headers)
        with opener.open(req, timeout=100) as response:
            data=response.read(LIMIT+1)
        check(len(data)<=LIMIT,"返回数据过大。")
        if api:
            result=json.loads(data)
            check(result.get("code")==0,"MinerU 请求失败，请核对令牌、额度及文件格式。")
            return result["data"]
        return data
    root="https://mineru.net/api/v4/"
    info=request(root+"file-urls/batch","POST",json.dumps({"files":[{"name":"document."+ext}],"model_version":"vlm"}).encode(),True)
    batch=info["batch_id"]
    check(re.fullmatch(r"[\w-]{1,128}",batch),"无效的解析任务。")
    request(info["file_urls"][0],"PUT",raw)
    for _ in range(120):
        time.sleep(3)
        info=request(root+"extract-results/batch/"+batch,"GET",api=True)
        rows=info.get("extract_result",[])
        if rows:
            row=rows[0]
            check(row.get("state") not in ("failed","error"),"MinerU 解析失败，请检查文件后重试。")
            if row.get("state")=="done":
                return parse_mineru(request(row["full_zip_url"],"GET"))
    raise ValueError("解析超时，请稍后重试。")


def tasks_for(pages,goal,custom):
    tasks=[]
    def add(n,title,detail,mins):
        tasks.append(dict(page=n,title=title[:100],detail=detail[:360],minutes=mins,done=False))
    if goal=="overview":
        available=[i for i,lines in enumerate(pages) if clean_lines(lines)]
        if not available:
            return []
        sections=[
            ("研究问题","abstract|introduction|摘要|引言|研究背景","这篇论文试图解决什么问题？用一句话概括研究动机。",5),
            ("方法思路","methods?|approach|methodology|方法|模型|数据","梳理输入、方法和输出。公式只看它解决什么问题，无需逐项推导。",8),
            ("主要证据","results?|experiments?|findings|结果|实验","选择最关键的一张图或一组结果，解释它能支持的结论。",8),
            ("局限与启发","discussion|conclusion|limitations|讨论|结论|局限","复述结论，写下一个局限和一个可以借鉴的想法。",5)]
        for k,(title,pattern,detail,mins) in enumerate(sections):
            hits=[(i,x) for i,lines in enumerate(pages) for x in lines if re.search(pattern,x,re.I)]
            n=next((i for i,x in hits if len(x)<60), hits[0][0] if hits else round(k*(len(pages)-1)/3))
            n=min(available,key=lambda i:abs(i-n))
            add(n+1,title,detail,mins)
        return tasks
    check(goal in GOALS and (goal!="custom" or custom.strip()),"请填写自定义学习目标。")
    for i,lines in enumerate(pages,1):
        useful=clean_lines(lines)
        if not useful:
            continue
        if goal=="exam":
            add(i,useful[0],"先遮住原页，复述关键知识，再独立做例题并核对易错步骤。",10)
            continue
        for text in dict.fromkeys(useful):
            if re.search("例题|练习|example|习题",text,re.I):
                action="遮住解法，独立完成后再核对中间步骤。"
            elif re.search("图片|图表|图例|表格|figure|原图",text,re.I):
                action="检查图例、坐标、单位和变化趋势，复述图表传达的结论。"
            elif re.search(r"[=∑∫≤≥]|公式|定理|推导",text):
                action="解释符号、适用条件和关键推导，试着换一组数复算。"
            else:
                action="用自己的话解释这个知识点，再举一个具体例子。"
            add(i,text,action,6)
    if goal=="custom":
        terms=set(re.findall("[a-z0-9]{2,}",custom.lower()))
        terms.update(re.findall(r"(?=([\u4e00-\u9fff]{2}))",custom))
        for a,b in [("方法","method"),("实验","experiment"),("结果","result"),("结论","conclusion")]:
            if a in custom:
                terms.add(b)
        focused=[t for t in tasks if any(w in t["title"].lower() for w in terms)]
        tasks=focused or tasks
        for t in tasks:
            t["detail"]="围绕「"+custom[:120]+"」完成本条，写出一条原文依据。"
    return tasks


class Library:
    def __init__(self,home):
        self.db=home/"materials.sqlite3"
        self.lock=threading.RLock()
        self.buffer=bytearray()
        self.transfers={}
        with closing(sqlite3.connect(self.db)) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, raw BLOB, pages TEXT, plan TEXT)")
            for key,body in db.execute("SELECT id,plan FROM docs").fetchall():
                plan=json.loads(body)
                if any("uid" not in t for t in plan["tasks"]):
                    for t in plan["tasks"]:
                        t.setdefault("uid",uuid.uuid4().hex)
                    db.execute("UPDATE docs SET plan=? WHERE id=?",(json.dumps(plan,ensure_ascii=False),key))

    def chunk(self,segment,first,transfer=None,offset=None):
        # Keep concurrent WebView uploads separate. Retain the two-argument
        # interface for synchronous calls from the local sample and tests.
        with self.lock:
            data=base64.b64decode(segment,validate=True)
            if transfer is None:
                if first:self.buffer.clear()
                check(len(self.buffer)+len(data)<=LIMIT,"文件不能超过 100 MB。")
                self.buffer.extend(data)
                return
            now=time.monotonic()
            self.transfers={k:v for k,v in self.transfers.items() if now-v[1]<300}
            if first:
                check(transfer=="" and offset==0 and len(self.transfers)<5,"导入队列已满或文件起点异常，请稍后再试。")
                transfer=uuid.uuid4().hex
                buf=bytearray()
            else:
                check(transfer in self.transfers,"导入已过期，请重新选择文件。")
                buf=self.transfers[transfer][0]
            check(offset==len(buf) and len(data)>0,"文件片段顺序错误，请重新导入。")
            check(len(buf)+len(data)<=LIMIT and sum(len(t[0]) for t in self.transfers.values())+len(data)<=3*LIMIT,
                  "文件超过 100 MB 或同时导入过多，请分批处理。")
            buf.extend(data)
            self.transfers[transfer]=(buf,now)
            return transfer

    def discard(self,transfer):
        with self.lock:self.transfers.pop(transfer,None)

    def ingest(self,name,opts,token="",cloud=False,transfer=None,size=None):
        with self.lock:
            if transfer is None:
                raw=bytes(self.buffer)
                self.buffer.clear()
            else:
                item=self.transfers.pop(transfer,None)
                check(item and time.monotonic()-item[1]<300 and len(item[0])==size,
                      "文件不完整或会话已过期，请重新导入。")
                raw=bytes(item[0])
        ext=name.lower().split(".")[-1]
        check(ext in ("ppt","pptx","pdf") and raw.startswith({"pdf":b"%PDF","pptx":b"PK","ppt":b"\xd0\xcf\x11\xe0"}[ext]),"文件内容与扩展名不符，请导入 PDF、PPTX 或 PPT。")
        key=hashlib.sha256(raw).hexdigest()
        if self.get(key):
            return dict(id=key,duplicate=True)
        deck = ext != "pdf"
        scans = Scans()
        # Verify locally before any optional upload, even for password-protected PDFs.
        if ext == "pdf":
            pages, deck = pdf_pages(raw, scans)
        elif ext == "pptx":
            pages = pptx_pages(raw, scans)
        else:
            check(cloud, "旧版 PPT 请选择 MinerU 解析，或另存为 PPTX 后本地导入。")
        if cloud:
            remote = cloud_parse(raw,ext,token.strip() or os.getenv("MINERU_API_KEY",""))
            if ext == "ppt":
                pages = remote
                scans.warnings.append("旧版 PPT 无法在本机核对云端返回的页码，请对照原件。")
            else:
                merge_cloud(pages, remote, scans)
        scans.apply(pages)
        missing = [n for n, lines in enumerate(pages, 1) if not lines]
        scans.warn(missing, "未提取到有效正文，保留原页编号，暂不生成该页练习。")
        if not any(pages):
            issue = scans.warnings[0] if scans.warnings else ""
            raise ValueError("未提取到可用文字。" + issue + "请检查原件、Windows OCR 语言包，或改用可选中文字的 PDF、分段导入或手动选择 MinerU 云解析。")
        check(sum(len(x) for lines in pages for x in lines)<8000000,"文字内容过大，请分章导入。")
        plan=dict(id=key,name=name,ext=ext,count=len(pages),deck=deck,paused=False,version=1,
                  parser="MinerU" if cloud else "本地",created=time.time(),
                  illustrated=scans.illustrated,parseWarnings=scans.warnings,ocrPages=scans.ocr_pages,unreadablePages=missing)
        self.configure(plan,pages,opts,True)
        with closing(sqlite3.connect(self.db)) as db,db:
            inserted=db.execute("INSERT OR IGNORE INTO docs VALUES(?,?,?,?)",(key,raw,json.dumps(pages,ensure_ascii=False),json.dumps(plan,ensure_ascii=False)))
        return dict(id=key) if inserted.rowcount else dict(id=key,duplicate=True)

    def configure(self,p,pages,opts,reset):
        goal=opts["goal"]
        if goal=="auto":
            goal="points" if p["deck"] else "overview"
        custom=opts.get("custom","").strip()[:400] if goal=="custom" else ""
        detail=opts.get("goal_detail",p.get("goal_detail",""))
        check(isinstance(detail,str),"请检查补充学习要求。")
        detail=detail.strip()[:400]
        minutes=int(opts["minutes"])
        check(10<=minutes<=240,"每天请安排 10 到 240 分钟。")
        start=date.fromisoformat(opts["start"])
        if reset or goal!=p["goal"] or custom!=p["custom"]:
            tasks=tasks_for(pages,goal,custom)
            check(0<len(tasks)<=5000,"任务过多，请拆分材料或使用速览。")
            for t in tasks:
                t["uid"]=uuid.uuid4().hex
            p.update(tasks=tasks,ai=False)
        check(all(t["minutes"]<=minutes for t in p["tasks"]),"请先缩短单项任务时长。")
        p.update(goal=goal,custom=custom,goal_detail=detail,minutes=minutes,start=start.isoformat())

    def get(self,key):
        with closing(sqlite3.connect(self.db)) as db:
            row=db.execute("SELECT plan FROM docs WHERE id=?",(key,)).fetchone()
            return json.loads(row[0]) if row else None

    def list(self):
        with closing(sqlite3.connect(self.db)) as db:
            return [json.loads(r[0]) for r in db.execute("SELECT plan FROM docs ORDER BY rowid DESC")]

    def source(self,key,n):
        p=self.get(key)
        check(p and 1<=n<=p["count"],"页码不在材料内。")
        with closing(sqlite3.connect(self.db)) as db:
            pages=json.loads(db.execute("SELECT pages FROM docs WHERE id=?",(key,)).fetchone()[0])
            result=dict(lines=pages[n-1],ocr=n in p.get("ocrPages",[]),unreadable=n in p.get("unreadablePages",[]))
            if p["ext"]=="pdf":
                raw=db.execute("SELECT raw FROM docs WHERE id=?",(key,)).fetchone()[0]
                result["image"]=pdf_preview(raw,n-1)
            return result

    def finish_reading(self,key,version,uid):
        plan=self.get(key)
        check(plan and plan["version"]==version and not plan["paused"],"学习计划已更新，请重新打开原页。")
        index=next((i for i,task in enumerate(plan["tasks"]) if task["uid"]==uid),None)
        check(index is not None,"找不到这项学习任务。")
        if plan["tasks"][index]["done"]:
            return plan
        return self.update(key,version,"done",{"index":index})

    def update(self,key,version,op,args,model=None):
        with closing(sqlite3.connect(self.db)) as db,db:
            p=self.get(key)
            check(p and p["version"]==version,"计划已被更新，请刷新后重试。")
            if op=="delete":
                db.execute("DELETE FROM docs WHERE id=? AND json_extract(plan,'$.version')=?",(key,version))
                return
            tasks=p["tasks"]
            if op=="pause":
                p["paused"]=not p["paused"]
            elif op in ("configure","ai"):
                pages=json.loads(db.execute("SELECT pages FROM docs WHERE id=?",(key,)).fetchone()[0])
                if op=="configure":
                    self.configure(p,pages,args,False)
                else:
                    check(model is not None,"请先在模型设置中启用服务。")
                    for j in range(0,len(tasks),12):
                        part=tasks[j:j+12]
                        rows=model(p,[dict(index=i+1,topic=t["title"],source=" ".join(pages[t["page"]-1])[:1100]) for i,t in enumerate(part)])
                        check(isinstance(rows,list) and len(rows)==len(part),"模型遗漏了任务，保留原计划。")
                        for i,(t,row) in enumerate(zip(part,rows)):
                            check(row.get("index")==i+1 and all(isinstance(row.get(k),str) and row[k].strip() for k in ("title","detail")),"模型格式异常，保留原计划。")
                            t.update(title=row["title"][:100],detail=row["detail"][:360])
                    p["ai"]=True
            else:
                i=int(args["index"])
                check(0<=i<len(tasks) or (op=="add" and i==len(tasks)),"无效的任务。")
                if op=="done":
                    check(not p["paused"],"请先恢复计划。")
                    tasks[i]["done"]=not tasks[i]["done"]
                elif op=="remove":
                    check(len(tasks)>1,"至少保留一个任务。")
                    tasks.pop(i)
                elif op in ("up","down"):
                    target=i+(-1 if op=="up" else 1)
                    check(0<=target<len(tasks),"已经到边界。")
                    tasks.insert(target,tasks.pop(i))
                elif op in ("edit","add"):
                    t=dict(uid=uuid.uuid4().hex,title=args["title"].strip()[:100],detail=args["detail"].strip()[:360],
                           page=int(args["page"]),minutes=int(args["minutes"]),done=False)
                    check(t["title"] and 1<=t["page"]<=p["count"] and 1<=t["minutes"]<=p["minutes"],"请检查任务标题、页码和分钟数。")
                    if op=="edit":
                        tasks[i]=t
                    else:
                        tasks.append(t)
                else:
                    raise ValueError("无效操作")
            p["version"]+=1
            changed=db.execute("UPDATE docs SET plan=? WHERE id=? AND json_extract(plan,'$.version')=?",
                               (json.dumps(p,ensure_ascii=False),key,version))
            check(changed.rowcount==1,"计划已被修改，请刷新。")
