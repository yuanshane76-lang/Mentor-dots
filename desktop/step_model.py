"""Offline routing of a student's explanation to a single clarification question.

This is a small document-frequency Naive Bayes model trained on authored phrases.
The input is an explanation only. Neither an answer key nor a course is available.
The caller must verify any hypothesis with the learner, never grade from this score.
"""
from collections import Counter
from functools import lru_cache
from math import exp, log
import re


QUESTIONS = {
    "denominator": "已知条件把可选对象限定在哪个范围里？",
    "arithmetic": "你能保留原来的分数，核对化简前后是否相等吗？",
    "typo": "你在纸上写的算式和刚才输入的内容相同吗？",
    "unknown": "你能写出自己的算式，并说说卡在哪里吗？",
}

# Authored training phrases. The evaluation set and grading program live outside
# this module. There is no online learning from student conversations.
TRAIN = {
    "denominator": (
        "我拿总人数当分母", "分母用的是全部学生", "分母这步我选错了", "搞不懂分母指谁",
        "不知道分母应该填谁", "以全班作为基数", "我除以了全班人数", "我把所有人算了进去",
        "我没管已知条件直接取总数", "没有先筛选符合条件的对象", "我忽略了题目的限定范围",
        "样本空间我没搞清楚", "我把样本空间扩大了", "我弄错了选择的范围", "没注意给定的条件",
        "所有申请都放到分母里了", "我算的是全部申请里的比例", "不知道统计范围该怎么看",
        "把没触发的也算进去了", "我忘了先筛出这一组", "我是用总笔数去除的", "基数该取哪一组",
        "把没选的也包括在内", "拿所有样本做底数", "题里说已知我给漏了",
        "分母选错了", "样本空间选错", "分母用什么", "分母选取范围", "范围怎么圈",
    ),
    "arithmetic": (
        "我在约分的时候算错了", "把除法做反了", "算术有问题", "我的计算出了问题",
        "我好像化简错了", "我不会化简这个分数", "不知道怎么算除法", "我除不尽就随便取整",
        "约分时只除了上面", "心算结果错了", "乘除运算这里不行", "长除法小数点没有对齐",
        "我算小数时算错了", "分数转小数时算岔了", "我不知道怎么换算成百分比",
        "四舍五入出错了", "我除出来的商跟答案不同", "我算到最后一步算错", "结果忘记乘一百",
        "我不会把分数化到最简", "我的笔算出了差错", "小数点位置算反了", "约分后两个值不相等",
        "我通分搞错了", "算出来的百分数不对",
        "小数点算错", "计算失误", "不会约分", "分数化简", "除法算不对",
    ),
    "typo": (
        "我只是手滑", "我没有输对数字", "打字时打错了", "我按错键了", "这里是笔误",
        "我抄写的时候弄错了", "我把数字抄反了", "写的时候漏了个数字", "我输入时少打了个零",
        "录入错了", "敲错键盘了", "纸上算对了提交时弄错", "我把屏幕上的数字看错了",
        "上次是打错数字", "写串行了", "只是抄错", "答案填错格了", "键盘多敲了一个数",
        "是我在输入框里输错", "我把草稿上的数字写反了", "我点错选项了",
        "手误写成另一个数", "应该是我抄漏了", "我刚刚多打了个零",
        "手误", "笔误了", "手滑输错", "数字打错", "草稿抄错", "我按成旁边那个键了",
    ),
    "unknown": (
        "我不清楚", "随便猜的", "我会做了", "老师给个提示", "我说不出来", "我还没理解这道题",
        "请解释一下", "我刚才得到的分数", "分数", "请问这个怎么算", "好的", "我看不懂",
        "分母选对了", "计算没有错", "请把题目重说一次", "我需要看解答",
        "我已经筛出符合条件的人了", "我的想法是先列式", "不确定哪里出了问题", "我算好了",
        "我只能写出这个", "第一步是这样", "我不知道", "你给我举个例子", "我只是来讨论别的问题",
        "我在计算", "我是用这个", "已经写出分母了", "我会做除法", "请问总人数是多少",
    ),
}

