"""Offline browser journey through the trial kit. Clock and participant answers are synthetic."""
from datetime import datetime,timedelta,timezone
import csv,json,argparse,subprocess,sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[2]/"desktop"
cli=argparse.ArgumentParser()
cli.add_argument("output",type=Path,help="fresh output directory for simulated records and screenshots")
opt=cli.parse_args()
out=opt.output.resolve()
raw=out/"raw"
raw.mkdir(parents=True,exist_ok=False)
anchor=datetime(2026,1,1,9,0,tzinfo=timezone(timedelta(hours=8)))
def ms(d):return int(d.timestamp()*1000)
def press(text):
    p.get_by_role("button",name=text,exact=True).click()
def shot(name):
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.screenshot(path=out/(name+".png"),full_page=True)
def export():
    with p.expect_download() as item:
        press("导出本地记录")
    file=raw/item.value.suggested_filename
    item.value.save_as(file)
    return json.loads(file.read_text(encoding="utf8"))
def reset():
    p.once("dialog",lambda d:d.accept())
    press("退出并删除")
    assert p.evaluate("localStorage.length===0")
def begin(n):
    p.locator("#arm").select_option(str(n));p.locator("#agree").check()
    press("同意并开始")
def move(time):
    p.evaluate("t=>{Date.now=()=>t;tick()}",ms(time))
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    context=browser.new_context(accept_downloads=True,timezone_id="Asia/Shanghai",viewport={"width":1024,"height":830})
    p=context.new_page()
    errors=[]
    p.on("pageerror",lambda error:errors.append(str(error)))
    p.set_default_timeout(3500)
    p.goto((ROOT/"study_trial.html").as_uri())
    assert not p.evaluate("localStorage.length")
    shot("consent")
    for arm in (1,2,3,4):
        if arm==2:p.set_viewport_size({"width":390,"height":800})
        move(anchor)
        begin(arm)
        for i in range(2):
            press("开始订正")
            if p.locator("#count").count():
                if arm==1:shot("guided")
                first,second=("17","3") if "选课" in p.locator("h1").inner_text() else ("21","8")
                for n in (first,second):
                    p.fill("#count",n);press("提交这一步")
            press("完成本题")
        press("完成订正，开始计时")
        if arm==2:shot("appointment-narrow")
        record=export()
        assert record["anchor"]==ms(anchor)
        if arm==3:
            reset()
            continue
        p.add_init_script("Date.now=()=>"+str(ms(anchor+timedelta(hours=23))))
        p.reload()
        assert "明天从这里继续" in p.locator("h1").inner_text()
        move(anchor+timedelta(hours=25))
        for i in range(2):
            press("开始下一题")
            if arm==2 and not i:shot("transfer-narrow")
            answer,reason=("5/16","只看已经触发提示的16笔，5笔异常") if "交易" in p.locator(".lead").inner_text() else ("6/25","只看复查的25份，其中6份需修订")
            if arm==4 and i==1:answer="1/2"
            p.fill("#answer",answer);press("提交首答")
            assert not p.locator("#answer").count()
            p.fill("#why",reason);p.select_option("#alone","yes")
            press("确认理由")
        export();reset()
    p.set_viewport_size({"width":1024,"height":830})
    move(anchor)
    press("参加独立提醒试用")
    begin(1)
    press("确认两个时段")
    snapshot=export();shot("reminder")
    for i,x in enumerate(snapshot["rounds"]):
        move(datetime.fromtimestamp(x["due"]/1000,tz=timezone.utc))
        press("开始答题")
        p.fill("#answer","1/4" if i==0 else "3/10");press("提交首答")
        if x["method"]=="booked":
            p.select_option("#rating","unseen");press("保存体验")
    export()
    assert not errors,errors
    reset()
    browser.close()

def run(action,*extra):
    subprocess.run([sys.executable,str(ROOT/"study_trial.py"),action,str(raw),str(out/"grading.csv"),"--until","2026-01-05T09:00+08:00",*extra],check=True)
run("blind")
with (out/"grading.csv").open(encoding="utf-8-sig",newline="") as f:
    rows=list(csv.DictReader(f))
assert len(rows)==6 and all("method" not in row and "code" not in row for row in rows)
with (out/"grading.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader()
    for r in rows:w.writerow(dict(r,grade=1))
run("report","--out",str(out/"report"))
s=json.loads((out/"report/summary.json").read_text(encoding="utf8"))
assert s["participants"]["mature"]==4
assert s["education"]["direct"]["pass"]==2
assert s["education"]["guided"]["pass"]==3
assert s["education"]["guided"]["no_return_record"]==1
assert s["reminder"]["todo"]["sent"]==1 and s["reminder"]["booked"]["sent"]==1
print("Synthetic browser study PASS. No real students or OS notifications.")
