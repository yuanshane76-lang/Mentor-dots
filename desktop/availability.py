"""Recognize today's study budget locally, without mutating the schedule.

Pass the previous result for a same-conversation correction. No free text
or course data is retained in the result.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from fractions import Fraction

_DIGITS = "零一二三四五六七八九"
_ZH = re.compile(r"[零一二三四五六七八九十百千]+")


def _number(match):
    chars = match[0]
    if not re.search("[十百千]", chars):
        return "".join(str(_DIGITS.index(ch)) for ch in chars)
    total = digit = 0
    for ch in chars:
        if ch in _DIGITS:
            digit = _DIGITS.index(ch)
        else:
            total += (digit or 1) * {"十": 10, "百": 100, "千": 1000}[ch]
            digit = 0
    return str(total + digit)


def _normalize(text):
    q = unicodedata.normalize("NFKC", text[:800]).lower()
    q = re.sub(r"\s+", "", q).translate(str.maketrans("两俩〇鐘頭時個點", "二二零钟头时个点"))
    q = re.sub(r"(?<=[\d半])(?:hours?|hrs?|h)(?![a-z])|钟头", "小时", q)
    q = re.sub(r"(?<=\d)(?:minutes?|mins?|m)(?![a-z])", "分钟", q)
    q = _ZH.sub(_number, q)
    q = re.sub(r"(?<=\d)点(?=\d+(?:个)?小时)", ".", q)
    q = re.sub(r"(\d+)个?半(?:个)?小时", r"\1小时半", q)
    q = q.replace("半个小时", "半小时").replace("个小时", "小时")
    q = re.sub(r"(?<=\d)个半钟(?!头)", "小时半", q)
    q = re.sub(r"(?<=\d)个钟(?!头)|(?<=半)个?钟(?!头)", "小时", q)
    return q


_NUM = r"\d+(?:\.\d+|/\d+)?"
_DURATION = re.compile(
    rf"(?<![\d./])(?:(?P<h>{_NUM})小时(?P<half>半)?|半小时|"
    rf"(?P<quarter>\d+)刻钟?|(?P<m>{_NUM})分(?:钟)?)"
)
_PERIOD = r"凌晨|清晨|早晨|早上|上午|午休|中午|下午|傍晚|晚上|今晚|今早|今晨|夜里|晚间|晚|早"
_CLOCK = r"(?:\d{1,2}:\d{2}|\d{1,2}(?:点|时)(?!间|长)(?:半|[123]刻钟?|\d{1,2}分?)?)"
_RANGE = re.compile(
    rf"(?P<p>{_PERIOD})?(?:从)?(?P<a>现在|{_CLOCK}|\d{{1,2}})"
    rf"(?:开始)?(?:一直)?(?:到|至|[-~—–～→])(?P<q>{_PERIOD})?(?P<b>{_CLOCK})(?:止|结束)?"
)
_POINT = re.compile(rf"(?P<p>{_PERIOD})?(?P<a>{_CLOCK})")


def _clock(raw, period, now):
    if raw == "现在":
        return now
    h, *suffix = re.split("[:点时]", raw)
    hr = int(h)
    m = suffix[0].rstrip("分") if suffix else ""
    minute = 30 if m == "半" else 15 * int(m[0]) if "刻" in m else int(m or 0)
    if hr > 24 or minute > 59 or hr == 24 and minute:
        raise ValueError
    if period in ("中午", "午休"):
        if 1 <= hr <= 6:
            hr += 12
    elif period in ("下午", "傍晚", "晚上", "今晚", "夜里", "晚间", "晚") and 1 <= hr < 12:
        hr += 12
    return hr * 60 + minute


def _slot(start, length):
    return [f"{start // 60:02d}:{start % 60:02d}", length]


def _times(q, now):
    """Yield spans with minutes and (if supplied) an absolute start."""
    found = []
    masked = list(q)
    for m in _RANGE.finditer(q):
        context = re.search(rf"({_PERIOD})[^,。;!?]{{0,6}}$", q[:m.start()])
        p = m["p"] or (context[1] if context else "")
        start = _clock(m["a"], p or m["q"], now)
        end = _clock(m["b"], m["q"] or p, now)
        if end <= start and not m["q"] and 6 * 60 <= start < 12 * 60 and end < 6 * 60:
            end += 12 * 60
        if end <= start or end > 1440 or start < now:
            raise ValueError
        found.append((m.start(), m.end(), end - start, start))
        masked[m.start():m.end()] = " " * len(m[0])
    remaining = "".join(masked)
    points = list(_POINT.finditer(remaining))
    # Never count a clock minute suffix as a duration.
    remaining = _POINT.sub(lambda m: " " * len(m[0]), remaining)
    for m in _DURATION.finditer(remaining):
        if m["h"]:
            duration = Fraction(m["h"]) * 60 + (30 if m["half"] else 0)
        elif m["quarter"]:
            duration = Fraction(m["quarter"]) * 15
        elif m["m"]:
            duration = Fraction(m["m"])
        else:
            duration = Fraction(30)
        if duration.denominator != 1 or not 0 <= duration <= 1440:
            raise ValueError
        start = None
        if points:
            prev = next((t for t in reversed(points) if t.end() <= m.start()), None)
            if prev and not re.search("[,;。!?]", q[prev.end():m.start()]):
                start = _clock(prev["a"], prev["p"], now)
        found.append((m.start(), m.end(), int(duration), start))
    return sorted(found)

_TODAY = re.compile(r"今天|今日|今晚|今夜|今儿|今早|今晨|现在|这会|待会|等会|睡前|今晚|下午|晚上|上午|中午|午休|早上|傍晚|夜里")
_OTHER_DAY = re.compile(r"明天|明日|明早|明晚|后天|昨[天晚日]|前天|上周|下周|周末|每天|每日|周[1-7日天]|星期[1-7日天]|平时|下次|改天")
_OTHER = re.compile(r"同学|室友|舍友|同桌|队友|朋友|别人|同事|弟弟|妹妹|哥哥|姐姐|妈妈|爸爸|同伴|(?<!其)[他她]|小[王李张明红]|大伙|大家|我们班")
_PLAN = re.compile(r"排课|排[1个下]|重排|重新排|课表|排进|排上|安排行程|排时间|排学习|排复习|帮我[排安规]|计划表|时间表|排个|排[好为到]|列个计划|调课|规划[下1]|分配时间")
_AVAILABLE = re.compile(
    r"只有|只是剩|仅有|只剩|剩下|还剩|剩余|还[有能可]|总共|1共|加起来|就剩|就这|至多|最多|空[闲余档挡当]|[有腾抽挤留]空|有时间|有[个约]?\d|有半|"
    r"可用|能用|供我|可以|腾|挤|拿出|留出|留给|安排出|抽[出得]|[能可想打算计划要][^,。;!?]{0,6}(?:学|复习|看书|自习|刷题|读书|备考|练习)|"
    r"学习时间|复习时间|自习时[间长]|学习时长|时间(?:是|有|就|为|只有|仅|剩|限制|预算)|能拿|可以拿|学得了|分给|专心|空出|空着"
)
_STUDY = re.compile(r"学习|自习|看书|学(?:习|高数|数学|统计)?|刷题|备考|复习|做题|练习|温书|读书|写作业")
_ASK = re.compile(r"不懂|不明白|没懂|没看明白|不会|做不[出对]|没弄懂|请教|求助|讲[讲解下]|讲1|解释|卡[在住了]|为什么|怎么[算解做]|帮我看|提示|这[道个]题|这个知识点|这[一1]?步|这段|接着讲|继续讲|推导")
_HOLD = re.compile(
    r"(?:不[要用想着需]|别|免|不必|无需|拒绝|不许|暂缓|不)(?:再|先|要|让|给我|帮我|自动|麻烦|给|你|班主任|老师|变更|去|动|调整|管|改|做|新建|生成|碰|重新|我)*"
    r"(?:改|动|排|调|安排|计划|课表|草案|提案|规划|更改|打扰班主任|切到班主任)|"
    r"保持原|按原|保留原|(?:课表|原计划|草案|安排|时间表).{0,5}(?:不动|不变|照旧|别动|保持|别改|不用改)|自己(?:安排|来排)|没说|没提|谁说|没让"
)
_PAST = re.compile(r"(?:[用花做耗学看写听等读刷练想算讲卡过]了|已经|刚刚|刚才|才用|花费|耗时|用时|上了|过了|总耗|过去|之前|原本|原来|刚学|已学|完了|课上了|花掉|用掉|学完|用去|学过|学到现在|实际上用)")
_NOT_BUDGET = re.compile(
    r"考试时长|卷子|倒计时|[闹定计]时|闹钟|番茄钟|提醒|叫我|催我|休息|吃饭|睡觉|上班|开会|通勤|回家|视频|听课|上课|录播|网课|讲座|路上|车程|约会|比赛|请假|"
    r"再等|等我|请用|麻烦用|讲[解了]?[个到]?|请.{0,2}讲|做完这|写完这|这道题|这[1个]题|这节|完成这|道题|考试时间|测试时长|花费|花多|够不够|够吗|合理吗|能不能讲|看完吗|做完吗|"
    r"假[设如]|如果|要是|举例|比如|题目|例题|每次|每个|每科|每门|还要等|显示|换算|等于|什么意思|怎么[算换]|草案[里的]|课表[里上显示]"
)
_CORRECTION = re.compile(r"改[为成到下1]|更正|修正|纠正|不对|说错|打错|重算|换[成到]|其实是|应该是|我[是指说]|[不没]是|调整[到为成]|缩[到短]|延[长后]|减[少去掉]|增加|追加|多[排加]|少[排了]|再加|提前|推迟|只剩|还剩|还有|只能|重新[算排]|照旧|就按|按这|算上")
_HELP = "这是今天还能用于学习的总时长，还是已经用掉的时间？可以直接告诉我剩下多少分钟。"
_HOWLONG = "今天一共能用多少时间学习？可以说具体分钟数，或几段空闲时间。"
_CHECK = "我没把握算对这段时间。请告诉我今天还剩多少分钟，或给出明确的起止时间。"


def parse(text: str, now: datetime, previous: dict | None = None) -> dict:
    """Return the intent, today's minutes and optional exact windows, without side effects."""
    q = _normalize(text)
    day = now.date().isoformat()
    current = now.hour * 60 + now.minute
    handoff = bool(_ASK.search(q))

    def result(kind="none", minutes=None, slots=None, prompt=""):
        return dict(kind=kind, minutes=minutes, day=day, slots=slots or [],
                    prompt=prompt, handoff=handoff)

    def ask(prompt=_CHECK):
        return result("clarify", prompt=prompt)

    if not q:
        return result()
    if re.search("免打扰|今天别催|今晚别催|今天不要催|今天别提醒", q) and not re.search("取消免打扰|关闭免打扰|什么是免打扰", q):
        return result("quiet")
    if _HOLD.search(q) or re.search(r"[不没]是(?:今天|今日|今晚)|[不没]要排|别安排", q):
        return result()

    # A later correction overrides its rejected value. Earlier availability in a
    # quoted/example sentence must not turn a third party into the student.
    prev = previous or {}
    if prev.get("day") != day or prev.get("kind") not in ("plan", "clarify"):
        prev = {}
    correction = bool(prev and _CORRECTION.search(q))
    invited = prev.get("kind") == "clarify"
    if invited and re.fullmatch(r"\d{1,4}", q):
        q += "分钟"
    if _OTHER.search(q):
        pivot = re.search(r"[,。;!?](?:但|不过|而|可是|其实|然后)?(?:今天|今晚)?我(?:自己|今天|本人|今晚|这边|只能|还有|只有|只剩)", q)
        if not pivot or _OTHER.search(q[pivot.end():]):
            return result()
        q = q[pivot.start()+1:]
    dates = list(_OTHER_DAY.finditer(q))
    if dates:
        today = re.search(r"今天|今日|今晚|今夜|今儿|现在|这会", q[dates[-1].end():])
        if not today:
            if not re.search("今天|今日|今晚|今儿", q[:dates[0].start()]):
                return result()
            q = q[:dates[0].start()]
        else:
            q = q[dates[-1].end()+today.start():]
    explicit = bool(_PLAN.search(q))
    today = bool(_TODAY.search(q))
    wanted = explicit or bool(_AVAILABLE.search(q))
    if re.search(r"(?:没空|没时间|不能学|学不了|无法学习|不学了|休息[1一]天|没有时间)", q) and today and not re.search(r"\d|半", q):
        return result("plan", 0)
    if re.search(r"不确定|还不[清知]|没[有]?定|说不准|也许|可能.*(?:分钟|小时)|看情况|还是.{0,6}(?:分钟|小时)|\d[到至~\-]\d+(?:分钟|小时)", q):
        return ask(_HOWLONG) if wanted or today else result()
    try:
        times = _times(q, current)
    except (ValueError, ZeroDivisionError):
        return ask() if wanted or today or correction else result()
    if not times:
        if explicit and not _PAST.search(q) and not _NOT_BUDGET.search(q):
            return ask(_HOWLONG)
        return result()

    # Classify individual mentions. Past work and other tasks can precede a
    # valid remaining budget. Never add them to the available total.
    keep = []
    for i,(start, end, minutes, clock) in enumerate(times):
        left = q[times[i-1][1] if i else 0:start]
        right = q[end:times[i+1][0] if i+1 < len(times) else len(q)]
        before = re.split(r"[,。;!?]",left)[-1]
        after = re.split(r"[,。;!?]",right)[0]
        if _PAST.search(before) or re.match(r"(?:才|过去|前|以前|之前|后提醒|以后提醒|后叫)",after):
            continue
        if _NOT_BUDGET.search(before) or re.match(r"(?:的)?(?:提醒|讲解|视频|课|考试|够|能看|能写|计时|后|之前|再来|再问|再找|再提醒|再叫)", after):
            continue
        if re.search(r"不是$|原先是$|原计划是$",before) or ("改成" in right and i+1<len(times)):
            continue
        if re.search(r"以前|之前|不是我|假如|要是|如果|假设|比如|举例|题目里|课表里", q[:start]) and not re.search(r"[，,。]现在", q[:start]):
            continue
        keep.append((start, end, minutes, clock))
    if not keep:
        return result()
    if not wanted and not correction and not invited and not today and not _STUDY.search(q):
        return result()
    if not explicit and not correction and not invited:
        if re.search(r"够[吗不么]|来得及|能否|[能可]不[能可]|可以吗|能吗|行吗|[用花]多久|怎么[算换]|换算|为什么|每[天周]|等于|要多久",q):
            return result()
        if not wanted and not _STUDY.search(q):
            return ask(_HELP) if today else result()
        if not today and not re.search(r"只剩|还剩|剩余|现在|有空|还能|我[能可想]|挤出|空闲",q):
            return result()
    total = sum(t[2] for t in keep)
    if len(keep) > 1 and re.search(r"共计|总共|1共|合计|加起来|总计",q[keep[-2][1]:keep[-1][0]]):
        if sum(t[2] for t in keep[:-1]) != keep[-1][2]:
            return ask()
        keep = keep[:-1]
        total = sum(t[2] for t in keep)
    exact = [t for t in keep if t[3] is not None]
    if exact and len(exact)!=len(keep):
        return ask()
    windows = sorted((t[3],t[2]) for t in exact)
    if correction and not windows:
        old = prev.get("minutes")
        if isinstance(old,int):
            if re.search("增加|延长|再加|追加|多排|多加",q) and not re.search("到|为|成",q):
                total += old
            elif re.search("减少|缩短|减去|少排|减掉",q) and not re.search("到|为|成",q):
                total = old-total
        prior_slots=prev.get("slots") or []
        if prior_slots:
            if len(prior_slots)>1:
                return ask("要调整哪段空档？请告诉我新的起止时间。")
            old_start=_clock(prior_slots[0][0],"",current)
            windows=[(old_start,total)]
    if total < 0 or total > 1440-current:
        return ask()
    last=current
    for start,minutes in windows:
        if start < last or start+minutes>1440:
            return ask()
        last=start+minutes
    return result("plan",total,[_slot(start,n) for start,n in windows])

