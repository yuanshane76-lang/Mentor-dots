"""Short, inspectable local interventions. No model has access to the answer key."""
import re
from fractions import Fraction
from random import Random
from unicodedata import normalize

from drills import parse
from quizbank import REQUIRED

SPECIAL = "专项 · "
RECALL = "原文回忆 · "
FOCUS = {
    "comparison": "先练负数比较",
    "rule": "核对区间排除规则",
    "base": "分清条件给定的范围",
    "calculation": "核对除法和约分",
}
# Only explicit learner confirmation can create a course-level diagnosis.
CORRECTIONS = {"base", "calculation", "typo", "unknown"}


def condition_data(index):
    return {"all": 32 + 3 * index, "base": 17 + 2 * index, "both": 3 + index % 7,
            "context": "选 B", "target": "同时选 A", "unit": "人"}


def finance(index, focus=None):
    total, base, both = 100 + 10 * index, 20 + 3 * index, 4 + (index % 7)
    if focus == "calculation":
        # Require the learner to simplify a different ratio on the second path.
        base, both = 24 + 2 * index, 6 + 2 * (index % 3)
    text = (f"模拟复核记录。{total} 笔申请中有 {base} 笔触发提示，"
            f"其中 {both} 笔经复核确为异常。已知一笔申请触发了提示，它属于异常的概率是多少？")
    if focus == "calculation":
        text += " 可以写成约分后的分数。"
    why = f"只看触发提示的 {base} 笔，其中 {both} 笔异常。用 {both} 除以 {base}，得 {Fraction(both, base)}。"
    data = dict(base=base, both=both, context="触发提示", target="异常", unit="笔",
                finance=True, **{"all": total})
    return text, data, str(Fraction(both, base)), why


def justification(key, topic, kind, data=None):
    """Shuffle independently of answer position. Do not project key or index."""
    if topic == "conditional":
        base, total, both = data["base"], data["all"], data["both"]
        choices = [f"已知触发提示，只对这 {base} 笔计算比例。",
                   f"最初有 {total} 笔，始终把全部申请当分母。",
                   f"已知 {both} 笔异常，用异常笔数作分母。", "还不确定，刚才是猜的"]
    else:
        choices = ["这组点接近一条斜直线，适合用直线拟合。",
                   "这组点左右对称，相反的线性趋势互相抵消。",
                   "比较样本数量，点越多相关就越强。", "还不确定，刚才是猜的"]
        if kind != "transfer":
            choices[0], choices[1] = choices[1], choices[0]
    correct = choices[0]
    Random(key).shuffle(choices)
    return {"choices": choices, "key": correct}


