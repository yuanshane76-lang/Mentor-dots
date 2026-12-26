"""Public lookup through OpenMausBot, with isolated model and network fixtures."""
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import test_lesson_navigation as navigation
from test_learning_model_flow import SOURCE, tool
from research import ResearchTools, public_lookup


def exa(text):
    result = {"content": [{"type": "text", "text": text}]}
    return "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}) + "\n\n"


FIRST = "Title: Example feed\nURL: https://example.org/posts\nPublished: 2026-01-03T14:28:00Z\nAuthor: N/A\nHighlights:\nA public excerpt"
GITHUB = json.dumps({"items": [{"full_name": "owner/project", "html_url": "https://github.com/owner/project",
                                "description": "Test library", "stargazers_count": 25, "pushed_at": "2026-01-04T00:00:00Z"}]})
ARXIV = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A test paper</title>
<id>http://arxiv.org/abs/2601.10001v1</id><author><name>Example</name></author>
<published>2026-01-02T00:00:00Z</published><summary>An abstract</summary></entry></feed>"""


def call(server, name, **args):
    return server.request({"id": 2, "method": "tools/call", "params": {"name": name, "arguments": args}})["result"]


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tools = ResearchTools()
        self.tools.request({"id": 1, "method": "initialize"})

    def test_scope(self):
        for q in ("tibo最新发了什么", "搜一下这家公司的官网", "查一下 GitHub 上的 MCP 项目", "联网检索 量化",
                  "找几篇关于扩散模型的论文", "What's the latest on OpenAI?"):
            self.assertTrue(public_lookup(q), q)
        for q in ("继续", "我今天要学什么", "别联网，讲讲最新的课件", "查一下我的课程进度", "解释这篇论文",
                  "查一下我今天还有什么课", "找一下我的笔记", "我刚刚发了什么", "看看最近的作答记录"):
            self.assertFalse(public_lookup(q), q)
        self.assertTrue(public_lookup("我说的是 OpenAI 的那位", previous=True))
        self.assertFalse(public_lookup("我说的是 OpenAI 的那位"))
        self.assertFalse(public_lookup("我说的是我的课件", previous=True))
        self.assertFalse(public_lookup("我说的是这页，不要联网", previous=True))

    @patch("research._read")
    def test_dedup_private_links_and_untrusted_fetch(self, read):
        read.return_value = exa("\n\n---\n\n".join([FIRST, FIRST] + [
            FIRST.replace("https://example.org/posts", url) for url in (
                "file:///D:/test", "https://127.0.0.1/local", "https://a@site.com/x", "https://localhost/a")]))
        result = call(self.tools, "web_search_exa", query="example")["structuredContent"]
        self.assertEqual([r["n"] for r in result["results"]], [1])
        self.assertEqual(result["results"][0]["date"], "2026-01-03")
        self.assertEqual(len(self.tools.sources), 1)
        for args in ({"source": 2}, {"source": True}, {"urls": ["https://example.org/"]}):
            self.assertTrue(call(self.tools, "web_fetch_exa", **args)["isError"])
        for query in ("", "C:\\Users\\student\\private.docx", "sk-"+"a"*42, "a@example.com", "x"*220):
            self.assertTrue(call(self.tools, "web_search_exa", query=query)["isError"])
        self.assertEqual(read.call_count, 1)

    @patch("research._read")
    def test_unusable_search_switches_to_validated_public_results(self, read):
        rss = """<rss><channel><item><link>http://127.0.0.1/</link></item>
        <item><title>Feed</title><link>https://example.org/feed</link></item></channel></rss>"""
        for initial in (TimeoutError(), URLError("private details"), "<html>proxy</html>", exa(""),
                        exa(FIRST.replace("example.org", "127.0.0.1")), exa("Title: missing URL")):
            with self.subTest(initial=initial):
                server = ResearchTools()
                read.side_effect = [initial, rss]
                out = server.call("web_search_exa", {"query": "tibo的最新消息是什么"})
                self.assertIn("Bing", out["summary"])
                self.assertEqual([s["url"] for s in server.sources], ["https://example.org/feed"])
                self.assertEqual(parse_qs(urlsplit(read.call_args.args[0].full_url).query)["q"],
                                 ["tibo的最新消息是什么"])

    @patch("research._read")
    def test_unreadable_primary_body_only_retries_a_returned_link(self, read):
        read.side_effect = [exa(FIRST), exa("403 Forbidden"), "Readable page", exa(FIRST)]
        call(self.tools, "web_search_exa", query="a public feed")
        body = call(self.tools, "web_fetch_exa", source=1)["structuredContent"]
        self.assertEqual(body["text"], "Readable page")
        self.assertEqual(read.call_args.args[0].full_url, "https://r.jina.ai/https://example.org/posts")
        self.assertIn("Exa", call(self.tools,"web_search_exa",query="other feed")["structuredContent"]["summary"])

    @patch("research._read")
    def test_two_broken_indexes_stop_web_calls_but_not_other_tools(self, read):
        read.side_effect = [URLError("private details"), "<html>proxy</html>", GITHUB]
        for q in ("tibo latest", "Tibo"):
            failure = call(self.tools, "web_search_exa", query=q)
            self.assertTrue(failure["isError"])
            self.assertTrue(failure["_meta"]["unavailable"])
            self.assertIn("Exa", str(failure))
            self.assertIn("Bing", str(failure))
            self.assertNotIn("private details", str(failure))
        self.assertEqual(read.call_count, 2)
        self.assertEqual(self.tools.sources, [])
        self.assertIn("GitHub", call(self.tools, "search_github", query="example")["structuredContent"]["summary"])

    @patch("research._read", side_effect=[ARXIV, GITHUB, TimeoutError("do not disclose"), TimeoutError()])
    def test_public_indexes_and_timeout(self, read):
        call(self.tools, "search_papers", query="latent diffusion")
        query = parse_qs(urlsplit(read.call_args_list[0].args[0].full_url).query)
        self.assertEqual(query["search_query"], ['all:"latent diffusion"'])
        call(self.tools, "search_github", query="example")
        self.assertEqual([s["url"] for s in self.tools.sources], [
            "https://arxiv.org/abs/2601.10001v1", "https://github.com/owner/project"])
        failure = call(self.tools, "web_search_exa", query="example")
        self.assertTrue(failure["isError"])
        self.assertNotIn("do not disclose", str(failure))
        self.assertIn("超时", str(failure))

    @patch("research._read", return_value=exa(FIRST))
    def test_network_budget_is_per_turn(self, read):
        for _ in range(5):
            call(self.tools, "web_search_exa", query="example")
        self.assertTrue(call(self.tools, "web_fetch_exa", source=1)["isError"])
        self.assertEqual(read.call_count, 5)
        other = ResearchTools()
        other.request({"method": "initialize"})
        self.assertTrue(call(other, "web_fetch_exa", source=1)["isError"])

    @patch("research._read")
    def test_rate_limit_switches_indexes_and_reads_only_the_returned_link(self, read):
        rss = """<rss><channel><item><title>Public feed</title><link>https://example.org/new</link>
        <description>Newest indexed item</description><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate>
        </item></channel></rss>"""
        read.side_effect = [HTTPError("https://mcp.exa.ai/mcp",429,"limited",{},None), rss, rss,
                            "Title: Public feed\nMarkdown Content:\nPage body"]
        for _ in range(2):
            result = call(self.tools, "web_search_exa", query="public feed")["structuredContent"]
            self.assertIn("Bing", result["summary"])
            self.assertEqual(result["results"][0]["date"], "")
        result = call(self.tools, "web_fetch_exa", source=1)["structuredContent"]
        self.assertIn("Page body", result["text"])
        self.assertIn("Jina", result["summary"])
        repeated = call(self.tools, "web_fetch_exa", source=1)["structuredContent"]
        self.assertIn("本轮已读", repeated["summary"])
        self.assertNotIn("text", repeated)
        self.assertEqual([c.args[0].host for c in read.call_args_list],
                         ["mcp.exa.ai","www.bing.com","www.bing.com","r.jina.ai"])
        self.assertEqual(read.call_args.args[0].full_url, "https://r.jina.ai/https://example.org/new")


