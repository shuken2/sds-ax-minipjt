# mcp_server.py - Confluence/JIRA REST API 를 감싼 로컬 MCP 서버 (fastmcp)
"""실습 day5 mcp_server.py 와 같은 방식이다. Rovo MCP 는 쓰지 않는다.

노출하는 도구 3개 (이름은 src/tools.py 의 도구와 같다):
  - search_confluence(query)                 Confluence 문서 검색 (읽기)
  - create_confluence_page(title, body)      Confluence 페이지 생성 (쓰기)
  - create_jira_issue(summary, description, priority, assignee)   JIRA 이슈 생성 (쓰기)

실행: python src/mcp_server.py
(stdio 모드로 대기한다. 단독으로 쓰는 파일이 아니라 src/tools.py 가 자식 프로세스로 띄워서 쓴다)

- 인증 정보는 환경변수로만 받는다. 이 파일은 .env 를 직접 읽지 않는다. 그래서 부모 프로세스(에이전트)가
  인증을 비우면(평가, 테스트) 이 서버도 인증 없이 뜨고, 아무것도 만들지 못한다.
- 쓰기 도구 2개는 LLM 에 연결하지 않는다. 승인 뒤 그래프의 고정 단계만 src/tools.py 를 거쳐 부른다.
- 토큰은 Authorization 헤더로만 쓰고, 결과·오류 문구에 넣지 않는다.
- 모든 도구는 JSON 문자열을 돌려준다. 인증이 없거나 실패하면 status '연동 불가'.
"""
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone

import httpx
from fastmcp import FastMCP

mcp = FastMCP("emm-atlassian")

UNAVAILABLE = "연동 불가"
AUTH_ENV = ("ATLASSIAN_URL", "ATLASSIAN_EMAIL", "ATLASSIAN_API_TOKEN")
TIMEOUT = 20.0
PREFERRED_ISSUE_TYPES = ("Task", "작업")


def _json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _unavailable(reason: str, **extra) -> str:
    return _json({"status": UNAVAILABLE, "created": False, "reason": reason, **extra})


def _failed(reason: str, **extra) -> str:
    """인증은 됐지만 요청이 거절된 경우 (예: 없는 스페이스, 잘못된 필드)."""
    return _json({"status": "생성 실패", "created": False, "reason": reason, **extra})


def _base_url() -> str:
    return os.environ.get("ATLASSIAN_URL", "").strip().rstrip("/")


def _missing(*names: str) -> str:
    """빠진 환경변수 이름 (값은 다루지 않는다)."""
    return ", ".join(n for n in names if not os.environ.get(n, "").strip())


def _client() -> httpx.Client:
    return httpx.Client(
        base_url=_base_url(),
        auth=(os.environ["ATLASSIAN_EMAIL"].strip(), os.environ["ATLASSIAN_API_TOKEN"].strip()),
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )


def _error_text(resp: httpx.Response) -> str:
    """Atlassian 이 돌려준 오류 문구를 짧게 뽑는다."""
    try:
        data = resp.json()
    except ValueError:
        return ""
    parts = []
    if isinstance(data, dict):
        parts += [str(m) for m in data.get("errorMessages") or []]
        if isinstance(data.get("errors"), dict):
            parts += [f"{k}: {v}" for k, v in data["errors"].items()]
        elif isinstance(data.get("errors"), list):
            parts += [str(e.get("title", e)) if isinstance(e, dict) else str(e) for e in data["errors"]]
        if data.get("message"):
            parts.append(str(data["message"]))
    return "; ".join(parts)[:300]


def _http_problem(resp: httpx.Response) -> tuple[bool, str]:
    """(인증 문제인가, 사유). 401·403 은 인증 실패로 본다."""
    detail = _error_text(resp)
    reason = f"HTTP {resp.status_code}" + (f" ({detail})" if detail else "")
    if resp.status_code in (401, 403):
        return True, f"Atlassian 인증 실패 또는 권한 없음: {reason}"
    return False, reason


def _connection_problem(e: Exception) -> str:
    return f"Atlassian 에 연결하지 못했다 ({type(e).__name__})"