def _conditional_reason(data, text):
    """Separate numerator, selected population and result from background counts."""
    base, both = data["base"], data["both"]
    # A question, an alternative or an explicit uncertainty is not a claim.
    if re.search(r"[?？]|还是|或者|或是|可能|大概|不确定|不知道|不清楚|对吗|是不是|好像|没把握|(?:吗|呢|吧)[。!！]?$", text):
        return None

    # Parse assigned roles in either direction. Background facts like
    # “全部 100 笔中有 20 笔触发提示” do not imply a denominator of 100.
    assigned = {"分子": set(), "分母": set()}
    link = r"(?:应该|应当|只能|可以|要|就|才)?(?:是|为|=|等于|取|选|用|作为|当作|当成|做|作|当|用作|算作)"
    condition = r"(?:触发(?:了)?(?:提示|预警|告警|警报)?|被提示|收到提示)"
    attr = rf"(?:这|其中|全部|所有|总体|已知|已|经|复核|异常|的|{condition})"
    for role in assigned:
        before = rf"{role}(?:{link})?{attr}{{0,6}}(\d+)(?![\d/％%])"
        after = rf"(?<![\d/.])(\d+)(?:笔)?{attr}{{0,5}}{link}{role}"
        for pattern in (before, after):
            assigned[role].update(int(m[1]) for m in re.finditer(pattern, text))
    if any(len(values)>1 for values in assigned.values()):
        return None
    if assigned["分母"] and base not in assigned["分母"]:
        return False
    if assigned["分子"] and both not in assigned["分子"]:
        return False
    if re.search(rf"{condition}(?:的)?(?:申请|笔数|数量|样本)?{link}分子|异常(?:的)?(?:申请|笔数|数量|样本)?{link}分母", text):
        return False
    if re.search(rf"(?<!\d){base}笔(?:复核|确认为|是)?异常(?!中|里)",text):
        return False

    # Check any numerical computations before considering the verbal rationale.
    # Avoid treating a part of a nested expression as its final result.
    formula = re.sub(r"除以|÷|／", "/", text)
    if re.search(r"\d+/\d+/\d+|\d+[+\-*×]\d+|[()（）]/|/[()（）]",formula):
        return None
    fractions = re.findall(r"(?<![\d.])(\d+)/(\d+)(?!\d|\.\d)", formula)
    if formula.count("/") != len(fractions) or any(int(d)==0 for _,d in fractions):
        return None
    expected = Fraction(both, base)
    ok = {Fraction(int(n),int(d)) == expected for n,d in fractions}
    if len(ok)>1:
        return None
    if False in ok:
        return False
    for value in re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)[%％]", formula):
        if abs(Fraction(value)/100-expected)>Fraction(1,20000):
            return False
    for value in re.findall(r"(?:\d+/\d+(?:=|等于|得到)|结果是|比例为|概率是)(\d+(?:\.\d+)?)(?![\d./％%笔])",formula):
        if abs(Fraction(value)-expected)>Fraction(1,20000):
            return False

    # Require a selection argument, rather than a restatement of counts.
    # The denominator might appear along with both the total and numerator.
    chosen = rf"(?<!\d){base}(?!\d)(?:笔)?"
    if re.search("未触发|没触发|未提示|不触发|没被提示|未被提示",text):
        return None
    if re.search(rf"(?:只看|只在|只考虑|仅看|限定在|在这|只统计|仅限于|只对)(?:了)?{attr}{{0,5}}{chosen}", text):
        return True
    if re.search(rf"(?:在|从|以){attr}{{0,6}}{chosen}(?:里|中|内|当中|里面)", text):
        return True
    if re.search(condition, text) and (
        base in assigned["分母"] or
        re.search(rf"{condition}(?:的)?(?:申请|笔数|数量|样本)?{link}分母", text) or
        re.search(rf"分母{link}{attr}{{0,3}}{condition}", text) or
        (ok and re.search(rf"{chosen}(?:已)?{condition}|{condition}{attr}{{0,3}}{chosen}",text))
    ):
        return True
    return None


def reasoning(item, q, raw):
    """True or False only for recognizable reasons. Ask on unknown wording."""
    rubric = item["justification"]
    if raw in rubric["choices"]:
        return raw == rubric["key"]
    text = re.sub(r"\s", "", normalize("NFKC", raw))
    if re.search("猜的|瞎选|记得答案", text):
        return False
    if re.search("不对|错了|不是|不该|不能|不要|不只|不应|没有|不看|没选|不可能|不算|不合理|不合适|错误|不成立|不满足|不包含|无关|不确定|不知道", text):
        return None
    if item["topic"] == "correlation":
        line = re.search("直线拟合好|线性关系强|线性相关(性)?(更|很)?强|贴近直线|接近.*直线|沿.*直线|更直|更线性|线性趋势明显", text)
        curve = re.search("抵消|对称.*(弱|接近零|接近0)|曲线.*(弱|接近零|接近0)|非线性.*(弱|接近零|接近0)", text)
        if bool(line) == bool(curve):
            return None
        return bool(line) == (q["kind"] == "transfer")
    return _conditional_reason(item["condition"],text)


def explain_state(m, item):
    if item.get("challenge"):
        return "算式待核对"
    cause = m.get("focus")
    return FOCUS.get(cause, "")


