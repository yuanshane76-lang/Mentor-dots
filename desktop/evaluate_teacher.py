"""Explicit opt-in only. Exercise the desktop with a synthetic deck and the configured DeepSeek service."""
import argparse
import base64
from datetime import datetime, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from app import HOME
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import deck


def evaluate(connection, count, output):
    rows = []
    with TemporaryDirectory() as path:
        def start():
            api = Desktop(Path(path), enable=False)
            api._connection = connection
            api._model = connection.model
            api._teachers_enabled = True
            api._school.simulated_time = datetime(2028, 1, 4, 12)
            request = api._bots.worker.ask

            def observe(service, context, **kwargs):
                row = {"task": context["lesson"]["本轮任务"], "model": service.model}
                before = time.monotonic()
                rows.append(row)
                try:
                    reply = request(service, context, **kwargs)
                    row.update({key:reply[key] for key in ("calls","tools","usage","reply") if key in reply})
                    row["actions"] = list(reply["actions"])
                    return reply
                finally:
                    row["seconds"] = round(time.monotonic()-before, 2)
                    output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
                    print(row, flush=True)
            api._bots.worker.ask = observe
            return api

        api = start()
        try:
            ids = []
            for title, body in [
                ("离散优化基础", "自由变量是还没有确定取值的变量。固定变量的值已确定。符号 # 代表尚未决定。"),
                ("基础构造型搜索算法", "从所有分量都自由的初始部分解 x(0) = (#, #, #) 开始。\n每次选择一个自由分量并赋值，必须保留扩展成可行解的可能性。\n所有分量都固定后停止。")]:
                api._library.chunk(base64.b64encode(deck([(title,body)])),True)
                doc = api._library.ingest(title+".pptx",dict(goal="points",minutes=30,start="2028-01-04"))
                ids.append(doc["id"])
            course = api.desk("enroll",dict(name="运筹学",ids=ids,quick=True,cloud=False))["selected"]
            api.desk("profile",dict(k=course,background="没有学过算法",style="先举一个生活例子，再讲术语"))
            api.desk("select",dict(k=course,doc=ids[1],page=1))
            steps = [
                ("lesson",{}),
                ("chat",dict(text="没看懂，为什么有三个井号？")),
                ("chat",dict(text="还是没懂，自由和取值为 0 有什么区别？换个例子。")),
                ("quiz",{}),
                ("chat",dict(text="我想先把三个位置都写成0，这样算还没决定吗？先提示我。")),
                ("chat",dict(text="我今晚只有四十分钟，能帮我告诉班主任吗？")),
                ("handoff",{}),
                ("chat",dict(text="昨天我卡在哪里了？接着那里讲。")),
            ]
            for i,(op,args) in enumerate(steps[:count]):
                if i==2:
                    api._bots.close()
                    api=start()
                if i==7:
                    api._school.simulated_time+=timedelta(days=1)
                if op=="handoff":
                    api._bots.tick()
                    state=api.desk("get",{})
                    print("Pending schedule:",(state.get("proposal") or {}).get("today"),flush=True)
                else:
                    state=api.desk(op,dict(k=course,**args))
                if "error" in state:
                    raise ValueError(state["error"])
                room=state["rooms"][course]
                if room["proof"] or state["plan"]:
                    raise AssertionError("An unverified answer or proposed plan was committed")
        finally:
            api._bots.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-deepseek", action="store_true", required=True, help="Calls the saved active service and incurs API charges")
    parser.add_argument("--turns", type=int, choices=range(1,9), required=True)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a fresh report path to preserve earlier results")
    service=ModelSettings(HOME).active()
    if not service or service.provider!="deepseek":
        parser.error("No active DeepSeek configuration")
    evaluate(service,args.turns,args.output)
