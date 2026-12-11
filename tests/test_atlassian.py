# test_atlassian.py - Atlassian MCP 연결 확인 (9단계)
"""실행: python -m pytest tests/test_atlassian.py -v   (프로젝트 폴더에서)

실제 Atlassian 에는 닿지 않는다. 이 파일이 띄우는 가짜 Atlassian(127.0.0.1 의 HTTP 서버)만 쓴다.
모든 테스트에서 ATLASSIAN_* 환경변수를 가짜 값으로 바꾸거나 지운다.

경로:  src.tools 의 도구 -> langchain-mcp-adapters -> src/mcp_server.py (stdio 자식 프로세스) -> 가짜 Atlassian

1. 검색: 결과의 제목과 링크가 가짜 서버가 준 값 그대로다.
2. 생성 2건: 링크와 티켓 번호가 가짜 서버가 준 값 그대로고, 보낸 본문에 개인정보 원문이 없다.
3. 인증 실패(401), 연결 불가, 인증 없음 -> '연동 불가', created False.
4. 스페이스 키·프로젝트 키가 없으면 서버를 띄우지 않고 '연동 불가'.
5. 승인 흐름: 승인 뒤 answer 에 실제 링크와 티켓 번호가 나온다. 한쪽만 실패하면 실패한 쪽에는 링크가 없다.
6. 토큰이 answer, trace, traces/ 파일 어디에도 없다.
"""
import base64
import json
import re
import sqlite3
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import agent, tools  # noqa: E402
from tests.test_hitl import fake_agent, pending_id, steps  # noqa: E402

FAKE_EMAIL = "tester@example.com"
FAKE_TOKEN = "FAKE-TOKEN-for-tests-0123456789abcdef"
RAW_IMEI = "356938035643809"


class FakeAtlassian(BaseHTTPRequestHandler):
    """Confluence/JIRA REST 중 이 프로젝트가 쓰는 주소만 흉내 낸다."""
    requests: list = []       # (method, path, query, body)
    fail_jira = False         # True 면 이슈 생성에 400 을 돌려준다
    taken_titles: set = set() # 이미 있는 Confluence 페이지 제목. 같은 제목으로 만들면 400 을 돌려준다

    def log_message(self, *args):  # 테스트 출력에 접근 로그를 찍지 않는다
        pass

    def _send(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle(self, method: str) -> None:
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length else None
        type(self).requests.append((method, url.path, parse_qs(url.query), body))

        expected = "Basic " + base64.b64encode(f"{FAKE_EMAIL}:{FAKE_TOKEN}".encode()).decode()
        if self.headers.get("Authorization") != expected:
            return self._send(401, {"message": "Unauthorized"})

        base = f"http://127.0.0.1:{self.server.server_port}"
        if method == "GET" and url.path == "/wiki/rest/api/search":
            return self._send(200, {"_links": {"base": base + "/wiki"}, "results": [{
                "content": {"id": "111", "title": "EMM-PUSH-002 푸시 타임아웃 분석"},
                "url": "/spaces/IT/pages/111", "excerpt": f"@@@hl@@@푸시@@@endhl@@@ 지연. 단말 {RAW_IMEI}",
                "lastModified": "2026-12-01T10:00:00.000Z"}]})
        if method == "GET" and url.path == "/wiki/api/v2/spaces":
            return self._send(200, {"results": [{"id": "9001", "key": "IT"}]})
        if method == "POST" and url.path == "/wiki/api/v2/pages":
            if body["title"] in type(self).taken_titles:
                return self._send(400, {"errors": [{"status": 400, "code": "INVALID_REQUEST_PARAMETER", "title":
                    "A page with this title already exists: A page already exists with the same TITLE in this space"}]})
            return self._send(200, {"id": "424242", "title": body["title"],
                                    "_links": {"base": base + "/wiki", "webui": "/spaces/IT/pages/424242"}})
        if method == "GET" and url.path == "/rest/api/3/issue/createmeta/KAN/issuetypes":
            return self._send(200, {"issueTypes": [
                {"id": "10005", "name": "하위 작업", "subtask": True},
                {"id": "10003", "name": "에픽", "subtask": False},
                {"id": "10001", "name": "작업", "subtask": False}]})
        if method == "POST" and url.path == "/rest/api/3/issue":
            if type(self).fail_jira:
                return self._send(400, {"errorMessages": [], "errors": {"summary": "요약을 지정해야 합니다."}})
            return self._send(201, {"id": "10100", "key": "KAN-77"})
        return self._send(404, {"message": "not found"})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


@pytest.fixture
def atlassian(tmp_path, monkeypatch):
    """가짜 Atlassian 을 띄우고 환경변수를 그쪽으로 돌린다. 체크포인터·trace 는 임시 폴더로 보낸다."""
    FakeAtlassian.requests, FakeAtlassian.fail_jira, FakeAtlassian.taken_titles = [], False, set()
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAtlassian)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    monkeypatch.setenv("ATLASSIAN_URL", base)
    monkeypatch.setenv("ATLASSIAN_EMAIL", FAKE_EMAIL)
    monkeypatch.setenv("ATLASSIAN_API_TOKEN", FAKE_TOKEN)
    monkeypatch.setenv("CONFLUENCE_SPACE_KEY", "IT")
    monkeypatch.setenv("JIRA_PROJECT_KEY", "KAN")
    monkeypatch.delenv("JIRA_ISSUE_TYPE", raising=False)

    monkeypatch.setattr(agent, "TRACE_DIR", tmp_path / "traces")
    monkeypatch.setattr(agent, "input_guard",
                        lambda text: {"guardrail_action": "none", "detected_by": "", "reason": "test"})
    conn = sqlite3.connect(tmp_path / "checkpoints.sqlite", check_same_thread=False)
    monkeypatch.setattr(agent, "graph", agent.build_graph(fake_agent(), SqliteSaver(conn)))

    yield type("Fake", (), {"base": base, "requests": FakeAtlassian.requests, "handler": FakeAtlassian})
    server.shutdown()
    server.server_close()
    conn.close()


