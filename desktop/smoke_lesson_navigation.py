"""Run the bundled UI against a temporary course and the loopback model fixture."""
import asyncio
import json
import os
from pathlib import Path

from playwright.async_api import async_playwright

import app
from test_lesson_navigation import LessonNavigation


async def drive(case, browser):
    page = await browser.new_page(viewport={"width": 1130, "height": 800})
    page.set_default_timeout(12000)
    await page.route("**/*", lambda route: route.abort())
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    release = asyncio.Event()

    async def invoke(op, args):
        if op in ("lesson", "chat"):
            await release.wait()
        return await asyncio.to_thread(case.api.desk, op, args)

    await page.expose_function("invokeDesk", invoke)
    await page.set_content(app.ui_template("campus.html").replace("VIEW_MODE", "main"))
    await page.evaluate("""course => {
        window.pywebview = {api:{desk:window.invokeDesk}}
        k = course
        window.dispatchEvent(new Event('pywebviewready'))
    }""", case.k)
    messages = page.locator("#messages")
    actions = messages.locator(".stepActions")
    source = messages.locator(".lessonSourceLink").last
    await actions.wait_for()
    case.assertIn("讲解依据", await source.inner_text())
    case.assertEqual(await actions.locator("button").all_inner_texts(),
                     ["继续", "换个例子", "没看懂", "试一道题"])
    evidence = []
    sent = []
    output = Path(__file__).parent / "build" / "navigation"
    output.mkdir(exist_ok=True, parents=True)
    for index, (request, heading, response, target) in enumerate([
        ("换个例子", "编码器提取轮廓", "以风景照为例，可以先看山峰的轮廓。", 1),
        ("换个例子", "编码器提取笔画", "换成手写数字，可以先看笔画。", 1),
        ("哪一步呀？", "图像进入编码器", "现在讲的是编码器如何把图像转换为特征。", 1),
        ("继续", "在特征上去噪", "编码之后，去噪过程直接处理特征。", 2),
    ], 1):
        comparison = ("\n\n| | 甲 | 乙 |\n| --- | --- | --- |\n"
                      "| 调整前 | 0.85 | −0.41 |\n| **调整后** | 0.90 | −0.05 |") if index == 4 else ""
        case.provider.extend(f"## {heading}\n\n{response}{comparison}")
        release.clear()
        if request == "哪一步呀？":
            await page.locator("#msg").fill(request)
            await page.locator("#msg").press("Enter")
        else:
            await actions.get_by_role("button", name=request, exact=True).click()
        sent.append(request)
        try:
            await messages.locator(".mine[data-sending]").wait_for(timeout=2500)
            case.assertEqual(await messages.locator(".mine").all_text_contents(), sent)
        finally:
            release.set()
        await messages.get_by_text(heading, exact=True).last.wait_for()
        await page.wait_for_function("!busy && !pending")
        await actions.wait_for()
        case.assertEqual(await messages.locator(".mine").all_text_contents(), sent)
        case.assertIn(response, await messages.inner_text())
        case.assertIn(f"第 {target} 页", await source.inner_text())
        case.assertIn(f"下一点在第 {target+1} 页", await actions.inner_text())
        state = case.saved()
        room = state["rooms"][case.k]
        position = room["learning"]["position"]
        case.assertEqual((position["page"], position["scaffold"]), (target, 0))
        case.assertFalse(room["bot"].get("notes"))
        case.assertFalse(state.get("botInbox"))
        case.assertFalse(room["proof"])
        case.assertFalse(case.provider.errors or case.provider.moves)
        packet = case.provider.requests[-1]
        evidence.append(dict(request=request, page=target, heading=heading, scaffold=position["scaffold"],
                             notes=len(room["bot"].get("notes", [])), followups=len(state.get("botInbox", [])),
                             tools=[t["function"]["name"] for t in packet.get("tools", [])]))
        if index == 3:
            await page.screenshot(path=output / "locate.png")
            await page.set_viewport_size({"width": 500, "height": 740})
    case.assertTrue(await actions.evaluate("node => node.scrollWidth <= node.clientWidth + 1"))
    table = messages.locator(".bodyText table")
    case.assertEqual(await table.locator("thead th").all_text_contents(), ["", "甲", "乙"])
    case.assertEqual(await table.locator("tbody tr").count(), 2)
    case.assertEqual(await table.locator("strong").text_content(), "调整后")
    case.assertTrue(await table.evaluate("node => node.getBoundingClientRect().right <= innerWidth"))
    case.assertTrue(await page.evaluate("""() => {
        const turn = liveTurn()
        try {
            const prefix = '|名|值|\\n|---|---|\\n|输入|<img src=x>|\\n'
            showTeacherProgress(turn, {active:true, text:prefix+'|输出|0.'})
            const content = turn.reply
            if (content.querySelector('img') || !content.textContent.includes('0.')) return false
            showTeacherProgress(turn, {active:true, text:prefix+'|输出|0.4|'})
            return !content.querySelector('img') && content.querySelectorAll('tbody tr').length === 2
        } finally { turn.remove() }
    }"""))
    await page.screenshot(path=output / "continue.png")
    await page.evaluate("""() => {
        coursePages.set(k, {room:k,doc:c.ids[0],page:2})
        attachReaderPage()
    }""")
    case.provider.extend("## 课件问题\n\n看看特征如何变化。")
    await page.locator("#msg").fill("这一页讲什么？")
    await page.locator("#msg").press("Enter")
    await messages.get_by_text("课件问题", exact=True).last.wait_for()
    await page.wait_for_function("!busy && !pending")
    case.assertIn("你引用的课件", await source.inner_text())
    case.assertTrue(await page.locator("#sourceContext").is_hidden())
    case.provider.extend("## 继续讨论\n\n这里仍在讨论特征。")
    await page.locator("#msg").fill("再解释一下")
    await page.locator("#msg").press("Enter")
    await messages.get_by_text("继续讨论", exact=True).last.wait_for()
    await page.wait_for_function("!busy && !pending")
    case.assertIn("讲解依据", await source.inner_text())
    case.assertFalse(errors, errors)
    return output, evidence


async def run():
    case = LessonNavigation()
    try:
        case.setUp()
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(channel=os.environ.get("MENTOR_BROWSER_CHANNEL"), headless=True)
            try:
                output, evidence = await drive(case, browser)
            finally:
                await browser.close()
    finally:
        case.doCleanups()
    result = json.dumps(evidence, ensure_ascii=False, indent=2)
    (output / "steps.json").write_text(result, encoding="utf8")
    print(result)
    print(output)


if __name__ == "__main__":
    asyncio.run(run())