# ---------------------------------------------------------------- Confluence
def _cql_quote(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _strip_highlight(text: str) -> str:
    """검색 발췌의 강조 표시(@@@hl@@@...@@@endhl@@@)를 지운다."""
    return re.sub(r"@@@(end)?hl@@@", "", text or "").strip()


@mcp.tool()
def search_confluence(query: str, limit: int = 5) -> str:
    """Confluence 에서 과거 장애 분석 문서를 검색한다 (읽기 전용).

    Args:
        query: 검색어 (예: '푸시 타임아웃')
        limit: 돌려줄 최대 문서 수
    """
    missing = _missing(*AUTH_ENV)
    if missing:
        return _unavailable(f"Atlassian 인증 정보가 설정되지 않았다 ({missing})", query=query, results=[])

    cql = f'type = page AND text ~ "{_cql_quote(query)}"'
    space = os.environ.get("CONFLUENCE_SPACE_KEY", "").strip()
    if space:
        cql = f'space = "{_cql_quote(space)}" AND ' + cql
    try:
        with _client() as client:
            resp = client.get("/wiki/rest/api/search", params={"cql": cql, "limit": max(1, min(limit, 10))})
    except httpx.HTTPError as e:
        return _unavailable(_connection_problem(e), query=query, results=[])
    if resp.status_code != 200:
        _, reason = _http_problem(resp)
        return _unavailable(reason, query=query, results=[])

    data = resp.json()
    wiki_base = (data.get("_links") or {}).get("base") or _base_url() + "/wiki"
    results = [
        {
            "title": (r.get("content") or {}).get("title") or r.get("title", ""),
            "url": wiki_base + r["url"] if r.get("url") else "",
            "excerpt": _strip_highlight(r.get("excerpt", ""))[:300],
            "last_modified": r.get("lastModified", ""),
        }
        for r in data.get("results", [])
    ]
    return _json({"status": "ok", "query": query, "space": space, "result_count": len(results), "results": results})


def _to_storage(body: str) -> str:
    """초안 본문(마크다운 비슷한 글)을 Confluence storage 형식(XHTML)으로 바꾼다. 제목 줄과 문단만 다룬다."""
    out = []
    for line in body.splitlines():
        text = line.strip()
        if not text:
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", text)
        if heading:
            level = len(heading.group(1))
            out.append(f"<h{level}>{html.escape(heading.group(2))}</h{level}>")
        else:
            out.append(f"<p>{html.escape(text)}</p>")
    return "".join(out) or "<p></p>"


@mcp.tool()
def create_confluence_page(title: str, body: str) -> str:
    """Confluence 스페이스에 페이지를 실제로 생성한다 (쓰기).

    Args:
        title: 문서 제목
        body: 문서 본문
    """
    missing = _missing(*AUTH_ENV)
    if missing:
        return _unavailable(f"Atlassian 인증 정보가 설정되지 않았다 ({missing})", title=title)
    space = os.environ.get("CONFLUENCE_SPACE_KEY", "").strip()
    if not space:
        return _unavailable("CONFLUENCE_SPACE_KEY 가 설정되지 않았다", title=title)

    try:
        with _client() as client:
            found = client.get("/wiki/api/v2/spaces", params={"keys": space})
            if found.status_code != 200:
                auth, reason = _http_problem(found)
                return _unavailable(reason, title=title) if auth else _failed(reason, title=title)
            spaces = found.json().get("results", [])
            if not spaces:
                return _failed(f"Confluence 스페이스 '{space}' 를 찾지 못했다", title=title)
            def post(page_title: str) -> httpx.Response:
                return client.post("/wiki/api/v2/pages", json={
                    "spaceId": spaces[0]["id"],
                    "status": "current",
                    "title": page_title,
                    "body": {"representation": "storage", "value": _to_storage(body)},
                })

            note = ""
            try:
                resp = post(title)
                if resp.status_code == 400 and "already exists" in _error_text(resp).lower():
                    # Confluence 는 한 스페이스에 같은 제목을 두 개 둘 수 없다. 제목 뒤에 시각을 붙여 한 번만 다시 시도한다
                    stamp = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S")
                    note = f"같은 제목의 페이지가 이미 있어 제목 뒤에 시각을 붙였다. 원래 제목: {title}"
                    title = f"{title} ({stamp})"
                    resp = post(title)
            except httpx.TimeoutException:
                return _failed("응답 시간 초과. 페이지가 생성됐는지는 Confluence 에서 직접 확인해야 한다", title=title)
    except httpx.HTTPError as e:
        return _unavailable(_connection_problem(e), title=title)

    if resp.status_code not in (200, 201):
        auth, reason = _http_problem(resp)
        return _unavailable(reason, title=title) if auth else _failed(reason, title=title)

    data = resp.json()
    links = data.get("_links") or {}
    page_id = str(data.get("id", ""))
    if not page_id or not links.get("webui"):
        return _failed("Confluence 응답에 페이지 ID 나 링크가 없다. 생성 여부를 Confluence 에서 확인해야 한다", title=title)
    wiki_base = links.get("base") or _base_url() + "/wiki"
    return _json({"status": "created", "created": True, "page_id": page_id,
                  "title": data.get("title", title), "space": space, "url": wiki_base + links["webui"],
                  **({"note": note} if note else {})})


# ---------------------------------------------------------------- JIRA
def _to_adf(text: str) -> dict:
    """글을 Atlassian Document Format 으로 바꾼다. 줄 하나가 문단 하나다."""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()] or ["(내용 없음)"]
    return {"type": "doc", "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": line}]} for line in lines]}