def posts(fake, path: str) -> list:
    return [body for method, p, _, body in fake.requests if method == "POST" and p == path]


# ---------------------------------------------------------------- 도구 -> MCP -> 가짜 Atlassian
def test_mcp_server_exposes_three_tools():
    import asyncio
    from fastmcp import Client

    async def names():
        async with Client(str(tools.MCP_SERVER_PATH)) as client:
            return sorted(t.name for t in await client.list_tools())

    assert asyncio.run(names()) == ["create_confluence_page", "create_jira_issue", "search_confluence"]


def test_1_search_returns_real_results_masked(atlassian):
    out = json.loads(tools.search_confluence.invoke({"query": "푸시 타임아웃"}))
    assert out["status"] == "ok" and out["result_count"] == 1
    hit = out["results"][0]
    assert hit["title"] == "EMM-PUSH-002 푸시 타임아웃 분석"
    assert hit["url"] == f"{atlassian.base}/wiki/spaces/IT/pages/111"
    assert "@@@" not in hit["excerpt"]
    assert RAW_IMEI not in json.dumps(out) and "[MASKED:IMEI]" in hit["excerpt"]  # 검색 결과도 마스킹된다
    cql = atlassian.requests[0][2]["cql"][0]
    assert cql == 'space = "IT" AND type = page AND text ~ "푸시 타임아웃"'


