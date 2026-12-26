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
    # "四十一直到" contains a discourse marker, not minute forty-one.
    q = q.replace("仨","三").replace("一直到","直到").replace("一直至","至")
    q = re.sub(r"(?:别|不要|不用)排(?:太多|太满|太紧|太晚|超时)", "适量安排", q)
    q = _ZH.sub(_number, q)
    q = re.sub(r"(?<=\d)点(?=\d+(?:个)?小时)", ".", q)
    q = re.sub(r"(\d+)分之(\d+)(?=(?:个)?小时)", r"\2/\1", q)
    q = re.sub(r"(\d+)个?半(?:个)?小时", r"\1小时半", q)
    q = q.replace("半个小时", "半小时").replace("个小时", "小时")
    q = re.sub(r"(?<=\d)个半钟(?!头)", "小时半", q)
    q = re.sub(r"(?<=\d)个钟(?!头)|(?<=半)个?钟(?!头)", "小时", q)
    # A trailing minute count is commonly written without the unit.
    q = re.sub(r"(?<=小时)([0-5]?\d)(?=$|[，,。！？!?]|能|学|复习)", r"\1分钟", q)
    return q


_NUM = r"\d+(?:\.\d+|/\d+)?"
_DURATION = re.compile(
    rf"(?<![\d./])(?:"
    rf"(?P<h>{_NUM})小时(?:(?P<half>半)|(?:零|又)?(?P<extra>\d+)分钟?)?|"
    rf"半小时|(?P<quarter>\d+)刻钟?|(?P<m>{_NUM})分(?:钟)?)"
)
_PERIOD = r"凌晨|清晨|早上|上午|午休|中午|下午|傍晚|晚上|晚间|夜里|今晚|今早|今晨|早晨|早|晚"
_CLOCK = r"(?:\d{1,2}:\d{2}|\d{1,2}(?:点|时)(?!间|长)(?:半|[123]刻钟?|\d{1,2}分?)?)"
_RANGE = re.compile(
    rf"(?P<p>{_PERIOD})?(?:从)?(?P<a>现在|{_CLOCK}|\d{{1,2}})"
    rf"(?:整)?(?:开始)?(?:一直|直)?(?:能|可以)?(?:学习?|自习|复习|看书)?"
    rf"(?:到|至|[-~—–～→])(?P<q>{_PERIOD})?(?P<b>{_CLOCK})(?:止|结束)?"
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
    elif hr == 12 and period in ("晚上", "今晚", "夜里", "晚间", "晚"):
        hr = 24
    elif period in ("下午", "傍晚", "晚上", "今晚", "夜里", "晚间", "晚") and 1 <= hr < 12:
        hr += 12
    return hr * 60 + minute


def _slot(start, length):
    return [f"{start // 60:02d}:{start % 60:02d}", length]


def _period(m, q):
    """Use an explicit time-of-day prefix, else inherit it within a clause."""
    if m["p"]:
        return m["p"]
    context = re.search(rf"({_PERIOD})[^,。;!?]{{0,10}}$", q[:m.start()])
    if context:return context[1]
    # "我只有晚上有空，七点到九点" inherits an unambiguous period
    # from the preceding clause, but two different ranges never share it.
    prior=q[:m.start()].rstrip(",")
    if not _POINT.search(prior):
        last=list(re.finditer(_PERIOD,prior))
        if last and len(prior)-last[-1].end()<=12:
            return last[-1][0]
    return ""


def _times(q, now):
    """Collect (offsets, minutes, exact start if known) without double counts."""
    found = []
    masked = list(q)
    for m in _RANGE.finditer(q):
        p = _period(m, q)
        implied = m["q"]
        # 11:30 to 1 pm crosses noon. Do not force the first endpoint to 23:30.
        if not p and implied in ("下午","中午","午休") and _clock(m["a"],"",now)>=8*60:
            implied=None
        start = _clock(m["a"], p or implied, now)
        end = _clock(m["b"], m["q"] or p, now)
        if end <= start and not m["q"] and 6 * 60 <= start <= 12 * 60 and end < 6 * 60:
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
            duration = Fraction(m["h"]) * 60 + (30 if m["half"] else int(m["extra"] or 0))
        elif m["quarter"]:
            duration = Fraction(m["quarter"]) * 15
        elif m["m"]:
            duration = Fraction(m["m"])
        else:
            duration = Fraction(30)
        if duration.denominator != 1 or not 0 <= duration <= 1440:
            raise ValueError
        start = None
        prev = next((t for t in reversed(points) if t.end() <= m.start()), None)
        if prev and not re.search("[,;。!?]", q[prev.end():m.start()]):
            start = _clock(prev["a"], _period(prev, q), now)
        found.append((m.start(), m.end(), int(duration), start))
    return sorted(found)


_TODAY = re.compile(
    r"今天|今日|今晚|今夜|今儿|今早|今晨|现在|这会|待会|等会|睡前|白天|下午|晚上|上午|中午|午休|早上|傍晚|夜里"
)
_OTHER_DAY = re.compile(
    r"明[天日早晚]|后天|昨[天晚日]|前天|[上下本这]周|周末|每天|每日|每周|周[1-7日天]|星期[1-7日天]|平时|下次|改天|每晚"
)
_OTHER = re.compile(
    r"同学|室友|舍友|同桌|队友|朋友|别人|同事|弟弟|妹妹|哥哥|姐姐|妈妈|爸爸|同伴|我[爸妈兄弟姐妹]|"
    r"你(?:今天|今晚)?(?:有空|有时间|有\d|有半)|有人问我|邻居|闺蜜|(?<!其)[他她]|小[王李张明红]|大伙|大家|我们班"
)
_PLAN = re.compile(
    r"排课|(?:列|做|给|定|做份|排).{0,10}(?:学习计划|学习安排|复习计划|时间表)|分配.{0,5}时间|排今天|排今晚|想排|给我排|帮忙排|重排|重新排|(?:更新|调整|改)(?:课表|(?:今天|今晚)?的?(?:学习)?日程)|排进|排上|排时间|排学习|排复习|排计划|帮我[排安规]|"
    r"排[1个下好为到]|列个计划|调课|规划[下1]|分配时间|(?:今天|今晚)安排|按.{1,8}排|制订计划|制定计划|做个计划|调整计划"
)
_AVAILABLE = re.compile(
    r"只有|仅有|只剩|剩下|还剩|剩余|还[有能可]|总共|1共|加起来|就剩|就这|至多|最多|空[闲余档挡当]|"
    r"[有腾抽挤留]空|有时间|有[个约]?(?:\d|半)|能挪|学习预算|复习预算|可用|能用|供我|可以|腾|挤|"
    r"拿出|留出|留给|安排出|抽[出得]|时间(?:是|有|就|为|仅|限制|预算)|能拿|分给|专心|空出|空着|能从|可从|能安排|可安排"
)
_STUDY = re.compile(r"学习?|自习|看书|刷题|备考|复习|做题|练习|温书|读书|写作业")
_ASK = re.compile(
    r"不懂|不明白|没懂|没看明白|没弄懂|算错了|还是错|不会|做不[出对]|请教|求助|讲[讲解下1]|解释|"
    r"卡[在住了]|为什么|怎么[算解做]|帮我看|提示|这[道个]题|这个知识点|这1?步|这段|继续讲|推导"
)
_HOLD = re.compile(
    r"(?:不要|不用|不想|别|不必|无需|拒绝|不许|暂缓|不需要|不(?!对|是|过|懂|会|明白|清楚|能|多|够|好意思|知道|用来))[^,;。!?]{0,6}"
    r"(?:改|动|排|调|安排|计划|课表|草案|提案|规划|更改|(?:打扰|切到)(?:班主任|[Mm]entor))|"
    r"保持原|按原|保留原|(?:课表|原计划|草案|安排|时间表).{0,5}(?:不动|不变|照旧|别动|保持|别改|不用改|不改)|"
    r"自己(?:安排|来排)|没说|没提|谁说|没让|(?:不是|没有)我(?:的)?[时空]|[不没]是(?:今天|今日|今晚)"
)
_PAST = re.compile(
    r"[用花做耗学看写听等读背刷练想算讲卡过排]了|已经|刚刚|刚才|才用|花费|耗时|用时|上了|过了|总耗|过去|之前|"
    r"本来|原本|原来|刚学|已学|完了|课上了|花掉|用掉|学完|用去|学过|学到现在|实际上用|复习完|复习了|回顾了"
)
_ACTIVITY = r"倒计时|计时|定时|闹钟|番茄钟|提醒|叫我|催我|休息|吃饭|睡觉|上班|会议|开会|通勤|回家|视频|听课|上课|录播|网课|讲座|路上|车程|约会|比赛|请假|打球|取快递|答疑"
_NOT_BUDGET = re.compile(
    _ACTIVITY + r"|考试时长|卷子|再等|等我|请用|麻烦用|讲|做完这|写完这|这道题|这[1个]题|这节|完成这|道题|"
    r"考试时间|测试时长|够不够|够吗|合理吗|能不能讲|看完吗|做完吗|题目|例题|每次|每个|每科|每门|还要等|"
    r"显示|换算|等于|什么意思|怎么[算换]|草案[里的]|课表[里上显示]|[计安][划排]表[里上]|自习室|有人问|1直在"
)
_NOT_AFTER = re.compile(
    rf"(?:的|用来|来|要去|要|去)?(?:{_ACTIVITY}|讲解|课|考试|够|能(?:搞懂|看完|学完|写完|掌握|完成|做完|弄懂|学会|理解)|再来|再问|再找|再提醒|再叫)|"
    r"才|过去|前|以前|之前|之后|以后|后|是不是|花完|做完|才做|只做|的题|的作业"
)
_CORRECTION = re.compile(
    r"不,只有|改[为成到下1]|更正|修正|纠正|不对|说错|打错|重算|换[成到]|其实是|应该是|我[是指说]|[不没]是|"
    r"调整[到为成]|缩[到短]|延[长后]|减[少去掉]|增加|追加|多[排加]|少[排了]|再加|提前|推迟|只剩|还剩|还有|只能|重新[算排]|照旧|就按|按这|算上"
)
_AMBIGUOUS = re.compile(
    r"不确定|还不[清知]|没[有]?定|说不准|也许|可能.*(?:分钟|小时)|看情况|(?<!不对,)(?:分钟|小时).{0,4}还是.{0,6}(?:分钟|小时)|"
    r"或(?:者)?.{0,5}(?:分钟|小时)|\d[到至~\-]\d+(?:分钟|小时)|(?:分钟|小时)[到至~\-].{1,5}(?:分钟|小时)|"
    r"大概有几|[几多]十?分钟|几个?小时|十几|[约差]不多半天|[约大]半天"
)
_HELP = "这是今天还能用于学习的总时长，还是已经用掉的时间？可以直接告诉我剩下多少分钟。"
_HOWLONG = "今天一共能用多少时间学习？可以说具体分钟数，或几段空闲时间。"
_CHECK = "我没把握算对这段时间。请告诉我今天还剩多少分钟，或给出明确的起止时间。"


def _personal_total(q):
    """Do not add a stated daily total to its own breakdown or a group budget."""
    clauses=re.split("[,。;!?]",q)
    for part in reversed(clauses):
        if re.search(r"总共|总计|1共|全天|合起来|合计|加起来|总时长|总时间",part):
            if (_DURATION.search(part) and not _OTHER_DAY.search(part)
                    and not _OTHER.search(part) and not _PAST.search(part)
                    and not re.search(r"每[门科人段]|两人|2个人|我们|共用|1起|和同|[以包]括|还没|可能|或者|还是",part)):
                return part
    return ""


def _scope(q):
    """Exclude other people and days without dropping a student's later correction."""
    if _HOLD.search(q.replace("别的别动", "").replace("其他不变", "")) or re.search(r"假[设如]|如果|要是|举例|比如|题目里|课表里", q):
        return ""
    if _OTHER.search(q):
        # A non-study commitment after a complete personal budget is irrelevant.
        head=re.split(r"[,。;!?]",q)[0]
        if (not _OTHER.search(head) and _DURATION.search(head) and
                _TODAY.search(head) and _STUDY.search(head) and not _DURATION.search(q[len(head):])):
            return head
        pivot = re.search(r"[,。;!?](?:但|不过|而|可是|其实|然后)?(?:今天|今晚)?我(?:自己|今天|本人|今晚|这边|只能|还有|只有|只剩)", q)
        if not pivot or _OTHER.search(q[pivot.end():]):
            return ""
        q = q[pivot.start()+1:]
    dates = list(_OTHER_DAY.finditer(q))
    if dates:
        today = re.search(r"今天|今日|今晚|今夜|今儿|现在|这会", q[dates[-1].end():])
        if not today:
            if not re.search("今天|今日|今晚|今儿", q[:dates[0].start()]):
                return ""
            q = q[:dates[0].start()]
        else:
            q = q[dates[-1].end()+today.start():]
    return q


def _budgets(q, times):
    """Select mentions describing free time, not time already spent on tasks."""
    keep = []
    for i, (start, end, minutes, clock) in enumerate(times):
        left = q[times[i-1][1] if i else 0:start]
        right = q[end:times[i+1][0] if i+1 < len(times) else len(q)]
        before = re.split(r"[,。;!?]", left)[-1]
        after = re.split(r"[,。;!?]", right)[0]
        if re.search("1直在[^,]*[,。]?(足足|约|整整)?有?$", left):
            continue
        # Durations of travel, sleep, class, or a timed assignment do not
        # describe the remaining study budget, even in a tutoring question.
        if (re.match(r"(?:我|我们)?(?:要|想|会|得|打算|需要|准备|计划|必须)?(?:去|在)?(?:"+_ACTIVITY+
                     r"|踢球|上课|开车|聚餐|社团|训练|去学校|睡|吃|洗澡|见面|约人|排练|加班|值班|图书馆闭馆|做饭)",after)
                or re.search(r"(?:去|得|要|有|是)(?:"+_ACTIVITY+r"|社团|约会|上班|培训|排练|运动|讲课)",before)):
            continue
        non_study = (re.search(r"来回|往返|路上(?:得|要|要花|花)|通勤|车程|考试(?:是|有|考|要|长)|"
                               r"比赛|工作时长|上班|睡眠|午睡|开会|排队|跑步|运动",before)
                     or re.match(r"(?:左右)?(?:可以|能|想|要|才能|用来|留给|给|打算|去)?"
                                 r"(?:睡|休息|锻炼|路程|路上|坐车|打球|收拾|吃饭|开会|上班|刷视频)",after))
        if non_study or _PAST.search(before) or _NOT_BUDGET.search(before) or _NOT_AFTER.match(after):
            continue
        if re.search(r"不是$|原先是$|原计划是$", before) or re.search("^(已经|是已经|是用掉|是过去|是已用)", after):
            continue
        if re.search(r"改[成为到]|不对|说错|更正|应该是|[,;]按$", right) and i+1 < len(times):
            continue
        keep.append((start, end, minutes, clock))
    return keep

_SHIFT = re.compile(r"推迟|提前|延后|往后挪|往前挪|后移|前移|晚点开始")
_LENGTHEN = re.compile(r"增加|延长|再加|追加|多排|多加|多学|多了|再多|加上|新增|(?<!增)加(?=\d|半)")
_SHORTEN = re.compile(r"减少|缩短|减去|少排|减掉|再少|少学|少了|减(?=\d|半)|少(?=\d|半)")
_PART = re.compile(r"第?([1-9])(?:个)?(?:时间段|时段|段|个空档)|前段|后段|最后1段")
_TO = re.compile(r"结束|截止|最后|收尾|学到")


class _NeedDetails(ValueError):
    pass


def _edit(q, prev, current, total, windows):
    """Modify only requested fields. An unspecified window cannot be chosen silently."""
    old = prev.get("minutes")
    prior = [(_clock(t, "", current), n) for t, n in prev.get("slots", [])]
    part = _PART.search(q)
    if len(prior) > 1 and not part:
        if windows and len(windows) > 1:
            return total, windows
        raise _NeedDetails("要调整哪段空档？请指定第几段和新的时间。")
    idx = 0
    if part:
        idx = int(part[1]) - 1 if part[1] else 0 if part[0] == "前段" else len(prior)-1
        if not 0 <= idx < len(prior):
            raise _NeedDetails("未找到这段空档。能确认一下原来的时间吗？")
    start = None
    if prior:
        start, old = prior[idx]
    if re.search("删除|去掉|取消", q) and part:
        prior.pop(idx)
        return sum(n for _, n in prior), prior
    if windows:
        if not part:
            return total, windows
        if len(windows) != 1:
            raise _NeedDetails(_CHECK)
        prior[idx] = windows[0]
        return sum(n for _, n in prior), prior
    if total is None:
        point = _POINT.search(q)
        if not point or old is None:
            raise _NeedDetails(_CHECK)
        value = _clock(point["a"], _period(point, q), current)
        if _TO.search(q):
            if start is None:
                raise _NeedDetails("这段空档几点开始？请告诉我完整的起止时间。")
            total = value-start
        else:
            start, total = value, old
    elif _SHIFT.search(q):
        if start is None:
            raise _NeedDetails("原来的开始时间不明确。请告诉我这段空档的起止时间。")
        delta = -total if re.search("提前|往前|前移", q) else total
        if _TO.search(q):
            total = old + delta
        else:
            start, total = start+delta, old
    elif isinstance(old, int) and not re.search(r"(?:改|调|缩短|增加|延长|减少)[到为成]", q):
        if _LENGTHEN.search(q):
            total += old
        elif _SHORTEN.search(q):
            total = old-total
    if start is None:
        return total, []
    if not prior:
        return total, [(start, total)]
    prior[idx] = (start, total)
    return sum(n for _, n in prior), prior


def parse(text: str, now: datetime, previous: dict | None = None) -> dict:
    """Read the learner's time and distinguish it from a request to change an arrangement."""
    q = _normalize(text)
    day = now.date().isoformat()
    current = now.hour * 60 + now.minute
    prior_today = previous if previous and previous.get("day") == day else {}
    continues_request = prior_today.get("kind") == "clarify" and prior_today.get("requested")
    planning = False
    # A resolved question at the start of a message is not a request for a hint.
    unresolved = [p for p in re.split("[,。;!?]",q)
                  if not re.search("懂了|已经会|明白了|不用讲|不必讲|不需要讲|别讲|我会了",p)]
    handoff = any(_ASK.search(re.sub(r"这段(?:时间|空档|时段)?(?:能学|能用|时间|$)|这段(?:时间|空档|时段)", "", p))
                  for p in unresolved)

    def result(kind="none", minutes=None, slots=None, prompt=""):
        packet = dict(kind=kind, minutes=minutes, day=day, slots=slots or [], prompt=prompt, handoff=handoff)
        if kind in ("plan", "clarify"):
            packet["requested"] = bool(planning or continues_request)
        return packet

    def ask(prompt=_CHECK, pending=None):
        response = result("clarify", prompt=prompt)
        if pending is not None:
            response["pending_minutes"] = pending
        return response

    def checked(minutes, windows):
        if minutes < 0 or minutes > 1440 - current:
            return ask()
        windows = sorted(windows)
        last = current
        for start, length in windows:
            if start < last or length <= 0 or start + length > 1440:
                return ask("时段重叠、已过或跨天了。请给出今天余下互不重叠的空档。")
            last = start + length
        return result("plan", minutes, [_slot(t, n) for t, n in windows])

    if re.search("免打扰|今天别催|今晚别催|今天不要催|今天别提醒", q) and not re.search("取消免打扰|关闭免打扰|什么是免打扰|不用免打扰|不要免打扰|别开免打扰|免打扰是什么", q) and not _OTHER_DAY.search(q):
        return result("quiet")
    # A teacher's office hours and a request for an individual drill cannot
    # be used as a personal budget. Scope before asking any scheduling question.
    if re.search(r"(?:老师|您|你)(?:好[,。]?)?(?:今天|今晚|下午|上午|晚上|明天|几点|什么时候).{0,22}(?:有空|方便|答疑|上课|下课)",q):
        return result()
    if (re.search(r"出.{0,4}题|给.{0,4}练习|练[个习]|陪我练|考考我|讲个|做个题|计时",q)
            and not _PLAN.search(q) and not re.search(r"1共|全天|可用时间|总共|只能学|剩余时间",q)):
        return result()
    # Distinguish the semantic role of a number before combining mentions.
    prior_kind=prior_today.get("kind")
    if re.search(r"翻译|译成|英语怎么|英文怎么|句英文|这个单词|单词.{0,4}意思|英文里|外语怎么|这句[话子]|这段话|怎么说|哪种|哪个更|哪个好|哪样更|哪个方法",q):
        return result()
    if (not _PLAN.search(q) and
            re.search(r"(?:坐|开|乘|搭).{0,9}(?:车|船|飞机|地铁|高铁)|(?:电脑|手机|平板|网络|机房|电池|屏幕|设备)(?:的)?(?:时间|时长|电量|使用时间)|换纸笔",q)
            and not re.search("还能学|留给学习|能复习",q)):
        return result()
    if prior_kind=="clarify" and not _HOLD.search(q):
        total_clause=_personal_total(q)
        if total_clause and _TODAY.search(q):
            q="今天"+total_clause
            handoff=False
    planning=bool(_PLAN.search(q) or re.search(
        r"排(?:个|下|排|咱|我们)|分分时间|帮我调|调整.{0,6}安排|安排.*动|"
        r"(?:帮我|给我|请|麻烦|能否).{0,8}(?:弄|列|做|订|定|排|出|写|分配|生成).{0,9}(?:计划|安排|课表|复习时间)|(?:帮我|给我).{0,4}(?:课表|计划).{0,3}(?:列|写|排|生成)|"
        r"(?:复习|学习)(?:计划|安排).{0,6}(?:帮我|给我|定|做)",q))
    if planning and not _HOLD.search(q):
        if (not _personal_total(q) and
                re.search(r"(?:给|为|其中|单独)(?:这|那|1)(?:门|科|堂)|"
                          r"(?:其余|剩下|余下|剩余)(?:的)?时间|每节|第[1-9]节",q)):
            return ask(_HOWLONG)
        if not _TODAY.search(q) and not _OTHER_DAY.search(q) and not prior_kind and not re.search("现在|只剩|还能|剩余",q):
            return ask("要排在今天吗？请说一下你今天能用于学习的总时长。")
        if re.search(r"今明|这[2几]天|这星期",q) or re.search(r"\d+天(?:内|的时间)",q):
            return ask("请按天给出空档。今天你一共能学多久？")
        if _OTHER.search(q) and re.search(r"我[和跟与]|我们",q):
            return ask("需要安排你自己的时间吗？你今天能学多久？")
        if re.search(r"每[门科段次人]|每个.{0,3}(?:课|时段)|各[学自]|[2-9]次(?:学习|自习|复习)|差了|多出|相差|[这那]块|其中.{0,7}留|拆成",q) and not _personal_total(q):
            return ask("这是其中一部分还是全天的总时间？请告诉我今天一共能学多久。")
    # Resolve scope before summing. A duration can describe a group, a day
    # under discussion or a larger free interval, not personal study time.
    if not _HOLD.search(q) and (_PLAN.search(q) or _STUDY.search(q)):
        if re.search(r"(?:今天|今日|今晚|明天|明晚)(?:和|、)?(?:或[者是]?|还是|抑或)(?:今天|今晚|明天|明晚)|日期.*(?:没定|没想好|不确定)",q):
            return ask("准备排哪一天？请告诉我日期和当天的学习总时长。")
        if (_OTHER.search(q) and re.search(r"我[和跟与]|我[们俩2]",q)
                and len(_DURATION.findall(q))>1 and not re.search("我自己|我本人",q)):
            return ask("你自己今天可以学习多久？请只给出你的总时长。")
        if re.search(r"(?:每[门科人]|各自).*(?:还是|或|不确定)|(?:还是|或者).*每[门科人]|(?:还得|得|要|需)(?:留|分|拿|挪|腾|抽|扣).{0,5}(?:部分|1些|1点|1段|时间)",q):
            return ask("扣除其他安排后，今天所有课程合计能学多久？")
    # Do not discard today's request just because past events surround it.
    if _OTHER_DAY.search(q):
        clauses=re.split(r"(?<=[,。;!?])",q)
        current_day=[p for p in clauses if re.search(r"今天|今日|今晚|今夜|今儿",p)]
        if current_day and any(_DURATION.search(p) or _RANGE.search(p) for p in current_day):
            q="".join(p for p in clauses if not _OTHER_DAY.search(p) or p in current_day)
    q = _scope(q)
    if not q or re.search(r"[-−]\d+(?:分钟|小时)", q):
        return result()

    prev = prior_today
    if prev.get("day") != day or prev.get("kind") not in ("plan", "clarify"):
        prev = {}
    invited = prev.get("kind") == "clarify"
    correction = bool(prev and any(p.search(q) for p in
                       (_CORRECTION, _SHIFT, _LENGTHEN, _SHORTEN, _PART)))
    if correction:
        q=re.sub(r"刚才(?:的)?(?=课表|安排|计划|提案|草案)","",q)
    if correction and re.fullmatch(r"(?:改成|改为|换成|改到|更正为|调成|不对,?)\d{1,4}", q):
        q += "分钟"
    elif invited and re.fullmatch(r"\d{1,4}", q):
        q += "分钟"

    explicit = bool(_PLAN.search(q))
    today = bool(_TODAY.search(q))
    wanted = explicit or bool(_AVAILABLE.search(q))
    if today and re.search("没空|没时间|不能学|学不了|无法学习|不学了|休息1天|没有时间", q) and not re.search(r"\d|半", q):
        return result("plan", 0)
    if not planning and not correction and not invited and re.search(
            r"做完了|翻完了|学完了|听完了|结束了|过去了",q) and not re.search(
            r"还剩|只剩|剩下|还有|能学|能复习|可用|再学",q):
        return result()
    if _AMBIGUOUS.search(q):
        return ask(_HOWLONG) if wanted or today else result()
    try:
        times = _times(q, current)
    except (ValueError, ZeroDivisionError):
        return ask() if wanted or today or correction else result()
    if not times:
        if planning and today and re.search("时间|计划|时长|空档|自习|学习|复习|课表", q):
            return ask(_HOWLONG)
        if correction and (_POINT.search(q) or _PART.search(q)):
            try:
                return checked(*_edit(q, prev, current, None, []))
            except _NeedDetails as e:
                return ask(str(e))
        if invited and "pending_minutes" in prev and re.search(r"剩[下来余]|[可总]用|学习[的时]|可以学|学的时间|排吧|要排", q):
            return checked(prev["pending_minutes"], [])
        if planning and not _PAST.search(q) and not _NOT_BUDGET.search(q):
            return ask(_HOWLONG)
        return result()
    keep = _budgets(q, times)
    if not planning and not keep and not correction:
        return result()
    if not keep:
        if planning and today and not _PAST.search(q) and not _OTHER.search(q):
            return ask(_HOWLONG)
        return result()

    if not (explicit or correction or invited):
        if re.search(r"够[吗不么]|来得及|能否|[能可]不[能可]|可以吗|能吗|行吗|[用花]多久|怎么[算换]|换算|为什么|等于|要多久|要不要|是不是", q):
            return result()
        # Time in a conversation is not evidence of availability. Require a
        # study purpose or an explicit free-time predicate. A time range
        # alone is never a reason to consume or replace a draft.
        if re.search(r"没学成|本来[打想准]|原计划|没能|结果.{0,8}(?:取消|没|被)|被叫去|临时有变", q) and not re.search(
                r"现在还|实际能|只剩|还有.{0,5}能学|实际可以", q):
            return result()
        study=bool(re.search(r"学习|自习|备考|复习|刷题|温书|读书|看书|背(?:背)?(?:书|单词|词汇|课文)|做题|练习|功课|写作业|学(?:到|完|这|个|[0-9]|半|\b)|"
                             r"(?:能|可|来|再|想|以|用来|去|专心|自己|留给|专门)学",q))
        free=bool(re.search(r"有空|空闲|空档|闲下|腾出|挤出|抽出|能用来|空出来|剩下的时间|只剩|还剩|可用|拿出|"
                            r"(?:今天|今晚|今儿|现在)(?:我)?(?:就|还|也|大概|一共|总共)?(?:只有|有|空出|仅有|只能|能用)",q))
        if not study and not free:
            if re.fullmatch(r"(?:今天|今晚|我|还|就|大约|现在)*"+_DURATION.pattern+r"[。!]?",q):
                return ask(_HELP,keep[0][2])
            return result()
        if not study and free and re.search(r"有.{0,7}(?:的|是|要|去)(?:班|课|值班|约|考试|会议|社团|球|路程|直播)|"
                r"考试|时限|开门|营业|上课|下课|面试|火车|停电|家务|比赛|聚餐|开会|答疑|活动|播放|课程长度",q):
            return result()
        if not today and not re.search(r"只剩|还剩|剩余|有空|还能|我[能可想]|挤出|空闲|刚好有|学习总时间|总学习时间|可用于学习|可用时间|今天的总时间", q):
            return result()

    if len(keep) > 1:
        # Explicit summations may restate all or part of an earlier expression.
        mid = q[keep[-2][1]:keep[-1][0]]
        if (len(keep)==2 and re.search(r"(?:就按|就用|照着|按这|按这个|按照|请按|也就|就是说|算作)$",mid)
                and keep[-1][3] is None):
            if keep[0][2]!=keep[-1][2]:return ask()
            keep=keep[:1]
        elif (keep[-1][3] is None and all(t[3] is not None for t in keep[:-1])
                and re.search(r"(?:这|那|以上|总计|共计|合计|总共|1共|也就是|时长|共|加起来|相当于|即|\()$",mid)):
            if sum(t[2] for t in keep[:-1])!=keep[-1][2]:
                return ask("时段与你给的总时长不一致，按哪个安排？")
            keep=keep[:-1]
        elif re.search(r"共计|总共|1共|合计|加起来|总计|也就是|也即|相当于|\(", mid):
            if sum(t[2] for t in keep[:-1]) != keep[-1][2]:
                return ask()
            keep = keep[:-1]
        elif re.search(r"共计|总共|1共|合计|加起来|总计", q[:keep[0][0]]) and keep[0][2] == sum(t[2] for t in keep[1:]):
            keep = keep[1:]
        elif re.search(r"还剩|只剩|其实|实际是|也许|可能", mid):
            return ask()
    total = sum(t[2] for t in keep)
    windows = [(t[3], t[2]) for t in keep if t[3] is not None]
    if windows and len(windows) != len(keep):
        return ask()
    if correction:
        try:
            total, windows = _edit(q, prev, current, total, windows)
        except _NeedDetails as e:
            return ask(str(e))
    return checked(total, windows)

