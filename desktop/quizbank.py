"""Local item bank. Only the prompt and current scaffold leave the backend."""
import re
from fractions import Fraction
from drills import TOPICS, build_v1,parse

BRANCH="单峰函数 · 区间取舍"
RULES=[
    ("correlation",r"皮尔[逊孙]|Pearson|相关系数|线性相关|scatter ?plot|散点图"),
    ("variance",r"无偏.*方差|样本方差|sample variance"),
    ("conditional",r"条件概率|P\(.+?[|｜].+?\)|conditional probability"),
    ("chain",r"链式法则|复合函数求导|chain rule"),
    ("negative",r"负数比较|负数大小"),
    ("branch",r"黄金分割|区间取舍|单峰|试探点|golden.section")
]
NAMES={t:v[0] for t,v in TOPICS.items()}
NAMES["branch"]=BRANCH
NAMES["correlation"]="皮尔逊相关系数"
REQUIRED={"correlation":"线性趋势与曲线关系","branch":"负数比较","variance":"离均差平方和","conditional":"条件下的样本空间","chain":"内外层函数"}
HINTS={
"correlation":["先从左往右看，哪组点大致保持同一个变化方向？","皮尔逊相关系数衡量的是线性关系。试着给每组点画一条直线。","例如 x 等概率取 −1、0、1，y=x²。左右趋势会相互抵消。"],
"branch":["先分别写下两个函数值。数轴上哪个更靠左？","单峰极小化时，用函数值更低的点判断要保留的一侧。","另举一例，−7 在 −3 的左边，所以 −7 更小。现在只比较题里的数。"],
"negative":["在数轴上标出这两个负数。","数轴向右增大，哪个离零更近？","换一组数，−1.2 比 −1.7 更靠右，所以它更大。"],
"variance":["先核对离均差平方和和分母。","估计总体方差需要考虑估计均值占用的一个自由度。","例如有 3 个观测值，离均差平方和为 8，无偏估计为 8 ÷ 2。"],
"conditional":["先圈出题里「已知」之后的条件。它留下了哪一组？","把满足条件的那一组当成新的样本空间，其余对象先划掉。","自编例子里，全校 60 人，8 人游泳，2 人也跑步。只从游泳组抽，要比较的是 2 和 8。"],
"chain":["先检查你有没有漏掉里面那一层的变化率。","先对外层求导，再乘内层导数。","例如 (3x+1)² 的导数是 2(3x+1) × 3。"]
}
# Deliberately separate the last nudge from the worked solution. Substituting
# the solution here can leak a simplified result or an entire missing word.
LAST_HINT={
    "conditional":"先写出满足条件的总数，再写出其中也满足目标的数量。把后者放在分数线上方，自己完成这一步。",
    "correlation":"把每张图的左右两半分别看一遍。哪张图两边的趋势相互抵消？再看题目要选线性更强还是更弱。",
    "branch":"在两个试探点下方标出较小的函数值。先划掉较高点外侧，再看问题问的是保留还是排除。",
    "variance":"用离均差平方和除以样本数减一。若已知的是以样本数为分母的方差，先乘回样本数。",
    "chain":"把内层记为 u。写下外层对 u 的导数和内层对自变量的导数，相乘后再代值。",
    "negative":"如果题干有升温，先算升温后的数值。两数都为负时，选离零较近的那个。",
}

def ratio_feedback(data,raw):
    """Point to an observable discrepancy, without diagnosing its cause."""
    pair=re.fullmatch(r"(\d+)/(\d+)",raw)
    if not pair:return ""
    num,den=map(int,pair.groups())
    if den==data["all"]:
        known="分子正好是两项都符合的数量。" if num==data["both"] else ""
        return (f"{known}你把总数 {den} 写在了分母。已知「{data['context']}」后，"
                "不满足条件的还参与抽取吗？")
    if den==data["base"] and num!=data["both"]:
        return f"分母已经选对了。回到「{data['context']}」这一组，里面有多少{data['unit']}符合「{data['target']}」？"
    if num==data["base"] and den==data["both"]:
        return "这两个数都找到了。概率能大于 1 吗？核对一下分子和分母的位置。"
    return ""
def detect(text):
    return next((key for key,pattern in RULES if re.search(pattern,text,re.I)),"recall")

def concept(topic,line):
    return NAMES.get(topic) or "原文回忆 · "+re.sub(r"\s+"," ",line)[:45].rstrip()

