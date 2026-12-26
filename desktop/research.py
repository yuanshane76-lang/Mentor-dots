"""Public, read-only discovery. Every result number belongs to one chat turn."""
import http.client
import json
import re
import threading
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree

from task_tools import TaskTools, ToolUnavailable, ValidationError


def may_search(text):
    """Exclude private/local requests even from optional model-initiated handoff."""
    if re.search(r"(?:不(?:要|用|必|许)?|别|禁止|无需).{0,4}(?:联网|上网|网搜|搜索|检索|外发)|"
                 r"只(?:用|看|根据|查)(?:我的|这份|本地)?(?:课件|材料|原文)|\b(?:offline|no web|do not browse|don't search)\b", text, re.I):
        return False
    if re.search(r"联网|上网|全网|网上(?:查|搜|找|有)|网搜|\b(?:search the web|web search)\b", text, re.I):
        return True
    return not re.search(r"课表|考试时间|学习(?:进度|记录|安排|计划|画像)|我(?:的|今天|明天|刚刚)|"
                         r"课件|复测|待办|作业|作答记录|聊天记录|本地|上次|这页|这门课", text)


def public_lookup(text, previous=False):
    """Fast path for explicit lookups. An ordinary turn can also select the search Skill."""
    if not may_search(text):
        return False
    return bool(re.search(
        r"联网(?:检索|查|看看|找)|上网查|网搜|搜一下|搜索|检索|搜一搜|查一下|找一下|查一查|找一找|帮我(?:搜|查|找)|"
        r"(?:找|查|推荐|搜|新的?).{0,15}(?:论文|文献|资料|项目|仓库|报道|文章|链接|资源)|"
        r"最新|(?:最近|今天|近日|昨天|刚刚).{0,20}(?:发|说|更|动态|消息|新闻)|发了什么|"
        r"官网|开源项目|原帖|推文|\b(?:github|arxiv|latest|news|look up)\b", text, re.I)
        or previous and re.search(r"^(?:继续|再查|还有呢|来源|他[的呢]|她[的呢]|原文|那.{1,16}呢|"
                                   r"(?:我说的是|我指的是|是).{0,40}(?:那位|博主|作者|@[a-zA-Z0-9_]+)[。！!？?]?$)", text))


LABELS = {"web_search_exa": "搜索网页", "web_fetch_exa": "阅读来源",
          "search_papers": "检索论文", "search_github": "检索 GitHub"}
_DESCRIPTIONS = {
    "web_search_exa": "搜索公开网页、新闻、人物和社交平台的公开索引。query 只含公开关键词。",
    "web_fetch_exa": "按本轮结果编号 source 阅读一个网页正文，核对具体日期、上下文和出处。",
    "search_papers": "在 arXiv 检索论文摘要，优先用英文标题或术语。查最新论文时设 recent=true。",
    "search_github": "查 GitHub 公开代码仓库。支持 language:、stars: 等仓库搜索条件。",
}
_EXA = "https://mcp.exa.ai/mcp"
_ARXIV_LOCK = threading.Lock()
_ARXIV_AFTER = 0


_INDEX_ERRORS = (OSError, http.client.HTTPException, ValueError, ElementTree.ParseError,
                 KeyError, TypeError, AttributeError, RecursionError)


def _diagnosis(error):
    # Never put response bodies, proxy details or exception strings into chat.
    if isinstance(error, HTTPError):
        return f"服务返回 HTTP {error.code}"
    if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
        return "检索超时"
    if isinstance(error, (URLError, OSError, http.client.HTTPException)):
        return "连接失败"
    if isinstance(error, ValidationError):
        return "服务未提供可用内容"
    return "返回格式异常"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _read(request):
    request.add_header("User-Agent", "Mentor-dots/1.0 (public research)")
    with build_opener(_NoRedirect).open(request, timeout=8) as response:
        data = response.read(512_001)
        if len(data) > 512_000:
            raise ValidationError("返回内容过长，请缩小检索范围。")
        return data.decode("utf-8")


def _exa(name, args):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
    raw = _read(Request(_EXA, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}))
    # The hosted server can return either one JSON response or streamable HTTP SSE.
    data = [line[5:].strip() for line in raw.splitlines() if line.startswith("data:") and line[5:].strip()]
    packet = next((p for p in map(json.loads, data or [raw]) if p.get("id") == 1), {})
    result = packet.get("result", {})
    if packet.get("error") or result.get("isError"):
        raise ValidationError("Exa 暂未返回可用内容，可能受限或页面不可见。")
    return "\n\n---\n\n".join(item["text"] for item in result["content"] if item.get("type") == "text")


