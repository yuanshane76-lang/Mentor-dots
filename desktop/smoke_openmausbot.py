"""Exercise the Mentor UI in a hidden browser with the actual isolated runtime."""
import asyncio
import base64
from datetime import timedelta
import json
import os
import re
from threading import Event
from time import monotonic

from playwright.async_api import async_playwright

import app
from drills import build_v1
from sample_course import deck
from test_learning_model_flow import CONDITION_SLIDES, PREPARATION_ACTIONS, SplitReply
from test_openmausbot_pilot import NOW, OUTPUT, SOURCE, PilotFlow, tool_call


async def send(page, text):
    await page.locator("#msg").fill(text)
    await page.locator("#msg").press("Enter")


async def answer(case, page, course, *, wrong=False):
    await page.locator("#blank").wait_for(timeout=12000)
    quiz=await page.evaluate("c.quiz")
    if quiz["needsReason"]:
        total,base,both=map(int,re.findall(r"\d+",quiz["q"])[:3])
        value=f"{both}/{total if wrong else base}"
    else:
        question,right,other=build_v1("conditional",0)
        case.assertEqual(quiz["q"],question)
        value=str(other if wrong else right)
    case.provider.extend("看看题目限定的那组样本，再核对分母。")
    await page.locator("#blank").fill(value)
    await page.locator("#blank").press("Enter")
    if quiz["needsReason"]:
        reason=page.get_by_role("button",name=f"已知触发提示，只对这 {base} 笔计算比例。",exact=True)
        await reason.wait_for()
        case.provider.extend("你根据题目给定的条件选定了样本范围。")
        await reason.click()
    await page.wait_for_function("!pending && !busy")
    proof=(await asyncio.to_thread(case.room,course))["proof"][-1]
    case.assertEqual(proof["status"],"需复测" if wrong else "独立通过")
    return proof


