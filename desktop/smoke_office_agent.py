"""Check Office streaming and the optimistic bubble in isolated WebView2 windows."""
from dataclasses import replace
from functools import partial
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

import app
from bot_manager import TurnActivity
from model_settings import ModelSettings
from smoke_learning_model import Preview
from test_learning_model_flow import FixtureProvider, SplitReply, tool
from test_office_agent_flow import DECK_NAME, TITLE
from walkthrough import Tour


QUESTION = "给我生成一个介绍你的ppt"
APPROACH = "先挑三项最常用的能力，每页讲清一项。"
PROVIDER_THOUGHT = "fixture: provider thinking"
SLIDES = [
    {"type":"title", "title":"认识 Mentor-dots", "body":"从读材料到安排复习"},
    {"type":"content", "title":TITLE, "items":["导入 PPT 或 PDF，由课程 Dot 整理内容并支持随时提问。"]},
    {"type":"content", "title":"按学习证据调整复习", "items":["根据作答情况安排练习和复测。"]},
    {"type":"content", "title":"把资料整理成文件", "items":["在对话中生成演示、文档和电子表格。"]},
]


def exercise(api, directory, provider, resume_file, capture=False):
    tour = Tour(api, directory, False)
    begin_tools = Event()
    release = Event()

    def verify_readback(body):
        assert body["messages"][-1]["role"] == "tool"
        assert "按学习证据调整复习" in str(body["messages"][-1]["content"])
        return SplitReply("**演示文稿**", "已经生成。", release)

    provider.extend(
        SplitReply(PROVIDER_THOUGHT, tool("plan_work", approach=APPROACH,
                   steps=["列出关键功能", "生成并读回演示文稿"]), begin_tools, "reasoning_content"),
        tool("load_skill", skill="dsh-office"),
        tool("pptx_create", destination_path=DECK_NAME, slides=SLIDES),
        tool("pptx_read", file_path=DECK_NAME),
        verify_readback,
    )
    try:
        tour.show(tour.win)
        tour.wait("!!S && !$('msg').disabled")
        tour.js("$('msg').focus();$('msg').value=" + json.dumps(QUESTION) +
                ";$('msg').dispatchEvent(new Event('input'));void send()")
        tour.wait("!!document.querySelector('#messages > .mine[data-sending]')")
        before = tour.js("document.querySelector('#messages > .mine[data-sending]').getBoundingClientRect().right - "
                         "$('messages').getBoundingClientRect().right")
        assert abs(before) < 2, before
        tour.wait("!!document.querySelector('.liveTimeline .thinkingRow.toolRunning')")
        assert tour.js("document.querySelector('.liveReply').hidden")
        assert tour.js("document.querySelector('.liveTimeline summary').textContent.includes('思考中')")
        assert not tour.js("document.body.innerText.includes(" + json.dumps(PROVIDER_THOUGHT) + ")")
        tour.js("document.querySelector('.liveTimeline .thinkingRow summary').click()")
        tour.wait("document.body.innerText.includes(" + json.dumps(PROVIDER_THOUGHT) + ")")
        if capture:
            tour.shot("mentor-thinking-live")
        begin_tools.set()
        tour.wait("document.querySelector('.toolRunning [title=pptx_create]')?.parentElement.textContent.includes('进行中')")
        if capture:
            tour.shot("mentor-tool-running")
        resume_file.set()
        tour.wait("document.querySelector('.liveReply strong')?.textContent==='演示文稿'")
        assert abs(tour.js("document.querySelector('#messages > .mine[data-sending]').getBoundingClientRect().right - "
                           "$('messages').getBoundingClientRect().right")) < 2
        for value in ("已思考", "dsh-office", "制作演示文稿", "读取演示文稿", DECK_NAME, APPROACH):
            assert tour.js("document.querySelector('.liveTimeline').textContent.includes(" + json.dumps(value) + ")"), value
        assert tour.js("!$('stopReply').hidden && $('send').hidden")
        release.set()
        tour.wait("!busy && !pending && !!document.querySelector('.officeArtifact')")
        assert tour.js("document.querySelectorAll('#messages .mine').length===1")
        assert tour.js("!document.querySelector('#messages > .mine[data-sending]')")
        after = tour.js("document.querySelector('#messages > .mine').getBoundingClientRect().right - "
                        "$('messages').getBoundingClientRect().right")
        assert abs(before-after) < 2, (before, after)
        assert tour.js("document.querySelector('.bodyText strong')?.textContent==='演示文稿'")
        assert tour.js("document.querySelector('.officeArtifact b').textContent===" + json.dumps(DECK_NAME))
        assert tour.js("document.querySelector('.turnTimeline').open && $('stopReply').hidden")
        assert tour.js("document.body.innerText.includes(" + json.dumps(PROVIDER_THOUGHT) + ")")
        tour.js("document.querySelector('.thinkingRow summary').click()")
        assert not tour.js("document.body.innerText.includes(" + json.dumps(PROVIDER_THOUGHT) + ")")
        assert provider.requests[0]["thinking"] == {"type":"enabled"}
        assert provider.requests[0]["reasoning_effort"] == "low"
        assert any(row.get("reasoning_content") == PROVIDER_THOUGHT for row in provider.requests[1]["messages"])
        if capture:
            tour.js("$('stream').scrollTop+=Math.min(0,document.querySelector('#messages > .mine').getBoundingClientRect().top-"
                    "$('stream').getBoundingClientRect().top-8)")
            tour.shot("mentor-execution-result")
    finally:
        begin_tools.set()
        resume_file.set()
        release.set()


def main():
    provider = FixtureProvider()
    resume_file = Event()
    apply_event = TurnActivity.event

    def observe_event(activity, event):
        apply_event(activity, event)
        if event.get("kind") == "start" and event.get("name") == "pptx_create":
            if not resume_file.wait(12):
                raise TimeoutError("WebView2 did not observe the file tool starting")

    output = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if output:
        output.mkdir(parents=True, exist_ok=True)
    try:
        with (TemporaryDirectory(prefix="mentor-office-webview-") as profile,
              patch.object(app, "ModelSettings", partial(ModelSettings, environ={"DSKEY":"fixture-office-ui"})),
              patch.object(TurnActivity, "event", observe_event)):
            desktop = Preview(Path(profile))
            desktop._connection = replace(desktop._connection, endpoint=provider.endpoint)
            desktop.launch(lambda api: exercise(api, output or Path(profile), provider, resume_file, capture=bool(output)))
            if not getattr(desktop, "passed", False):
                raise RuntimeError(desktop.failure)
            assert not provider.errors and not provider.moves, provider.errors
    finally:
        provider.close()
    print("WebView2: live thinking, plan and tools, streamed markup, and persisted PPTX card passed.")


if __name__ == "__main__":
    main()