def _web(raw):
    for block in re.split(r"\n---\s*\n(?=Title:)", raw.replace("\r\n", "\n")):
        match = re.match(r"Title:[ \t]*([^\n]*)\nURL: *(\S+)\n(.*)", block.strip(), re.S)
        if not match:
            continue
        title, url, body = match.groups()
        date = re.match(r"Published: *(\d{4}-\d\d-\d\d)", body)
        yield title, url, date[1] if date else "", body.partition("Highlights:\n")[2] or body


def _bing(query):
    params = urlencode(dict(q=query, format="rss", count=8))
    xml = _read(Request("https://www.bing.com/search?"+params))
    channel = ElementTree.fromstring(xml).find("channel")
    if channel is None:
        raise ValueError("missing RSS channel")
    for item in channel.findall("item"):
        # RSS pubDate can be the index's timestamp, not the original publication date.
        yield item.findtext("title",""), item.findtext("link",""), "", item.findtext("description","")


def _papers(query, recent):
    global _ARXIV_AFTER
    term = " ".join(query.replace('"', '').split())
    params = urlencode(dict(search_query=f'all:"{term}"' if " " in term else "all:"+term, max_results=5,
                            sortBy="submittedDate" if recent else "relevance", sortOrder="descending"))
    with _ARXIV_LOCK:
        if monotonic() < _ARXIV_AFTER:
            raise ValidationError("arXiv 请求间隔至少 3 秒，请稍后再查。")
        try:
            raw = _read(Request("https://export.arxiv.org/api/query?"+params))
        finally:
            _ARXIV_AFTER = monotonic() + 3
    for entry in ElementTree.fromstring(raw).findall("{*}entry"):
        authors = ", ".join(a.text or "" for a in entry.findall("{*}author/{*}name")[:5])
        url = entry.findtext("{*}id", "").replace("http://arxiv.org/", "https://arxiv.org/")
        if url.startswith("https://arxiv.org/abs/"):
            yield (entry.findtext("{*}title", ""), url, entry.findtext("{*}published", "")[:10],
                   authors + " — " + entry.findtext("{*}summary", ""))


def _repos(query):
    params = urlencode(dict(q=query, per_page=5))
    raw = _read(Request("https://api.github.com/search/repositories?"+params,
                        headers={"Accept": "application/vnd.github+json"}))
    for row in json.loads(raw)["items"]:
        yield (row["full_name"], row["html_url"], "",
               f'{row.get("description") or ""} · Stars {row["stargazers_count"]} · 最近推送 {row["pushed_at"]}')


def _safe_url(url):
    # Only links from the fixed index APIs. The local machine never fetches result URLs.
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        return (len(url) <= 1200 and parsed.scheme in ("http", "https") and parsed.username is None
                and parsed.port in (None, 80, 443) and not re.search(r'[\s\\<>"\x00-\x1f]', url)
                and re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z][a-z-]+", host)
                and not host.endswith((".localhost", ".internal", ".local", ".lan", ".home")))
    except ValueError:
        return False


def _public_query(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 180 or not re.search(r"\w", value) or
            re.search(r"[\x00-\x1f\\]|(?:sk-|ghp_|github_pat_|bearer |api[_-]?key[=:])\S+|"
                      r"[\w.+-]+@[\w.-]+\.\w+|\b\d{11,}\b|(?:file:|/Users/|/home/)|"
                      r"[\w-]{48,}|https?://", value, re.I)):
        raise ValidationError("请只用简短的公开关键词，不含密钥、账号隐私、本机路径或完整网址。")
    return value.strip()


