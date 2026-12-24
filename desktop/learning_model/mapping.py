"""Known capability rubrics and conservative terminology matching."""
import re
import unicodedata

from .contracts import Capability, Concept


def _cap(key, label, domain, aliases, definition, checks, rubric="", uses=(), requires=()):
    return Capability(key, Concept("concept:" + key, label, domain, aliases, definition),
                      checks[0], tuple(checks[1:]), rubric, uses, requires)


CAPABILITIES = {item.id: item for item in (
    _cap("conditional", "条件概率", "概率论", ("conditional probability", "条件概率计算"),
         "给定事件发生后的概率，以满足已知条件的对象作为分母。",
         ("独立计算条件概率", "找出给定条件对应的样本范围", "在这个范围内计算同时满足目标的比例"),
         "conditional:v1"),
    _cap("precision", "查准率", "分类器评测", ("分类精确率", "查准率", "精确率", "precision"),
         "分类中，预测为正的样本中实际为正的比例。",
         ("用混淆矩阵计算并解释查准率", "分清预测为正和实际为正", "解释查准率和召回率各自回答什么问题"),
         uses=("conditional",)),
    _cap("negative", "负数比较", "数学", ("负数大小", "compare negative numbers"),
         "根据负数在数轴上的位置比较数值大小。",
         ("独立比较负数大小", "用数轴顺序解释负值的大小关系"), "negative:v1"),
    _cap("branch", "区间取舍", "一维优化", ("单峰函数", "黄金分割法", "单峰函数 · 区间取舍", "golden-section search"),
         "在单峰优化中，用两个试探点的函数值判断保留哪个区间。",
         ("根据试探点的函数值判断保留区间", "比较两个函数值并说明为什么排除一侧"),
         "branch:v1", uses=("negative",)),
    _cap("variance", "无偏样本方差", "统计学", ("样本方差", "sample variance", "unbiased sample variance"),
         "对总体方差的无偏样本估计量。",
         ("计算无偏样本方差", "解释分母为什么使用样本数减一"), "variance:v1"),
    _cap("correlation", "皮尔逊相关系数", "统计学", ("pearson correlation", "pearson's r"),
         "衡量两个变量之间线性相关程度的统计量。",
         ("根据散点图判断皮尔逊相关", "区分线性相关和其他关系"), "correlation:v1"),
    _cap("chain", "链式法则", "微积分", ("复合函数求导", "chain rule"),
         "复合函数的导数等于各层导数按链相乘。",
         ("用链式法则求导", "写出各层变化率并相乘"), "chain:v1"),
)}


def normalized(value):
    return unicodedata.normalize("NFKC", str(value)).casefold().strip()


def contains(text, term):
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text)) if term.isascii() else term in text


def candidates(value, supporting=""):
    """Capabilities for an explicit term. An ambiguous alias needs domain context."""
    text, support = normalized(value), normalized(supporting)
    if not text:
        return ()
    found = []
    for cap in CAPABILITIES.values():
        for term in map(normalized, (cap.concept.label, *cap.concept.aliases)):
            if not contains(text, term):
                continue
            if cap.id == "precision" and term in {"precision", "精确率"}:
                if not re.search(r"分类|混淆矩阵|预测为正|真正例|召回率|阳性预测|classification|confusion matrix|\brecall\b|true positive", text + " " + support):
                    continue
            if cap.id == "variance" and term in {"样本方差", "sample variance"}:
                if not re.search(r"无偏|自由度|unbiased|n\s*[-−]\s*1", text + " " + support):
                    continue
            found.append(cap.id)
            break
    return tuple(found)


def node_candidates(node):
    # Titles and explicit aliases select the concept. Supporting excerpts disambiguate.
    text = " ".join([node.get("label") or "", *node.get("aliases", [])])
    supporting = " ".join([node.get("goal") or "", node.get("summary") or "",
                           *(r.get("quote", "") for r in node.get("refs", [])[:4])])
    return candidates(text, supporting)


def node_sources(node, ids):
    return tuple(dict(doc=r["doc"], page=r["page"], line=r.get("line"))
                 for r in node.get("refs", ()) if r.get("doc") in ids
                 and type(r.get("page")) is int and r["page"] > 0)