@unittest.skipUnless(SOURCE, "OpenMausBot runtime unavailable")
class ResearchChat(unittest.TestCase):
    def setUp(self):
        self.case = navigation.LessonNavigation()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    @patch("research._read", side_effect=[exa(FIRST), exa("# Example feed\nURL: https://example.org/posts\n\nA checked statement")])
    def test_mentor_search_read_and_persist_without_course_or_key(self, read):
        c = self.case
        c.provider.extend(tool("web_search_exa", query="Tibo posts"), tool("web_fetch_exa", source=1),
                          "可查到的更新见 [1]。")
        result = c.api.desk("chat", dict(k="home", text="tibo最新发了什么", clientTurn="3"*32))
        self.assertFalse(c.provider.errors)
        self.assertNotIn("error", result)
        first = c.provider.requests[-3]
        self.assertNotIn("推理过程", str(first["messages"]))
        self.assertNotIn("propose_plan", str(first["tools"]))
        self.assertIn("A checked statement", str(c.provider.requests[-1]["messages"]))
        requests = [item.args[0] for item in read.call_args_list]
        self.assertEqual([req.host for req in requests], ["mcp.exa.ai"]*2)
        self.assertEqual(json.loads(requests[1].data)["params"]["arguments"]["urls"], ["https://example.org/posts"])
        for req in requests:
            self.assertNotIn("fixture", str(req.headers)+str(req.data))
        m = c.saved()["rooms"]["home"]["messages"][-1]
        self.assertEqual(m["webSources"], [{"n": 1, "url": "https://example.org/posts", "title": "Example feed", "date": "2026-01-03"}])
        self.assertNotIn("A public excerpt", str(m))
        search, fetch = [r for r in m["timeline"] if r["kind"] == "tool"]
        self.assertEqual((search["label"], search["subject"]), ("搜索网页", "Tibo posts"))
        self.assertEqual((fetch["label"], fetch["subject"]), ("阅读来源", "Example feed"))
        self.assertNotIn("web_search_exa", str(c.provider.requests[0]["tools"]))

    @patch("research._read", return_value=GITHUB)
    def test_agent_can_choose_search_without_a_keyword_and_drops_private_context(self, read):
        c = self.case
        engine = c.api._bots.worker.process
        q = "Which libraries implement public low rank adapters?"
        self.assertFalse(public_lookup(q))
        c.provider.extend(tool("load_skill", skill="search"), tool("search_github", query="low rank adapters"))
        c.send("chat", "可以参考 [1]。", text=q)
        first, lookup, final = c.provider.requests[-3:]
        self.assertNotIn("search_github", str(first["tools"]))
        self.assertIn("search_github", str(lookup["tools"]))
        self.assertIn(q, str(lookup["messages"]))
        for req in (lookup, final):
            self.assertNotIn("推理过程", str(req["messages"]))
            self.assertNotIn("编码器", str(req["messages"]))
            self.assertNotIn("remember_focus", str(req["tools"]))
        item = c.saved()["rooms"][c.k]["messages"][-1]
        self.assertTrue(item["research"])
        self.assertEqual(item["usage"]["calls"], 3)
        self.assertEqual(item["tools"], ["load_skill:search","search_github"])
        self.assertNotIn("lessonStep", item)
        self.assertIs(c.api._bots.worker.process, engine)
        self.assertFalse(c.provider.errors or c.provider.moves)
        read.assert_called_once()

    @patch("research._read", return_value=GITHUB)
    def test_subject_keeps_its_place_and_offline_instruction_wins(self, read):
        c = self.case
        before = c.saved()["rooms"][c.k]
        c.provider.extend(tool("search_github", query="example"))
        c.send("chat", "找到了这个项目 [1]。", text="找一下 GitHub 上的示例项目")
        after = c.saved()["rooms"][c.k]
        self.assertEqual(before["learning"], after["learning"])
        self.assertNotIn("lessonStep", after["messages"][-1])
        self.assertIn("webSources", after["messages"][-1])
        c.send("chat", "我们只看材料。", text="不要联网，只看课件")
        self.assertNotIn("找一下 GitHub 上的示例项目", str(c.provider.requests[-1]["messages"]))
        self.assertNotIn("web_search_exa", str(c.provider.requests[-1].get("tools")))
        self.assertNotIn("'search'", str(c.provider.requests[-1].get("tools")))
        read.assert_called_once()

    @patch("research._read", side_effect=TimeoutError("raw diagnostic"))
    def test_unavailable_index_reaches_the_agent_without_fake_sources(self, read):
        c = self.case
        c.provider.extend(tool("web_search_exa", query="example"), "搜索超时，暂时无法确认最新动态。")
        result = c.api.desk("chat", dict(k="home", text="联网检索 example 动态"))
        item = result["rooms"]["home"]["messages"][-1]
        self.assertEqual(item["webSources"], [])
        self.assertIn("检索超时", str(c.provider.requests[-1]["messages"]))
        self.assertNotIn("raw diagnostic", str(c.provider.requests[-1]["messages"]))
        self.assertTrue(any(r["status"]=="failed" for r in item["timeline"]))
        self.assertEqual(read.call_count, 2)
        available = [t["function"]["name"] for t in c.provider.requests[-1]["tools"]]
        self.assertNotIn("web_search_exa", available)
        self.assertIn("search_papers", available)
        self.assertFalse(c.provider.errors or c.provider.moves)