class ResearchTools(TaskTools):
    name = "Mentor-dots public research"
    tool_names = frozenset(LABELS)

    def __init__(self):
        self.sources = []
        self.read_sources = set()
        self.remaining = 5
        self.index_failure = ""
        self.web_failure = ""

    def web(self, name, args):
        search = name == "web_search_exa"
        if search and self.web_failure:
            raise ToolUnavailable(self.web_failure)
        if not self.index_failure:
            try:
                raw = _exa(name, args)
                if not search:
                    return "Exa", self._body(raw)
                # Resolve the lazy parser inside the failover boundary. A 200
                # response may be empty or contain only disallowed URLs.
                rows = [row for row in _web(raw) if _safe_url(row[1])]
                if rows:
                    return "Exa", rows
            except _INDEX_ERRORS as exc:
                if search or (isinstance(exc, HTTPError) and exc.code == 429):
                    self.index_failure = _diagnosis(exc)
        if search:
            try:
                rows = list(_bing(args["query"]))
            except _INDEX_ERRORS as exc:
                first = self.index_failure or "没有可用来源"
                self.web_failure = f"Exa {first}，Bing {_diagnosis(exc)}。本轮网页检索已停止。"
                raise ToolUnavailable(self.web_failure) from None
            return "Bing" + (f"（Exa {self.index_failure}）" if self.index_failure else ""), rows
        body = _read(Request("https://r.jina.ai/"+args["urls"][0], headers={"Accept":"text/plain"}))
        return "Jina Reader", self._body(body)

    @staticmethod
    def _body(raw):
        body = raw.strip()[:4800]
        if not body or body.lower().startswith(("failed to fetch", "error:", "no content found")) or re.search(
                r"Warning: Target URL returned error|403 Forbidden|Access Denied", body[:500], re.I):
            raise ValidationError("没有可读取的正文，无法核实该页。")
        return body

    def list_tools(self):
        for_fetch = {"source": {"type": "integer", "minimum": 1}}
        tools = []
        for name, description in _DESCRIPTIONS.items():
            fetch = name == "web_fetch_exa"
            fields = for_fetch if fetch else {"query": {"type": "string", "maxLength": 180, "minLength": 1}}
            if name == "search_papers":
                fields["recent"] = {"type": "boolean"}
            tools.append(dict(name=name, title=LABELS[name], description=description,
                              inputSchema=dict(type="object", properties=fields, additionalProperties=False,
                                               required=["source" if fetch else "query"])))
        return tools

    def call(self, name, args):
        if name not in LABELS or not self.remaining:
            raise ValidationError("本轮没有更多检索权限，请根据已有资料作答。")
        try:
            if name == "web_fetch_exa":
                n = args.get("source")
                if set(args) != {"source"} or type(n) is not int or not 1 <= n <= len(self.sources):
                    raise ValidationError("只能阅读本轮搜索结果中的有效编号。")
                self.remaining -= 1
                row = self.sources[n-1]
                if n in self.read_sources:
                    return dict(source=row, summary=f"本轮已读来源 [{n}]，请引用前文或改查其他来源。")
                via, body = self.web(name, dict(urls=[row["url"]], maxCharacters=4500))
                self.read_sources.add(n)
                return dict(source=row, text=body, summary=f"{via} · 已读取来源 [{n}]")
            query = _public_query(args.get("query"))
            allowed = {"query", "recent"} if name == "search_papers" else {"query"}
            if set(args) - allowed or type(args.get("recent", False)) is not bool:
                raise ValidationError("检索参数无效。")
            self.remaining -= 1
            if name == "search_papers":
                via, found = "arXiv", _papers(query, args.get("recent", False))
            elif name == "search_github":
                via, found = "GitHub", _repos(query)
            else:
                via, found = self.web(name, dict(query=query, numResults=5,
                    objective="Find primary, dated sources relevant to this query. For recent activity, prefer original "
                              "posts, author handles and exact timestamps over recaps."))
            result = []
            for title, url, date, excerpt in found:
                if not _safe_url(url) or any(r["url"] == url for r in result):
                    continue
                row = next((r for r in self.sources if r["url"]==url), None)
                if row is None:
                    row = dict(n=len(self.sources)+1, title=" ".join(title.split())[:160] or urlsplit(url).hostname,
                               url=url, date=date)
                    self.sources.append(row)
                result.append(dict(row, excerpt=excerpt.strip()[:1300]))
                if len(result) >= 5:
                    break
            summary = f"找到 {len(result)} 条公开来源" if result else "没有找到可核实的结果"
            return dict(results=result, summary=f"{via} · {summary}", subject=query)
        except ValidationError:
            raise
        except HTTPError as exc:
            raise ValidationError("检索服务暂时限流或拒绝请求。" if exc.code in (403,429) else "检索服务暂时不可用。") from None
        except TimeoutError:
            raise ValidationError("检索超时，暂时无法核实。") from None
        except (URLError, OSError, http.client.HTTPException, ValueError, ElementTree.ParseError, KeyError, TypeError, AttributeError):
            raise ValidationError("未能读取检索结果，请换个来源或稍后再试。") from None
