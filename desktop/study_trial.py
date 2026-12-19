"""Offline cross-over study. Standard library only. Run --help for the two stages."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
import json
from pathlib import Path
import re

HOUR = 3_600_000
NAME = "md-pilot-1"
CODE = re.compile("[0-9a-f]{16}")
ANSWER = re.compile(r"(?:\d+/[1-9]\d*|(?:\d+(?:\.\d+)?|\.\d+)%?)", re.ASCII)
TARGET = {"A": Fraction(5,16), "B": Fraction(6, 25)}
RUBRIC = {
    "A": "在已触发提示的16笔中取样，分子是其中5笔异常",
    "B": "在已进入复查的25份中取样，分子是其中6份需修订",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(raw):
    require(isinstance(raw, str) and len(raw) <= 30 and ANSWER.fullmatch(raw), "答案格式有误")
    return Fraction(raw.rstrip("%")) / (100 if raw.endswith("%") else 1)


def epoch(value):
    require(type(value) is int and 0 < value < 10**14, "非法时间戳")
    return value


def validate(row):
    require(isinstance(row, dict) and row.get("schema") == NAME, "数据版本不符")
    require(CODE.fullmatch(row["id"]) and type(row["version"]) is int and row["version"] > 0, "编号或版本有误")
    require(row["mode"] in ("learning", "reminder"), "试用类型错误")
    require(type(row["arm"]) is int and row["arm"] in range(1, 5), "方案错误")
    start = epoch(row["start"])
    rounds = row["rounds"]
    require(isinstance(rounds, list) and len(rounds) <= 2, "试用轮数无效")
    anchor = row.get("anchor")
    learning = row["mode"] == "learning"
    if anchor is not None:
        require(learning and epoch(anchor) >= start and len(rounds) == 2, "订正时间无效")
    if not learning and rounds:
        require(len(rounds) == 2 and rounds[1]["due"] - rounds[0]["due"] >= HOUR, "预约时间错误")
    for i, r in enumerate(rounds):
        order = i if row["arm"] <= 2 else 1-i
        method = (("guided" if learning else "booked") if i == row["arm"] % 2
                  else ("direct" if learning else "todo"))
        require(r["method"] == method, "讲解或提醒顺序错误")
        if learning:
            require(r["key"] == "AB"[order], "题组顺序错误")
            if anchor is None:
                require(not any(k in r for k in ("open", "answer", "sent", "reason")), "尚未订正，不能复测")
                continue
            require(start <= epoch(r["entered"]) <= epoch(r["done"]) <= anchor, "订正顺序错误")
            require(CODE.fullmatch(r["blind"]), "盲评编号无效")
            start_at, end = anchor+24*HOUR, anchor+72*HOUR
        else:
            require(r["item"] == order, "提醒题组错误")
            start_at = epoch(r["due"])
            end = start_at + HOUR//2
            require(start_at >= start and epoch(r["end"]) == end, "预约窗口错误")
            if r["method"] == "todo":
                require(not any(k in r for k in ("requested", "shown", "clicked", "rating")), "待办轮混入通知")
            if "requested" in r:
                require(start_at <= epoch(r["requested"]) <= start_at+60_000, "发出通知超时")
            for field in ("shown", "clicked"):
                if field in r:
                    require(epoch(r[field]) >= epoch(r["requested"]), "通知记录顺序错误")
            if "rating" in r:
                require(r["rating"] in ("unseen", "helpful", "neutral", "intrusive"), "无效自报")
        if "open" in r:
            require(start_at <= epoch(r["open"]) <= end and epoch(r["end"]) == end, "不在作答窗口内")
        if "answer" in r:
            number(r["answer"])
            require(r["open"] <= epoch(r["answered"]) <= end, "首答超出窗口")
        if "sent" in r:
            require("answer" in r and r["answered"] <= epoch(r["sent"]) <= end, "交卷顺序错误")
            if learning:
                require(isinstance(r["reason"], str) and 0 < len(r["reason"].strip()) <= 120, "理由长度有误")
                require(type(r["alone"]) is bool, "缺少独立完成自报")
    return row


def read_records(folder, withdrawn=()):
    """Snapshots are cumulative. Never let a second snapshot change a locked first answer."""
    snapshots = {}
    for path in sorted(Path(folder).glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict) and raw.get("id") in withdrawn:
                continue
            row = validate(raw)
            snapshots.setdefault(row["id"], []).append(row)
        except (ValueError, KeyError, IndexError, TypeError) as err:
            raise ValueError(f"{path.name} 数据不完整或不一致") from err
    result = []
    for person, versions in sorted(snapshots.items()):
        versions.sort(key=lambda s: s["version"])
        for x, y in zip(versions, versions[1:]):
            require(x["version"] != y["version"] or x == y, f"{person} 同一版本存在冲突")
            for field in ("mode", "start", "arm", "anchor"):
                require(field not in x or x[field] == y.get(field), f"{person} 分组或时间变化")
            require(len(x["rounds"]) <= len(y["rounds"]), f"{person} 试用记录缺失")
            for old, new in zip(x["rounds"], y["rounds"]):
                for k, v in old.items():
                    if k == "steps":
                        require(new[k][:len(v)] == v, "初始作答有冲突")
                    else:
                        require(new.get(k) == v, f"{person} 先前作答或题目被修改")
        result.append(versions[-1])
    require(result, "没有可分析的记录")
    tokens = [r["blind"] for s in result if "anchor" in s for r in s["rounds"]]
    require(len(tokens) == len(set(tokens)), "重复盲评编号")
    return result


def save_csv(path, fields, rows):
    with Path(path).open("x", encoding="utf-8-sig", newline="") as stream:
        out = csv.DictWriter(stream, fieldnames=fields)
        out.writeheader()
        out.writerows(rows)


def blinded(records, end):
    result = []
    for s in records:
        if "anchor" not in s or end < s["anchor"]+72*HOUR:
            continue
        for r in s["rounds"]:
            if "sent" not in r:
                continue
            # Only free text carries respondent language. Prefix it to avoid spreadsheet formulas.
            result.append(dict(token="T"+r["blind"], item=r["key"], reason="理由　"+r["reason"],
                               rubric=RUBRIC[r["key"]], grade=""))
    return sorted(result, key=lambda r: r["token"])


def read_grades(path, expected):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        data = {}
        for row in csv.DictReader(stream):
            token = row["token"]
            require(token not in data and row["grade"] in ("0", "1"), "需逐条独立盲评，填写 0 或 1")
            data[token] = int(row["grade"])
    require(set(data) == {x["token"] for x in expected}, "盲评清单和已交卷样本不一致，请核对截止时间与导出文件")
    return data


def outcome(r, grades):
    if "open" not in r:
        return "no_return_record"
    if "sent" not in r:
        return "unfinished"
    if not r["alone"]:
        return "assisted"
    if number(r["answer"]) != TARGET[r["key"]]:
        return "incorrect"
    return "pass" if grades["T"+r["blind"]] == 1 else "reason_incorrect"


def analyze(records, grades, end):
    """Use a full observation window, including registered learners who supplied no later export."""
    counts = Counter()
    modes = {k: Counter() for k in ("guided", "direct")}
    alerts = {k: Counter() for k in ("booked", "todo")}
    ratings = Counter()
    pairs, reminders, paired = [], [], Counter()
    for s in records:
        rounds = s["rounds"]
        if s["mode"] == "reminder":
            if not rounds or end < rounds[1]["end"]:
                counts["reminder_pending"] += 1
                continue
            counts["reminder_mature"] += 1
            pair = {"code": s["id"], "rotation": s["arm"]}
            for r in rounds:
                c = alerts[r["method"]]
                c["denominator"] += 1
                for k in ("requested", "shown", "clicked", "open", "sent", "error"):
                    c[k] += int(k in r and (k == "error" or r[k] <= end))
                passed = "sent" in r and number(r["answer"]) == (Fraction(1,4), Fraction(3,10))[r["item"]]
                c["answer_correct"] += int(passed)
                pair[r["method"]] = "correct" if passed else ("wrong" if "sent" in r else "no_submit_record")
                if r["method"] == "booked":
                    ratings[r.get("rating","unknown")] += 1
                    pair["rating"] = r.get("rating", "unknown")
                    pair["notification"] = ("requested" if "requested" in r else r.get("suppressed","unknown"))
            reminders.append(pair)
            continue
        if "anchor" not in s:
            counts["not_corrected"] += 1
            continue
        if end < s["anchor"]+72*HOUR:
            counts["pending"] += 1
            continue
        counts["mature"] += 1
        counts["returned_any"] += int(any("open" in r for r in rounds))
        pair = {"code": s["id"], "rotation": s["arm"]}
        for r in rounds:
            bucket = modes[r["method"]]
            status = outcome(r, grades)
            bucket["denominator"] += 1
            bucket["opened"] += int("open" in r)
            bucket["submitted"] += int("sent" in r)
            bucket["answer_correct"] += int("sent" in r and number(r["answer"]) == TARGET[r["key"]])
            bucket[status] += 1
            pair[r["method"]] = status
        winner = ("both" if pair["guided"] == "pass" and pair["direct"] == "pass" else
                  "guided_only" if pair["guided"] == "pass" else
                  "direct_only" if pair["direct"] == "pass" else "neither")
        paired[winner] += 1
        pairs.append(pair)
    for c in modes.values():
        for k in ("no_return_record","unfinished","incorrect","reason_incorrect","assisted","pass",
                  "denominator","opened","submitted","answer_correct"):
            c.setdefault(k, 0)
        c["independent_pass_rate"] = c["pass"]/c["denominator"] if c["denominator"] else None
    totals = {k: counts[k] for k in ("not_corrected","pending","mature","returned_any","reminder_pending","reminder_mature")}
    return dict(cutoff_utc=datetime.fromtimestamp(end/1000,timezone.utc).isoformat(), participants=totals,
                education=modes, paired=paired, reminder=alerts, self_reported_notifications=ratings,
                caveat="缺少后续导出和未返回无法区分，成熟登记均进入分母。仅描述记录，不作因果判断。"), pairs, reminders


def main():
    parser = argparse.ArgumentParser(description="离线试点盲评与配对分析，输入目录仅放登记及最终 JSON。")
    parser.add_argument("stage", choices=["blind","report"])
    parser.add_argument("records", type=Path)
    parser.add_argument("grades", type=Path, help="盲评 CSV。第一阶段写入，第二阶段读入。")
    parser.add_argument("--until", required=True, help="两次使用相同截止时间，含时区，如 2027-01-15T18:00+08:00")
    parser.add_argument("--out", type=Path, help="report 阶段指定尚未创建的输出目录")
    parser.add_argument("--exclude", action="append", default=[], help="撤回编号，多位可重复使用")
    args=parser.parse_args()
    cutoff=datetime.fromisoformat(args.until)
    require(cutoff.tzinfo is not None, "截止时间需要标明时区")
    end=int(cutoff.timestamp()*1000)
    require(end <= int(datetime.now(timezone.utc).timestamp()*1000), "不能用未来时间补齐观察窗")
    require(all(CODE.fullmatch(x) for x in args.exclude), "撤回编号格式错误")
    records=read_records(args.records, args.exclude)
    sheet=blinded(records,end)
    if args.stage=="blind":
        save_csv(args.grades, ["token","item","reason","rubric","grade"], sheet)
        print("待评理由",len(sheet))
        return
    require(args.out, "请使用 --out 指定新目录")
    grades=read_grades(args.grades,sheet)
    summary,pairs,alerts=analyze(records, grades, end)
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/"summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding="utf8")
    save_csv(args.out/"pairs.csv",["code","rotation","direct","guided"],pairs)
    save_csv(args.out/"reminders.csv",["code","rotation","todo","booked","notification","rating"],alerts)
    print("成熟登记",len(pairs),"独立提醒对照",len(alerts))


if __name__=="__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(str(error)) from None
