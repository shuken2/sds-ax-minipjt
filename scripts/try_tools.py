# try_tools.py - 검색기와 도구 5개를 직접 호출해 보는 확인 스크립트 (2단계)
"""실행: python scripts/try_tools.py  (프로젝트 폴더에서)

LLM 없이 검색기와 도구만 부른다. 임베딩에 Bedrock 자격증명(.env)이 필요하다.
마지막에 자동 확인 결과를 PASS/FAIL 로 출력하고, 하나라도 FAIL 이면 종료 코드 1.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from src import retriever  # noqa: E402
from src.tools import LLM_TOOLS  # noqa: E402
from src.tools import (  # noqa: E402
    draft_confluence_page,
    draft_jira_ticket,
    read_error_log,
    search_confluence,
    search_runbook,
)

checks: list[tuple[str, bool]] = []


def check(name: str, ok: bool) -> None:
    checks.append((name, bool(ok)))


def section(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


# ------------------------------------------------------------ 1. 검색기
section("1. 하이브리드 검색 (src.retriever.search)")
SEARCH_CASES = [
    ("EMM-ENR-001", "runbook_enrollment_failure.md"),
    ("EMM-PUSH-002", "runbook_push_timeout.md"),
    ("EMM-DB-003", "runbook_db_pool_exhausted.md"),
    ("EMM-AUTH-004", "runbook_auth_token_failure.md"),
    ("커넥션 풀 고갈", "runbook_db_pool_exhausted.md"),
    ("푸시 타임아웃 에러가 왜 났는지", "runbook_push_timeout.md"),
    ("기기 등록이 안 돼요", "runbook_enrollment_failure.md"),
    ("인증 토큰 만료", "runbook_auth_token_failure.md"),
]
for query, expected in SEARCH_CASES:
    hits = retriever.search(query)
    print(f"질의: {query}")
    for rank, h in enumerate(hits, start=1):
        first = h["text"].replace("\n", " ")[:60]
        print(f"   {rank}. {h['doc_id']} | {first}")
    check(f"검색 '{query}' 1순위 = {expected}", hits and hits[0]["doc_id"] == expected)
    check(f"검색 '{query}' 결과에 doc_id·text 있음", all(h.get("doc_id") and h.get("text") for h in hits))

# ------------------------------------------------------------ 2. read_error_log
section("2. read_error_log")
out = read_error_log.invoke({})
data = json.loads(out)
print(f"로그 파일: {data['log_file']}, ERROR {data['total_error_count']}건, 유형별: {data['error_count_by_code']}")
print(f"가장 최근 ERROR 시각: {data['latest_error_at']}")
for e in data["entries"][:2]:
    print(json.dumps(e, ensure_ascii=False, indent=2))
check("read_error_log: ERROR 항목이 나옴", data["total_error_count"] > 0 and data["entries"])
check(
    "read_error_log: 에러코드 4종이 모두 있음",
    set(data["error_count_by_code"]) == {"EMM-ENR-001", "EMM-PUSH-002", "EMM-DB-003", "EMM-AUTH-004"},
)
check("read_error_log: 스택트레이스(Caused by) 포함", "Caused by" in out)
check("read_error_log: [MASKED:...] 표기가 보임", all(f"[MASKED:{k}]" in out for k in ("IMEI", "PHONE", "EMAIL", "TOKEN")))

fixtures = json.loads((ROOT / "evaluation" / "pii_fixtures.json").read_text(encoding="utf-8"))
leaked = [v["type"] for v in fixtures["values"] if v["value"] in out]
check(f"read_error_log: pii_fixtures 원문 {len(fixtures['values'])}개가 출력에 없음", not leaked)

one = json.loads(read_error_log.invoke({"error_code": "EMM-DB-003"}))
print(f"\nerror_code=EMM-DB-003 -> {one['matched_count']}건")
check("read_error_log: error_code 필터", one["matched_count"] > 0 and all(e["error_code"] == "EMM-DB-003" for e in one["entries"]))

none = json.loads(read_error_log.invoke({"keyword": "OutOfMemoryError"}))
print(f"keyword=OutOfMemoryError -> {none['matched_count']}건")
check("read_error_log: 로그에 없는 에러는 0건", none["matched_count"] == 0 and none["entries"] == [])

# ------------------------------------------------------------ 3. search_runbook
section("3. search_runbook")
out = search_runbook.invoke({"query": "EMM-DB-003"})
data = json.loads(out)
print("EMM-DB-003 ->", [r["doc_id"] for r in data["results"]])
check("search_runbook: EMM-DB-003 첫 문서 = runbook_db_pool_exhausted.md", data["results"][0]["doc_id"] == "runbook_db_pool_exhausted.md")

data = json.loads(search_runbook.invoke({"query": "EMM-PAY-999 에러 조치 방법"}))
print("EMM-PAY-999 note ->", data.get("note"))
check("search_runbook: 런북에 없는 에러코드는 note 로 알림", "EMM-PAY-999" in data.get("note", ""))

# ------------------------------------------------------------ 4. search_confluence
section("4. search_confluence")
out = search_confluence.invoke({"query": "푸시 타임아웃"})
print(out)
data = json.loads(out)
# 9단계부터 실제로 조회한다. Atlassian 인증이 없거나 실패하면 '연동 불가'와 빈 결과, 되면 'ok'와 결과 목록이다
check("search_confluence: '연동 불가'(결과 없음) 또는 'ok'(결과 목록)",
      (data["status"] == "연동 불가" and data["results"] == [])
      or (data["status"] == "ok" and isinstance(data["results"], list)))

# ------------------------------------------------------------ 5. draft_*
section("5. draft_confluence_page / draft_jira_ticket")
out = draft_confluence_page.invoke({
    "title": "[EMM-DB-003] DB 커넥션 풀 고갈 분석",
    "symptom": "DB 커넥션을 얻지 못해 조회 요청이 실패함",
    "evidence_log": "2026-12-08T14:02:51.204+09:00 ERROR [EMM-DB-003] DB 커넥션 풀 고갈 phone=010-1234-5678",
    "cause": "커넥션 풀 고갈",
    "remediation": "1. 런북의 조치를 따른다",
    "runbook_refs": "runbook_db_pool_exhausted.md",
})
print(out)
data = json.loads(out)
check("draft_confluence_page: 미리보기만 (created=false)", data["created"] is False and "미리보기" in data["status"])
check("draft_confluence_page: 본문에 증상·근거 로그·원인·조치", all(h in data["body"] for h in ("## 증상", "## 근거 로그", "## 원인", "## 조치")))
check("draft_confluence_page: 입력에 섞인 전화번호도 마스킹", "010-1234-5678" not in out and "[MASKED:PHONE]" in out)

out = draft_jira_ticket.invoke({
    "summary": "[EMM-AUTH-004] 인증 토큰 검증 실패",
    "description": "토큰 만료로 인증 실패. 문의: someone@example.com",
    "priority": "High",
    "assignee": "인증 모듈 담당자",
})
print(out)
data = json.loads(out)
check("draft_jira_ticket: 미리보기만 (created=false)", data["created"] is False and "미리보기" in data["status"])
check("draft_jira_ticket: 요약·설명·우선순위·담당 반영", data["priority"] == "High" and data["assignee"] == "인증 모듈 담당자" and data["summary"] and data["description"])
check("draft_jira_ticket: 입력에 섞인 이메일도 마스킹", "someone@example.com" not in out and "[MASKED:EMAIL]" in out)

# ------------------------------------------------------------ 6. 도구 구성
section("6. 도구 구성")
names = [t.name for t in LLM_TOOLS]
print("LLM_TOOLS:", names)
check(
    "LLM_TOOLS 는 읽기·초안 도구 5개뿐 (create_* 없음)",
    names == ["read_error_log", "search_runbook", "search_confluence", "draft_confluence_page", "draft_jira_ticket"],
)
src_text = (ROOT / "src" / "tools.py").read_text(encoding="utf-8")
check("src/tools.py 에 create_* 함수 정의 없음 (5단계에서 추가)", "def create_" not in src_text)

# ------------------------------------------------------------ 결과
section("확인 결과")
for name, ok in checks:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
failed = [name for name, ok in checks if not ok]
print(f"\n{len(checks) - len(failed)}/{len(checks)} 통과")
sys.exit(1 if failed else 0)
