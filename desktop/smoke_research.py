"""Headless, isolated UI check for search entry, citations and unsafe result text."""
import asyncio
from unittest.mock import patch

from playwright.async_api import async_playwright

import app
from test_lesson_navigation import LessonNavigation
from test_research import FIRST, exa, tool


async def drive(case, browser):
    page = await browser.new_page(viewport={"width": 1080, "height": 800})
    page.set_default_timeout(16000)
    await page.context.route("**/*", lambda route: route.abort())
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    async def invoke(op, args):
        return await asyncio.to_thread(case.api.desk, op, args)

    await page.expose_function("invokeDesk", invoke)
    await page.set_content(app.ui_template("campus.html").replace("VIEW_MODE", "main"))
    await page.evaluate("""()=> {
        window.pywebview = {api:{desk:window.invokeDesk}}
        window.dispatchEvent(new Event("pywebviewready"))
    }""")
    editor = page.locator("#msg")
    await editor.fill("example")
    await page.get_by_role("button", name="添加", exact=True).click()
    await page.get_by_role("button", name="联网检索").click()
    case.assertEqual(await editor.input_value(), "联网检索 example")
    case.provider.extend(tool("web_search_exa", query="example"), "公开摘要 [1]。未检索编号 [99]。")
    result = FIRST.replace("Example feed", '<img src=x onerror="window.bad=1"> Example feed')
    with patch("research._read", return_value=exa(result)):
        await editor.press("Enter")
        await page.locator(".webSource").wait_for()
    case.assertEqual(await page.locator(".webSources img").count(), 0)
    case.assertEqual(await page.locator(".webCite").count(), 1)
    link = page.locator(".webCite")
    case.assertEqual(await link.get_attribute("href"), "https://example.org/posts")
    case.assertEqual(await link.get_attribute("rel"), "noopener noreferrer")
    case.assertIn("example.org", await page.locator(".webSource").inner_text())
    async with page.expect_popup() as popup:
        await link.click()
    await (await popup.value).close()
    case.assertEqual(await page.locator(".webSource").count(), 1)
    for width in (1080, 700):
        await page.set_viewport_size({"width": width, "height": 840})
        case.assertTrue(await page.locator(".webSources").evaluate("el=>el.scrollWidth<=el.clientWidth"))
    case.assertFalse(errors)
    print("Search composer, source escaping, citation click, 1080px and 700px passed.")


async def run():
    case = LessonNavigation()
    try:
        case.setUp()
        async with async_playwright() as pl:
            browser = await pl.chromium.launch(headless=True)
            try:
                await drive(case, browser)
            finally:
                await browser.close()
    finally:
        case.doCleanups()


if __name__ == "__main__":
    asyncio.run(run())
