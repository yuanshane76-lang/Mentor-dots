"""Stage explicitly attached files and generated artifacts for one Pi chat turn."""
from base64 import b64decode
from binascii import Error as DecodeError
from pathlib import Path
import re
from shutil import copyfile
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import BadZipFile, ZipFile


OFFICE = {".pptx": "ppt/presentation.xml", ".docx": "word/document.xml", ".xlsx": "xl/workbook.xml"}
OUTPUTS = frozenset((*OFFICE, ".pdf"))
INPUTS = OUTPUTS | {".png", ".jpg", ".jpeg"}
LIMIT = 20 * 1024 * 1024
FILE_ID = re.compile(r"[a-f0-9]{32}\Z")
BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]|^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)', re.I)


def checked_name(value, allowed):
    if (not isinstance(value, str) or not 1 <= len(value) <= 140 or value != value.strip()
            or value.startswith(".") or BAD_NAME.search(value) or Path(value).suffix.lower() not in allowed):
        raise ValueError("文件名或格式无效。")
    return value


def stored_path(root, entry):
    ident = entry.get("id")
    name = checked_name(entry.get("name"), INPUTS)
    if not isinstance(ident, str) or not FILE_ID.fullmatch(ident):
        raise ValueError("找不到这份文件。")
    file = root / ident / name
    if file.resolve() != root.resolve() / ident / name:
        raise ValueError("文件路径已变化。")
    return file


def check_content(path):
    size = path.stat().st_size
    if not 0 < size <= LIMIT:
        raise ValueError("单个附件或生成文件须小于 20 MB。")
    ext = path.suffix.lower()
    if ext in OFFICE:
        try:
            with ZipFile(path) as archive:
                entries = archive.infolist()
                if (len(entries) > 6000 or sum(entry.file_size for entry in entries) > 120 * 1024 * 1024
                        or OFFICE[ext] not in archive.namelist() or any(entry.flag_bits & 1 for entry in entries)):
                    raise ValueError("Office 文件结构无效、过大或含密码。")
        except BadZipFile:
            raise ValueError("无法读取 Office 文件。") from None
    else:
        with path.open("rb") as file:
            header = file.read(8)
        magic = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}
        if not header.startswith(magic[ext]):
            raise ValueError("文件内容与扩展名不符。")
    return size


def recent_files(room):
    seen = set()
    for message in reversed(room["messages"][-100:]):
        for entry in message.get("artifacts", []) + message.get("attachments", []):
            if entry["id"] not in seen:
                seen.add(entry["id"])
                yield entry


class OfficeWorkspace:
    def __init__(self, root):
        self.root = root
        self.committed = False
        self.published = []
        self.temp = TemporaryDirectory(prefix="mentor-office-turn-", ignore_cleanup_errors=True)
        self.dir = Path(self.temp.name)
        self.attachments = []
        self.artifacts = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        if not self.committed:
            for file in reversed(self.published):
                file.unlink(missing_ok=True)
                file.parent.rmdir()
        self.temp.cleanup()

    def configure(self, context, uploads, history):
        if not isinstance(uploads, list) or len(uploads) > 4:
            raise ValueError("每轮最多添加 4 个附件。")
        sources = {}
        total = 0
        for row in uploads:
            if not isinstance(row, dict) or not isinstance(row.get("data"), str):
                raise ValueError("无法读取附件。")
            name = checked_name(row.get("name"), INPUTS)
            data = row["data"]
            if len(data) > (LIMIT + 2) // 3 * 4:
                raise ValueError("附件总大小不得超过 20 MB。")
            try:
                decoded = b64decode(data, validate=True)
            except (DecodeError, ValueError):
                raise ValueError("无法读取附件。") from None
            total += len(decoded)
            if total > LIMIT:
                raise ValueError("附件总大小不得超过 20 MB。")
            entry = dict(id=uuid4().hex, name=name)
            path = stored_path(self.dir, entry)
            path.parent.mkdir()
            path.write_bytes(decoded)
            entry["size"] = check_content(path)
            self.attachments.append(entry)
            self._register(sources, entry, path)
        for entry in history:
            path = stored_path(self.root, entry)
            if path.is_file():
                self._register(sources, entry, path)
        context["office"] = {"directory": str(self.dir), "sources": list(sources.values())}
        if sources:
            context["lesson"]["当前对话的文件"] = [dict(文件名=file["alias"],来源=file["source"])
                                                 for file in sources.values()]

    def _register(self, sources, entry, path):
        name = entry["name"]
        alias = name
        for number in range(2, 24):
            if alias.casefold() not in sources:
                break
            basename = Path(name)
            alias = f"{basename.stem} ({number}){basename.suffix}"
        sources[alias.casefold()] = dict(alias=alias, path=str(path),
                                        source="本轮附件" if entry in self.attachments else "对话历史")

    def prepare(self, outputs):
        self.artifacts = [
            dict(id=row["id"], name=checked_name(row["name"], OUTPUTS),
                 size=check_content(stored_path(self.dir, row)))
            for row in outputs
        ]

    def publish(self):
        for entry in self.attachments + self.artifacts:
            source = stored_path(self.dir, entry)
            target = stored_path(self.root, entry)
            target.parent.mkdir(parents=True, exist_ok=False)
            self.published.append(target)
            copyfile(source, target)