def set_focus(m, item, qid, answer, quote, now):
    """A correction supersedes the learner's previous claim, not attempt records."""
    if answer not in CORRECTIONS:
        raise ValueError("请核对要更正的内容。")
    m.pop("focus", None)
    m.pop("confirmed", None)
    item.pop("challenge", None)
    item.pop("phase", None)
    if answer in ("base", "calculation"):
        m["focus"] = answer
        m["confirmed"] = {"question": qid, "quote": quote[:180],
                          "at": now.isoformat(timespec="minutes")}
    data = item.get("condition")
    if answer == "base" and data:
        item["phase"] = "base"
        return f"只找分母。已知「{data['context']}」，现在还剩多少{data['unit']}？写一个数量就好。"
    if answer == "calculation":
        return "先保留原分数，不用四舍五入。约分时检查分子和分母是否同时除以同一个数，再提交结果。"
    if answer == "typo":
        return "已撤销这次错因推断，保留真实作答和提示记录。请重新提交你想写的分数。"
    return "已撤销错因判断。可以用自己的话说哪里卡住，或重新作答。"


def fraction_in(text):
    match = re.search(r"(?<![\d/])([0-9]{1,12})\s*[/／÷]\s*([0-9]{1,12})(?![\d/])", text)
    if match and int(match[2]):
        return f"{match[1]}/{match[2]}"
    return None


def step_dialog(item, q, m, text, qid, now):
    """A step never counts as submitting a final answer."""
    data = item.get("condition")
    if not data:
        return None
    short = re.sub(r"\s+", "", text)
    phase = item.get("phase")
    prior = q.get("last_answer")
    if re.search("抄错|笔误|打错|输错|写错了数字|看错数字|撤销错因", short):
        return set_focus(m, item, qid, "typo", text, now)
    if re.search("分母(没|无)错|计算(失误|错|问题)|算错|算术|约分错|除法错|分母.*对的|计算有误|除错", short):
        return set_focus(m, item, qid, "calculation", text, now)
    if re.search("分母(选错|错|有问题|搞错)|范围(选错|错|没弄懂)|样本空间.*(不懂|没懂|错)|没看条件|我用了全部|用(的)?是全班|选错分母|没选对分母", short):
        return set_focus(m, item, qid, "base", text, now)
    if phase in ("base","both") and re.fullmatch(r"(?:是|有|还剩|应该是|分母是|分子是)?\d{1,6}[人笔个]?[。！]?", short):
        number = int(re.search(r"\d+", short)[0])
        if number != data[phase]:
            if phase == "base":
                return f"再看已知条件。只数「{data['context']}」这一组有多少{data['unit']}。"
            return f"分母已确定，只数这一组里「{data['target']}」的数量。"
        if phase == "base":
            item["phase"] = "both"
            return f"范围对了。在这 {number} {data['unit']}里，「{data['target']}」的有多少？"
        item.pop("phase",None)
        return "分子也找到了。请自己合成分数，提交原题答案。"
    formula = fraction_in(text)
    if prior and formula and short != formula:
        if parse(prior) != parse(formula):
            item["challenge"] = {"before": prior, "after": formula}
            return f"你上次提交 {prior}，刚才写的是 {formula}，两个值不同。是抄错了，还是计算时选的范围不同？"
        return f"这和上次的 {prior} 数值相同。请确认一下，是分母不确定，还是除法算错了？"
    if item.get("challenge") and (re.search("对|确认|就是|^是$", short) or formula):
        return "我还不能确定你的错因。你想先核对分母，还是先核对计算？"
    if re.search("怎么|不会|看不懂|不理解|不明白|没懂|不懂|为什么|分母|分子|思路|我用|算式|先算|范围|理解",short):
        if m.get('focus') == 'calculation':
            return "先不要化小数。检查分数约分前后，交叉相乘得到的两个数是否相等。"
        return f"只做一步。已知「{data['context']}」后，分母还应该是所有 {data['all']} {data['unit']}吗？"
    return None