def test_2_create_returns_link_and_key_from_atlassian(atlassian):
    page = json.loads(tools.create_confluence_page.invoke(
        {"title": "EMM-DB-003 분석", "body": f"## 증상\n풀 고갈 <b> & 단말 {RAW_IMEI}\n\n## 조치\n1. 풀 확인"}))
    assert page["created"] is True and page["status"] == "created"
    assert page["url"] == f"{atlassian.base}/wiki/spaces/IT/pages/424242" and page["page_id"] == "424242"

    sent = posts(atlassian, "/wiki/api/v2/pages")
    assert len(sent) == 1 and sent[0]["spaceId"] == "9001" and sent[0]["title"] == "EMM-DB-003 분석"
    storage = sent[0]["body"]["value"]
    assert storage.startswith("<h2>증상</h2><p>풀 고갈 &lt;b&gt; &amp; 단말 [MASKED:IMEI]</p>")
    assert RAW_IMEI not in storage  # 원문은 Atlassian 으로 나가지 않는다

    issue = json.loads(tools.create_jira_issue.invoke(
        {"summary": "EMM-DB-003 대응", "description": "증상\n원인", "priority": "High", "assignee": "DB 담당"}))
    assert issue["created"] is True and issue["key"] == "KAN-77"
    assert issue["url"] == f"{atlassian.base}/browse/KAN-77"

    sent = posts(atlassian, "/rest/api/3/issue")
    assert len(sent) == 1
    fields = sent[0]["fields"]
    assert fields["project"] == {"key": "KAN"} and fields["summary"] == "EMM-DB-003 대응"
    assert fields["issuetype"] == {"id": "10001"}  # 하위 작업·에픽이 아니라 '작업'
    assert fields["priority"] == {"name": "High"}
    lines = [p["content"][0]["text"] for p in fields["description"]["content"]]
    assert lines == ["증상", "원인", "담당(초안): DB 담당"]


def test_2_duplicate_title_retries_once_with_timestamp(atlassian):
    atlassian.handler.taken_titles.add("EMM-DB-003 분석")
    page = json.loads(tools.create_confluence_page.invoke({"title": "EMM-DB-003 분석", "body": "## 증상\n풀 고갈"}))
    assert page["created"] is True and page["page_id"] == "424242"
    sent = [b["title"] for b in posts(atlassian, "/wiki/api/v2/pages")]
    assert len(sent) == 2 and sent[0] == "EMM-DB-003 분석"
    assert re.fullmatch(r"EMM-DB-003 분석 \(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\)", sent[1])
    assert page["title"] == sent[1] and "MASKED" not in page["title"]   # 시각이 전화번호 등으로 오인돼 가려지지 않는다
    assert "이미 있어" in page["note"]


def test_3_auth_failure_is_unavailable(atlassian, monkeypatch):
    monkeypatch.setenv("ATLASSIAN_API_TOKEN", "WRONG-TOKEN-for-tests-0000")
    search = json.loads(tools.search_confluence.invoke({"query": "푸시"}))
    assert search["status"] == "연동 불가" and search["results"] == [] and "401" in search["reason"]
    for tool, args in ((tools.create_confluence_page, {"title": "t", "body": "b"}),
                       (tools.create_jira_issue, {"summary": "s", "description": "d"})):
        out = json.loads(tool.invoke(args))
        assert out["status"] == "연동 불가" and out["created"] is False and "401" in out["reason"]
        assert "url" not in out and "key" not in out
    assert not posts(atlassian, "/wiki/api/v2/pages") and not posts(atlassian, "/rest/api/3/issue")


def test_3_unreachable_or_missing_auth_is_unavailable(atlassian, monkeypatch):
    monkeypatch.setenv("ATLASSIAN_URL", "http://127.0.0.1:9")  # 닫힌 포트
    out = json.loads(tools.create_confluence_page.invoke({"title": "t", "body": "b"}))
    assert out["status"] == "연동 불가" and out["created"] is False and "연결하지 못했다" in out["reason"]

    monkeypatch.delenv("ATLASSIAN_API_TOKEN")
    monkeypatch.setattr(tools, "_run_mcp", lambda *a: pytest.fail("인증이 없으면 MCP 서버를 띄우지 않는다"))
    for tool, args in ((tools.search_confluence, {"query": "q"}),
                       (tools.create_confluence_page, {"title": "t", "body": "b"}),
                       (tools.create_jira_issue, {"summary": "s", "description": "d"})):
        out = json.loads(tool.invoke(args))
        assert out["status"] == "연동 불가" and out.get("created", False) is False
        assert out["reason"] == "Atlassian 인증 정보가 설정되지 않았다"


