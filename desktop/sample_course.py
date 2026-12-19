"""Self-contained, offline demonstration. All writes, including reminders, use a throwaway home."""
import base64
import io
from datetime import datetime, timedelta
from pptx import Presentation


def deck(pages):
    slides = Presentation()
    for title, body in pages:
        slide = slides.slides.add_slide(slides.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = body
    buf = io.BytesIO()
    slides.save(buf)
    return buf.getvalue()


ECON = [
    ("条件概率", "已知 B 已发生，只在满足 B 的人里面计算比例。\n先确定分母的范围，再数其中满足 A 的人。"),
    ("皮尔逊相关系数", "观察散点图的线性趋势。曲线的两侧可能相互抵消。"),
]
OR = [
    ("黄金分割法", "单峰函数求最小值。先比较两个试探点的函数值。"),
    ("区间取舍", "如果左试探点的函数值更大，舍去左侧外段。"),
]


def populate(api, now):
    from school import clock
    courses = []
    for name, pages, until in [("计量经济学", ECON, 2), ("运筹学", OR, 4)]:
        api._library.chunk(base64.b64encode(deck(pages)), True)
        doc = api._library.ingest(name + ".pptx", dict(goal="points", start=now.date().isoformat(), minutes=30))
        key = api._school.call("enroll", dict(ids=[doc["id"]], name=name), now)["selected"]
        date = now + timedelta(days=until)
        api._school.call("course", dict(k=key, exam=clock(date.replace(hour=9, minute=0)),
                                      due="", scope="独立解释每一步的依据"), now)
        courses.append(key)
    api._school.call("quiz", dict(k=courses[0]), now)
    return courses[0]


def begin(api):
    # A known starting time makes the optional next-day jump repeatable at any hour.
    date = datetime.now().replace(hour=18, minute=0, second=0, microsecond=0)
    api._school.simulated_time = date
    api._last = populate(api, date)
    api._sample = api._last


def launch_sample():
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = os.environ.copy()
    for key in ("DEEPSEEK_API_KEY", "DSKEY", "DASHSCOPE_API_KEY", "MINERU_API_KEY"):
        env.pop(key, None)
    # A PyInstaller child must not share the lifecycle of the parent unpack directory.
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    cmd = [sys.executable]
    if not getattr(sys, "frozen", False):
        cmd.append(str(Path(__file__).with_name("desktop.py")))
    subprocess.Popen([*cmd, "--sample"], env=env, creationflags=subprocess.CREATE_NO_WINDOW)