async def exercise(case, page, output):
    api = case.api
    browser_errors=[]
    page.on("pageerror",lambda error:browser_errors.append(str(error)))
    await page.route("**/*",lambda route:route.abort())

    async def invoke(payload):
        method=payload["method"]
        if method not in ("desk","library"):
            raise ValueError("Unexpected desktop method")
        return await asyncio.to_thread(getattr(api,method),*payload["args"])

    await page.expose_function("invokeDesktop",invoke)
    await page.set_content(app.ui_template("campus.html").replace("VIEW_MODE","main"))
    await page.evaluate("""() => {
        window.pywebview = {api:{
            desk: (...args) => window.invokeDesktop({method:'desk',args}),
            library: (...args) => window.invokeDesktop({method:'library',args}),
        }}
        window.dispatchEvent(new Event('pywebviewready'))
    }""")
    try:
        await page.wait_for_function("typeof S !== 'undefined' && !!S?.rooms",timeout=8000)
    except Exception as error:
        raise AssertionError(await page.evaluate("""() => ({
            state:typeof S, rpc:typeof rpc, ready:document.readyState, toast:document.querySelector('#toast')?.textContent
        })"""),browser_errors) from error
    await page.get_by_role("heading", name="从一份材料开始学").wait_for()
    case.assertTrue(await page.get_by_role("button", name="导入学习材料", exact=True).is_visible())
    slide=[(title,"条件概率。"+text) for title,text in CONDITION_SLIDES]
    raw=base64.b64encode(deck(slide)).decode()
    case.provider.extend(*(tool_call(op) for op in PREPARATION_ACTIONS),"先确认条件事件缩小了哪一组样本。")
    await page.evaluate("""raw => enroll(false, [
        new File([Uint8Array.from(atob(raw), ch => ch.charCodeAt(0))], '条件概率.pptx')
    ])""",raw)
    await page.wait_for_function("!!$('quickSubmit') && !$('quickSubmit').disabled")
    await page.locator("#quickSubmit").click()
    await page.wait_for_function("k !== 'home' && c?.preparation?.phase === 'ready' && !pending",timeout=45000)
    course=await page.evaluate("k")
    await page.screenshot(path=output/"course-ready.png")

    case.provider.extend("## 给定条件与分母\n\n先把满足条件的样本放在一起，再从这一组里找目标。")
    await page.get_by_role("button",name="开始学习",exact=True).first.click()
    await page.wait_for_function("!pending && !!c.position")
    initial=await page.locator("#messages .mine").count()
    proceed=Event()
    case.provider.extend(SplitReply("## 条件事件限定范围\n\n先看分母。","再算同时满足两个条件的人数。",proceed))
    start=monotonic()
    await send(page,"继续")
    messages=page.locator("#messages")
    report={}
    try:
        await messages.locator(".mine[data-sending]").wait_for(timeout=3500)
        report["local_echo_ms"]=round(1000*(monotonic()-start),1)
        bubble=messages.locator(".mine[data-sending]")
        case.assertEqual(await bubble.text_content(),"继续")
        case.assertTrue(await bubble.evaluate("""node => {
            const bounds=node.getBoundingClientRect(), parent=node.parentNode.getBoundingClientRect()
            return parent.right-bounds.right < 45 && bounds.width < parent.width * 0.6
        }"""))
        await messages.get_by_text("先看分母。",exact=True).wait_for(timeout=6500)
        report["first_text_ms"]=round(1000*(monotonic()-start),1)
        await page.screenshot(path=output/"live-reply.png")
    finally:
        proceed.set()
    await messages.get_by_text("再算同时满足两个条件的人数。",exact=False).last.wait_for(timeout=10000)
    await page.wait_for_function("!pending && !busy")
    case.assertEqual(await messages.locator(".mine").count(),initial+1)
    case.assertEqual(await messages.locator(".mine").last.inner_text(),"继续")

    await page.locator("#courseMapEntry").click()
    await page.get_by_role("heading", name="学习主线").wait_for()
    active_point = page.locator('.studyPoint[aria-current="step"]')
    case.assertTrue(await active_point.is_visible())
    case.assertTrue(await page.evaluate("syllabusView.network.pathProgress.active === c.position.topic"))
    await page.keyboard.press("Escape")
    await page.locator("#modal").wait_for(state="hidden")

    case.provider.extend(tool_call("start_practice"), "请独立算一遍，留意给定条件。")
    await send(page,"可以出一道题让我试试吗？")
    wrong=await answer(case,page,course,wrong=True)
    await page.screenshot(path=output/"attempt-needs-review.png")
    await page.get_by_role("button",name="暂放",exact=True).click()
    await page.wait_for_function("!c.quiz && !pending && !busy")
    await asyncio.to_thread(case.review,course,NOW+timedelta(minutes=16),force_same=True)
    await page.evaluate("selectRoom('home')")
    await page.get_by_role("button",name="去练习",exact=True).wait_for(timeout=13000)
    await page.screenshot(path=output/"mentor-review.png")
    await page.get_by_role("button",name="去练习",exact=True).click()
    await page.wait_for_function("k !== 'home' && !!$('readerFile') && !!c.quiz && !pending",timeout=13000)
    case.assertEqual(await page.evaluate("k"),course)
    case.assertEqual(await page.locator("#readerNumber").input_value(),"1")
    case.assertEqual(await page.evaluate("c.quiz.concept"),wrong["concept"])
    for pane,direction in (("teacherDivider",1),("readerDivider",-1)):
        divider=page.locator("#"+pane)
        before=await divider.get_attribute("aria-valuenow")
        bounds=await divider.bounding_box()
        case.assertTrue(bounds)
        x,y=bounds["x"]+bounds["width"]/2,bounds["y"]+110
        await page.mouse.move(x,y)
        await page.mouse.down()
        await page.mouse.move(x+direction*28,y,steps=4)
        await page.mouse.up()
        case.assertNotEqual(await divider.get_attribute("aria-valuenow"),before)
        await page.wait_for_function("!pending && !busy")
    await page.screenshot(path=output/"anchored-practice.png")
    await page.set_viewport_size({"width":500,"height":740})
    case.assertTrue(await page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
    await page.screenshot(path=output/"source-narrow.png")
    await page.evaluate("closeLearningPane()")
    case.api._school.simulated_time=NOW+timedelta(minutes=20)
    correct=await answer(case,page,course)
    case.assertNotEqual(wrong["id"],correct["id"])
    await asyncio.to_thread(case.review,course,NOW+timedelta(minutes=46),force_same=True)
    await page.evaluate("selectRoom('home')")
    await page.wait_for_function("k === 'home' && !pending && !busy")
    case.assertEqual(await page.get_by_role("button",name="去练习",exact=True).count(),0)
    await page.screenshot(path=output/"mentor-quiet.png")
    await page.evaluate("selectRoom("+json.dumps(course)+").then(evidence)")
    await page.get_by_text("独立通过",exact=False).first.wait_for(timeout=8000)
    await page.screenshot(path=output/"attempt-record.png")
    await page.keyboard.press("Escape")
    await page.locator("#modal").wait_for(state="hidden")
    await page.set_viewport_size({"width":1250,"height":820})
    case.api._school.simulated_time = NOW + timedelta(days=2)
    learning_position = await page.evaluate("c.position")
    await page.locator("#courseMapEntry").click()
    await page.get_by_role("button", name="开始复测", exact=True).click(timeout=8000)
    await page.wait_for_function("!!c.quiz && !pending && !busy")
    case.assertEqual(await page.evaluate("c.quiz.concept"),correct["concept"])
    case.assertEqual(await page.evaluate("c.position"),learning_position)
    case.assertFalse(browser_errors,browser_errors)
    case.assertFalse(case.provider.errors or case.provider.moves)
    return dict(report, course=course, source_page=1, ui_errors=browser_errors,
                proof=[wrong["status"],correct["status"]], suggestion_count_after_recheck=0,
                screenshots=sorted(item.name for item in output.glob("*.png")))


async def main():
    if not SOURCE:
        raise ValueError("请先安装 OpenMausBot，然后运行 scripts/check-openmausbot.ps1 -Mode Walkthrough。")
    case=PilotFlow()
    output=OUTPUT/"ui"
    output.mkdir(parents=True,exist_ok=True)
    try:
        case.setup_profile()
        async with async_playwright() as playwright:
            browser=await playwright.chromium.launch(channel=os.environ.get("MENTOR_BROWSER_CHANNEL","msedge"),headless=True)
            try:
                page=await browser.new_page(viewport={"width":1250,"height":820})
                report=await exercise(case,page,output)
                (output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
                print(json.dumps(report,ensure_ascii=False))
            finally:
                await browser.close()
    finally:
        case.doCleanups()


if __name__ == "__main__":
    asyncio.run(main())