def transition_note(m):
    if m.get("focus") == "calculation":
        return "上次要检查计算。这次先写分数，再复核化简结果。"
    if m.get("focus") == "base":
        return "上次你想核对取值范围。用新情境独立说明这次的判断。"
    return "这次换一种情境。请独立给出答案和理由。"

# Constructed examples, never attributed to the imported deck.
EXAMPLES = {
    "conditional": ("8 人上了游泳课，2 人还上了跑步课。已知抽到游泳课学员，分母该用哪个数？",
                    "只从 8 名游泳课学员中抽，其中 2 名也学跑步，所以概率是 2/8，即 1/4。"),
    "branch": ("单峰函数求最小值，左点为 −7，右点为 −3。在数轴上哪一个更靠左？",
               "−7 小于 −3，所以左点更低，舍去右试探点外侧，保留两个试探点之间以及左边的区间。"),
    "negative": ("−3 和 −5 都在零左边。哪一个离零更近？", "−3 离零 3 个单位，−5 离零 5 个单位，所以 −3 更大。"),
    "variance": ("样本为 1、2、3，均值是 2。三个离均差是多少？", "离均差为 −1、0、1，平方和为 2。除以 3−1，得到无偏样本方差 1。"),
    "correlation": ("横坐标为 −1、0、1，纵坐标分别为 1、0、1。两边的变化方向一致吗？", "纵坐标先降后升。横坐标均值为零，乘积和为 −1+0+1=0，线性相关系数是零，但仍有平方关系。"),
    "chain": ("设 y=(2x+1)²。先取内层 u=2x+1，它对 x 的导数是多少？", "内层变化率为 2，外层为 2u，相乘得到 4(2x+1)。")
}


def tutor_note(profile, doc, topic, intent, tip):
    lesson = doc.get("goal")
    depth = profile["depth"]
    overview = depth=="速览" or (depth=="随材料" and lesson=="overview")
    example = EXAMPLES.get(topic)
    if intent in ("stuck","detail"):
        if example:
            tip = "自编例子　" + example[0]
            if intent=="detail":
                tip += "\n" + example[1]
        elif intent=="detail":
            tip = "这句话没有足够的已知条件来推算结果。可在核对原页后，选择是否授权 Dot 参考本页解答。"
        else:
            tip = "把这句话拆成两部分。先告诉我，句中哪个词或符号让你停住了？"
        if intent=="stuck":
            tip = "先核对前置知识「"+REQUIRED.get(topic,"句中术语和条件")+"」。"+tip
    elif overview:
        purpose = {
            "conditional":"看筛选条件如何改变概率的分母。",
            "variance":"了解怎样用样本估计总体的离散程度。",
            "branch":"看怎样少做一次函数求值来缩短搜索区间。",
            "negative":"检查比较方向，避免把负数大小看反。",
            "chain":"判断每一层的变化如何影响最终结果。",
            "correlation":"判断直线能否概括两组变量的共同变化。"
        }.get(topic,"找出这一句支持了什么结论。")
        tip = f"速览　{purpose} 先说用途，跳过推导。"
    elif depth=="备考训练" or (depth=="随材料" and lesson=="exam"):
        tip = "先遮住结论，试着独立回答。"+tip
    elif depth=="逐步推导":
        tip = "列出已知条件，这次只推一步。"+tip
    if intent not in ("stuck","detail") and any(w in profile["background"] for w in ("薄弱","零基础","没学过","入门")):
        tip = "先认出「"+REQUIRED.get(topic,"句中术语和条件")+"」，遇到符号可以直接指出来。"+tip
    if "图" in profile["style"] and topic in ("branch","negative"):
        tip+="\n自编数轴示意　−7 ─── −3 ─── 0 →"
    custom = doc.get("custom") or profile.get("goal")
    if custom:
        tip="围绕「"+custom[:90]+"」\n"+tip
    return tip