def test_4_missing_space_or_project_key_is_unavailable(atlassian, monkeypatch):
    monkeypatch.delenv("CONFLUENCE_SPACE_KEY")
    monkeypatch.delenv("JIRA_PROJECT_KEY")
    monkeypatch.setattr(tools, "_run_mcp", lambda *a: pytest.fail("키가 없으면 MCP 서버를 띄우지 않는다"))
    page = json.loads(tools.create_confluence_page.invoke({"title": "t", "body": "b"}))
    issue = json.loads(tools.create_jira_issue.invoke({"summary": "s", "description": "d"}))
    assert page["status"] == issue["status"] == "연동 불가"
    assert "CONFLUENCE_SPACE_KEY" in page["reason"] and "JIRA_PROJECT_KEY" in issue["reason"]


def test_created_without_proof_is_not_reported_as_created(atlassian, monkeypatch):
    """서버가 created 라고 해도 링크·번호가 없으면 생성됐다고 하지 않는다."""
    monkeypatch.setattr(tools, "_run_mcp", lambda *a: json.dumps({"status": "created", "created": True}))
    page = json.loads(tools.create_confluence_page.invoke({"title": "t", "body": "b"}))
    issue = json.loads(tools.create_jira_issue.invoke({"summary": "s", "description": "d"}))
    assert page["created"] is False and issue["created"] is False


# ---------------------------------------------------------------- 승인 흐름
def test_5_approval_answer_has_real_link_and_key(atlassian):
    first = agent.run_query("문서 초안이랑 티켓 같이 준비해줘")
    approval_id = pending_id(first)
    assert not posts(atlassian, "/wiki/api/v2/pages") and not posts(atlassian, "/rest/api/3/issue")  # 승인 전: 쓰기 0건

    res = agent.run_query("", approval_id=approval_id, approve=True)
    agent.QueryResponse(**res)
    assert steps(res) == ["hitl_approval", "create_confluence_page", "create_jira_issue"]
    assert res["trace"][0]["output"] == {"result": "approved", "created_anything": True}
    assert res["trace"][1]["output"]["url"] == f"{atlassian.base}/wiki/spaces/IT/pages/424242"
    assert res["trace"][2]["output"]["key"] == "KAN-77"
    assert f"생성됨 {atlassian.base}/wiki/spaces/IT/pages/424242" in res["answer"]
    assert f"생성됨 티켓 번호 KAN-77 {atlassian.base}/browse/KAN-77" in res["answer"]
    assert "연동 불가" not in res["answer"]

    again = agent.run_query("", approval_id=approval_id, approve=True)  # 같은 approval_id: 중복 생성 없음
    assert steps(again) == ["hitl_approval"] and again["trace"][0]["output"]["result"] == "already_used"
    assert len(posts(atlassian, "/wiki/api/v2/pages")) == 1 and len(posts(atlassian, "/rest/api/3/issue")) == 1

    # 토큰은 응답에도 traces/ 파일에도 없다
    files = "".join(f.read_text(encoding="utf-8") for f in agent.TRACE_DIR.glob("*.jsonl"))
    for text in (json.dumps(first), json.dumps(res), files):
        assert FAKE_TOKEN not in text and FAKE_EMAIL not in text


def test_5_partial_failure_does_not_invent_a_key(atlassian):
    atlassian.handler.fail_jira = True
    approval_id = pending_id(agent.run_query("문서 초안이랑 티켓 같이 준비해줘"))
    res = agent.run_query("", approval_id=approval_id, approve=True)
    page, issue = res["trace"][1]["output"], res["trace"][2]["output"]
    assert page["created"] is True
    assert issue["created"] is False and issue["status"] == "생성 실패" and "400" in issue["reason"]
    assert "key" not in issue and "url" not in issue
    jira_line = next(line for line in res["answer"].splitlines() if "JIRA 티켓" in line)
    assert "생성 실패" in jira_line and "생성됨" not in jira_line and "KAN-" not in jira_line and "browse" not in jira_line
