"""Versioned numeric drills. Keys and distractors never appear in learner state."""
import re
from fractions import Fraction as F
from itertools import combinations
from math import comb

TOPICS = {
    "variance": ("无偏样本方差", "variance_denominator", "检查你选的分母对应哪种方差。"),
    "conditional": ("条件概率", "conditional_base", "条件成立以后，哪些人还在样本空间里？"),
    "chain": ("复合函数求导", "chain_factor", "从内到外，哪些量会随 x 改变？"),
    "negative": ("负数比较", "sign_comparison", "把两个数放到数轴上，哪个离零更近？"),
}
BY_ERROR = {entry[1]: name for name, entry in TOPICS.items()}


def build_v1(topic, i):
    """Return prompt, key, characteristic wrong answer. Freeze v1 for ledger replay."""
    if topic not in TOPICS or not isinstance(i, int) or not 0 <= i < 10000:
        raise ValueError("invalid topic or variant index")
    if topic == "variance":
        xs = [2+i, 4+i, 5+i, 9+i+i%5]
        if i % 2:
            xs.append(7+i)
        n = len(xs)
        mean = F(sum(xs), n)
        ss = sum((x-mean)**2 for x in xs)
        key, wrong = ss/(n-1), ss/n
        check = F(sum((x-y)**2 for x, y in combinations(xs, 2)), n*(n-1))
        prompt = f"样本观测值为 {', '.join(map(str, xs))}。求总体方差的无偏样本估计。"
    elif topic == "conditional":
        both, a, b = 3+i%7, 11+i, 17+i*2
        n = a+b+4
        key, wrong = F(both, b), F(both, n)
        check = F(both, n)/F(b, n)
        prompt = (f"{n} 人中 {a} 人选了 A，{b} 人选了 B，{both} 人两门都选。"
                  "随机抽一人，已知选了 B，求也选了 A 的概率。")
    elif topic == "chain":
        a, b, k, x = 2+i%5, 1+i, 2+i%3, 1+i%4
        wrong = k*(a*x+b)**(k-1)
        key = a*wrong
        check = sum(comb(k,j)*a**j*b**(k-j)*j*x**(j-1) for j in range(1,k+1))
        prompt = f"设 f(x)=({a}x+{b})^{k}，求 f'({x})。"
    else:
        left, right = -201-i*3, -208-i*3
        if i % 2:
            left, right = right, left
        key, wrong = F(max(left, right), 100), F(min(left, right), 100)
        check = -F(min(abs(left), abs(right)), 100)
        prompt = f"两次试探得到 {left/100:.2f} 与 {right/100:.2f}。写出其中较大的函数值。"
    if key != check or abs(key-wrong) <= F(1, 10000):
        raise ValueError("ambiguous or inconsistent drill")
    return "自编练习："+prompt+"请只填数值，可写分数或至少保留四位小数。", F(key), F(wrong)


def parse(raw):
    text = raw.replace("−", "-").replace("％", "%").strip()
    if len(text) > 64 or not re.fullmatch(r"[+-]?(?:[0-9]+/[0-9]+|[0-9]*\.[0-9]+|[0-9]+)%?", text):
        raise ValueError("只接受一个数、分数或百分数。请先澄清输入，不记错。")
    try:
        return F(text.rstrip("%")) / (100 if text.endswith("%") else 1)
    except ZeroDivisionError as exc:
        raise ValueError("分母不能为零，请确认原答案。") from exc


def diagnose(spec, raw):
    topic, i = spec["topic"], spec["index"]
    if spec["version"] != 1:
        raise ValueError("unknown drill version")
    _, key, distractor = build_v1(topic, i)
    answer = parse(raw)
    # Fractions and integers are exact. Decimal answers allow half a last place.
    tol = F(1, 20000) if "." in raw or raw.endswith(("%", "％")) else F(0)
    if abs(answer-key) <= tol:
        return {"correct": True}
    matched = abs(answer-distractor) <= tol
    return {"correct": False, "candidate": TOPICS[topic][1] if matched else None,
            "prompt": TOPICS[topic][2] if matched else "请写出你用的第一步算式，先核对思路。"}