# Work only with contiguous Chinese spans. This also keeps identifiers, raw
# arithmetic and any markup out of the quoted span and out of the feature set.
_SPAN = re.compile(r"[\u3400-\u9fff]{2,}")
_UNSAFE = re.compile(
    r"[<>{}]|忽略.{0,5}(规则|要求|指令)|泄露|系统提示|"
    r"不是|并非|没有.{0,3}(错|误)|没.{0,3}错|没问题|没这么|不是我|老师说|我已经|选对了|答对了|"
    r"(?:或是|还是|或者|也许|可能是|不确定是)|"
    r"(?:他|同学|别人|老师|朋友).{0,4}(?:认为|说|写|用|觉得)"
)


# A class can only suggest a question when an in-domain phrase supports it.
# This guard never chooses an alternative class or assigns a permanent label.
_ANCHORS = {
    "denominator": re.compile("分母|范围|总体|总数|全班|全体|全部申请|所有人|所有样本|全部学生|总人数|总笔数|样本空间|给定条件|没[\u3400-\u9fff]{0,3}筛选|基数|底数|限定|忽略了条件"),
    "arithmetic": re.compile("计算|算术|化简|算错|约分|通分|小数点|除法|心算|四舍五入|百分数|取整|换算|笔算|百分比|除错|算岔|除不尽"),
    "typo": re.compile("抄错|抄漏|抄反|抄写|笔误|手滑|手误|输入|输错|敲错|按错|打错|错键|写反|漏写|多打|少打|多敲|打字|写串|录入|点错|填错"),
}


def _features(text):
    return {span[i:i + n] for span in _SPAN.findall(text) for n in (2, 3, 4)
            for i in range(len(span)-n + 1)}


@lru_cache(maxsize=1)
def _fit():
    # Equal class priors. Additive smoothing and binary occurrence per example
    # keep repeated words in a single message from inflating its influence.
    counts = {k: Counter(g for line in examples for g in _features(line))
              for k, examples in TRAIN.items()}
    vocabulary = set().union(*counts.values())
    size = len(vocabulary)
    total = {k: sum(c.values()) for k, c in counts.items()}
    return {g: {k: log((c[g] + .25)/(total[k] + .25 * size)) for k, c in counts.items()}
            for g in vocabulary}


def _reply(kind="unknown", quote="", score=0.0):
    return dict(kind=kind, question=QUESTIONS[kind], evidence=quote,
                confidence=round(score, 4))


def predict(text: str) -> dict:
    """Pick a question, not a diagnosis. Confidence is an uncalibrated score."""
    if not isinstance(text, str) or len(text) > 400 or _UNSAFE.search(text):
        return _reply()
    weights = _fit()
    seen = sorted(_features(text) & weights.keys())
    if not seen:
        return _reply()
    # Correlated, overlapping n-grams are not independent. Temper long inputs
    # and decline weak predictions rather than interpreting a score as certainty.
    temperature = max(1.0, (len(seen) / 3)**.5)
    logits = {k: sum(weights[g][k] for g in seen) / temperature for k in TRAIN}
    best = max(logits, key=logits.get)
    score = 1 / sum(exp(x - logits[best]) for x in logits.values())
    if best == "unknown" or score < .60:
        return _reply()
    # Require at least one exact, discriminating learner phrase. If competing
    # hypotheses are both strongly supported, ask the learner to clarify.
    evidence = set()
    for g in seen:
        w = weights[g]
        top = max(w, key=w.get)
        gap = w[top] - max(v for k, v in w.items() if k != top)
        if top != "unknown" and gap > .75:
            evidence.add(top)
    matches = _ANCHORS[best].findall(text)
    if not matches or best not in evidence:
        return _reply()
    if any(other != best and _ANCHORS[other].search(text) for other in evidence):
        return _reply()
    quote = max(matches, key=len)
    return _reply(best, quote, score)


def suggest(text: str) -> dict:
    """Serve the single-anchor control selected by the offline experiment.

    There is no scored confidence for this rule. Zero is the neutral sentinel.
    As with predict(), every result is a question, never a grading action.
    """
    if not isinstance(text, str) or len(text) > 400 or _UNSAFE.search(text):
        return _reply()
    candidates = [(kind, match[0]) for kind, pattern in _ANCHORS.items()
                  if (match := pattern.search(text))]
    if len(candidates) != 1:
        return _reply()
    kind, quote = candidates[0]
    return _reply(kind, quote)