def scatter(index,transfer=False,*,swap=False):
    """A balanced curve cancels linear association. Verify both figures numerically."""
    xs=range(-11,12)
    tilt=-1 if index%3==1 else 1
    curve_sign=-1 if index%4>=2 else 1
    jitter=lambda j: ((j*7+index*3)%11-5)/55
    line=[[x,round(tilt*x/13+jitter(x),4)] for x in xs]
    curve=[[x,round(curve_sign*(1.65*(x/11)**2-.78)+jitter(abs(x)),4)] for x in xs]
    plots=[curve,line] if bool(index%2) ^ swap else [line,curve]

    def strength(data):
        avg=sum(y for _,y in data)/len(data)
        # x is centred, so the covariance numerator is sum(x*y).
        num=sum(x*y for x,y in data)
        den=sum(x*x for x,_ in data)*sum((y-avg)**2 for _,y in data)
        return abs(num)/(den**.5)

    scores=list(map(strength,plots))
    answer=scores.index(min(scores))
    if transfer:
        text="哪组数据用直线拟合时能解释更多的纵坐标变化？"
        answer=1-answer
        why="带截距的一元线性回归中，决定系数等于相关系数的平方。点越靠近一条斜直线，解释的变异越多。"
    else:
        text="哪组数据的皮尔逊相关系数更接近 0？"
        why="弯曲的那组左右对称，线性趋势抵消。零相关也可能存在明显的非线性关系。"
    return f"散点图 {index+1} · {text}",plots,answer,why

def branch(n,transfer=False):
    x,y=-2-n,-5-n
    if n%2:x,y=y,x
    if transfer:
        # Same rule in a cost minimisation setting, with a changed orientation.
        x,y=y,x
        q=f"某项单峰成本在产量 {n+3}、{n+7} 处分别为 {x}、{y}。要使成本最低，哪侧的外段可排除？"
        answer=int(x<y)
        why="排除函数值较高一侧的外段，两试探点之间的区间仍需保留。"
    else:
        q=f"单峰函数求最小值。左试探点函数值为 {x}，右点为 {y}，应保留哪侧区间？"
        answer=int(x>y)
        why="保留较小函数值所在一侧以及两个试探点之间的区间。"
    return q,["左侧","右侧"],answer,f"两个值中较小的是 {min(x,y)}。"+why,[x,y]

def transfer(topic,n):
    if topic=="conditional":
        m=20+n
        return f"检测发现 {m} 个阳性样本，其中 {n+2} 个是假阳性。随机取一个阳性样本，它确实患病的概率是多少？",Fraction(m-n-2,m),"在所有阳性样本中扣除假阳性，再除以阳性总数。"
    if topic=="variance":
        return f"某仪器输出以 n 为分母的方差 {n+2}，共有 {n+4} 个观测。把它换算成无偏样本方差。",Fraction((n+2)*(n+4),n+3),"先乘样本数还原平方和，再除以样本数减一。"
    if topic=="chain":
        return f"温度 T=2t+{n}，传感器输出 Y=T²。求 t=2 时 Y 对 t 的变化率。",4*(4+n),"先求 2T，再乘温度变化率 2，最后代入 t=2。"
    return f"甲、乙的温度为 −{n+5} 和 −{n+7} 摄氏度。乙升高 3 度后，较高的温度是多少？",-(n+4),"先算乙升温后的读数，再比较两个负数。"

def numeric_solution(topic,n):
    if topic=="variance":
        xs=[2+n,4+n,5+n,9+n+n%5]+([7+n] if n%2 else [])
        avg=Fraction(sum(xs),len(xs))
        return f"均值为 {avg}，离均差平方和为 {sum((x-avg)**2 for x in xs)}，除以 {len(xs)-1}。"
    if topic=="conditional":return f"条件限定在 {17+n*2} 人中，交集有 {3+n%7} 人。用交集人数除以条件人数。"
    if topic=="chain":
        a,b,p,x=2+n%5,1+n,2+n%3,1+n%4
        return f"按链式法则代入 {p} × ({a} × {x} + {b})^{p-1} × {a}。"
    return "比较两个数到零的距离。两个负数中绝对值较小的更大。"

def blanks(line):
    line=line[:160]
    # Mask a complete segment, never an arbitrary four-character prefix.
    for m in re.finditer(r"[A-Za-z]{4,}|[\u4e00-\u9fff]{2,}|\d+(?:\.\d+)?",line):
        word=m[0]
        end=m.end()
        # Mask the defined term rather than erasing an entire Chinese sentence.
        if len(word)>=6:
            split=re.search(r"定义为|是指|表示|包含|需要|必须|可以|要求|满足|称为|属于|等于|是|的",word[2:-1])
            if split:
                end=m.start()+2+split.start()
                word=line[m.start():end]
        if len(word)>24 or line.count(word)!=1:continue
        yield "原文填空 · "+line[:m.start()]+" ____ "+line[end:],word

def equal(raw,key):
    tol=Fraction(1,20000) if any(ch in raw for ch in ".%％") else 0
    return abs(parse(raw)-Fraction(key))<=tol