def _issue_type(client: httpx.Client, project: str) -> tuple[dict | None, str]:
    """이슈 유형을 정한다. JIRA_ISSUE_TYPE 이 있으면 그 이름을, 없으면 프로젝트에 있는 유형에서 고른다.

    돌려주는 값: (이슈 유형, ""), 정하지 못했으면 (None, 도구가 그대로 돌려줄 결과 JSON).
    """
    name = os.environ.get("JIRA_ISSUE_TYPE", "").strip()
    if name:
        return {"name": name}, ""
    resp = client.get(f"/rest/api/3/issue/createmeta/{project}/issuetypes")
    if resp.status_code != 200:
        auth, reason = _http_problem(resp)
        return None, (_unavailable if auth else _failed)(reason)
    data = resp.json()
    types = [t for t in data.get("issueTypes") or data.get("values") or [] if not t.get("subtask")]
    if not types:
        return None, _failed(f"JIRA 프로젝트 '{project}' 에서 만들 수 있는 이슈 유형을 찾지 못했다")
    chosen = next((t for t in types if t.get("name") in PREFERRED_ISSUE_TYPES), types[0])
    return {"id": chosen["id"]}, ""


@mcp.tool()
def create_jira_issue(summary: str, description: str, priority: str = "Medium", assignee: str = "") -> str:
    """JIRA 프로젝트에 이슈를 실제로 생성한다 (쓰기).

    Args:
        summary: 티켓 요약
        description: 설명
        priority: 우선순위 (Highest, High, Medium, Low)
        assignee: 담당 (역할명. 계정이 아니므로 담당자 필드가 아니라 설명에 적는다)
    """
    missing = _missing(*AUTH_ENV)
    if missing:
        return _unavailable(f"Atlassian 인증 정보가 설정되지 않았다 ({missing})", summary=summary)
    project = os.environ.get("JIRA_PROJECT_KEY", "").strip()
    if not project:
        return _unavailable("JIRA_PROJECT_KEY 가 설정되지 않았다", summary=summary)

    text = description
    if assignee.strip() and assignee.strip() != "(미지정)":
        text += f"\n담당(초안): {assignee.strip()}"
    fields = {"project": {"key": project}, "summary": summary[:250], "description": _to_adf(text)}
    if priority.strip():
        fields["priority"] = {"name": priority.strip()}

    note = ""
    try:
        with _client() as client:
            issue_type, problem = _issue_type(client, project)
            if issue_type is None:
                return problem  # 인증 문제면 '연동 불가', 아니면 '생성 실패'
            fields["issuetype"] = issue_type
            try:
                resp = client.post("/rest/api/3/issue", json={"fields": fields})
                # 400 은 만들어지지 않았다는 뜻이다. 우선순위 필드가 없는 프로젝트면 그 필드만 빼고 한 번 더 보낸다
                if resp.status_code == 400 and "priority" in fields and "priority" in resp.text.lower():
                    fields.pop("priority")
                    resp = client.post("/rest/api/3/issue", json={"fields": fields})
                    note = f"이 프로젝트는 우선순위 필드를 받지 않아 우선순위({priority}) 없이 생성했다"
            except httpx.TimeoutException:
                return _failed("응답 시간 초과. 티켓이 생성됐는지는 JIRA 에서 직접 확인해야 한다", summary=summary)
    except httpx.HTTPError as e:
        return _unavailable(_connection_problem(e), summary=summary)

    if resp.status_code not in (200, 201):
        auth, reason = _http_problem(resp)
        return _unavailable(reason, summary=summary) if auth else _failed(reason, summary=summary)

    key = resp.json().get("key", "")
    if not key:
        return _failed("JIRA 응답에 티켓 번호가 없다. 생성 여부를 JIRA 에서 확인해야 한다", summary=summary)
    result = {"status": "created", "created": True, "key": key, "summary": summary,
              "project": project, "url": f"{_base_url()}/browse/{key}"}
    if note:
        result["note"] = note
    return _json(result)


if __name__ == "__main__":
    mcp.run()   # stdio 모드로 실행
