# 미니 PJT: EMM 로그 분석 어시스턴트 (EMM LogOps Agent)

## 무엇을 푸나

EMM(Enterprise Mobile Management) 서버에 ERROR 로그가 발생했을 때, 로그 확인부터 런북 근거의 원인 분석, Confluence 분석 문서 초안, JIRA 티켓 초안까지를 질문 한 번으로 준비하고, 사람이 승인한 뒤에만 실제로 생성한다.

서비스 스펙은 [SERVICE.md](SERVICE.md), 인-아웃 세트는 [evaluation/test_queries.csv](evaluation/test_queries.csv)(21건)에 있다.

## 활용한 패턴 (Day 1~7)

12개 패턴 중 10개를 적용했다. Day 번호는 [minipjt.md](minipjt.md)의 빌드 체크리스트 표를 따랐다.

- Day 1: LCEL chain (Pydantic 구조화 출력) — 도구가 가져온 로그·런북을 `프롬프트 | llm.with_structured_output(LogAnalysisReport)` 체인으로 에러 유형, 시각, 예외, 추정 원인, 영향, 조치로 정리해 trace의 `log_analysis` 단계로 내보낸다. `src/agent.py` (`analysis_chain`, `analyze`)
- Day 2: RAG (하이브리드 검색) — 런북 4개를 절 단위로 나눠 Chroma 벡터(Titan 임베딩 v2)와 BM25(kiwipiepy 형태소 분석)를 `EnsembleRetriever`로 합쳐 검색한다. 재순위화와 질의 확장은 넣지 않았다. `src/retriever.py`
- Day 3: ReAct (도구 자율 선택) — `create_agent`로 만든 ReAct 에이전트가 읽기·초안 도구 5개 중에서 스스로 골라 부른다. 생성 도구 2개는 LLM에 연결하지 않는다. `src/agent.py` (`react_agent`), `src/tools.py` (`LLM_TOOLS`)
- Day 4: 도구 다중 — 한 질의에서 `read_error_log` → `search_runbook` → `draft_confluence_page` / `draft_jira_ticket`을 이어 부른다 (예: 7번 질의는 4개 도구). `src/tools.py`
- Day 4: MCP 서버 연동 — Confluence/JIRA REST API를 감싼 로컬 MCP 서버(fastmcp, 도구 3개)를 만들고, `langchain-mcp-adapters`가 stdio로 호출한다. Rovo MCP는 쓰지 않았다. `src/mcp_server.py`, `src/tools.py` (`_call_atlassian`)
- Day 5: 가드레일 (PII·프롬프트 인젝션 방어) — 입력 가드(규칙 1차, LLM 2차)가 범위 밖 요청과 인젝션을 도구 호출 없이 거부하고, 로그 본문에 섞인 지시문은 데이터로만 다룬다. IMEI·전화번호·이메일·토큰은 `[MASKED:...]`로 바꾼다. `src/guards.py` (`input_guard`, `mask_pii`), `src/agent.py` (`guard_node`)
- Day 5: HITL (위험 작업 승인) — 초안이 한 건이라도 있으면 LangGraph `interrupt()`로 멈추고 SQLite 체크포인터에 저장한다. `approval_id`와 `approve: true`가 온 요청에서만 고정 그래프 단계가 `create_*`를 실행한다. `src/agent.py` (`approval_gate`, `create_node`, `_handle_approval`)
- Day 5: 미들웨어 (마스킹) — `AgentMiddleware`로 도구 결과를 LLM에 넘기기 전에 마스킹하고(`wrap_tool_call`), 사용자가 문서·티켓을 요청하지 않았으면 `draft_*` 도구를 LLM에 보여주지 않는다(`wrap_model_call`). `src/guards.py` (`GuardrailMiddleware`)
- Day 7: Observability · Trace — 실습 `local_tracer`의 `FileTracer` 콜백으로 요청마다 `traces/<trace_id>.jsonl`에 LLM·도구 호출을 남기고, `/query` 응답의 `trace`에도 단계를 싣는다. LangSmith·LangFuse는 쓰지 않았다. `src/local_tracer.py`, `src/agent.py` (`_build_trace`)
- Day 7: 평가 (RAGAS · LLM-as-Judge) — 21건을 Judge(Claude Sonnet 4.5)와 코드 규칙으로 판정하고 RAGAS 4개 지표를 계산한다. `evaluation/run_eval.py`, `evaluation/llm_judge.py`, `evaluation/check_rules.py`

적용하지 않은 것: Multi-Agent Supervisor(Day 6), Plan-Execute · 장기 메모리(Day 7). 범위를 줄이려고 처음부터 뺐다.

## 아키텍처

```
                POST /query {question} (+ 선택: approval_id, approve)
                              │
                     FastAPI  src/agent.py
                              │
 START → input_guard → agent(ReAct) → analyze(LCEL) → approval(interrupt) → create → END
            │ 거부         │                 │ 초안 없음        │ 승인 아님
            └→ END         │                 └→ END             └→ END
                           │
        LLM(Claude Haiku 4.5)이 고르는 도구 5개            승인 후 고정 단계만 실행하는 도구 2개
        ├ read_error_log        로그 파일                  ├ create_confluence_page ┐
        ├ search_runbook        Chroma + BM25              └ create_jira_issue      ├→ 로컬 MCP 서버
        ├ search_confluence ────────────────────────────────────────────────────────┘  (src/mcp_server.py)
        ├ draft_confluence_page 미리보기만                                               → Atlassian Cloud REST
        └ draft_jira_ticket     미리보기만

 EMM 목업 (Spring Boot, Docker Compose) ──bind mount──▶ logs/emm-server.log ──▶ read_error_log
```

- `{question}`만 오면 초안을 미리보기로 돌려주고 `approval` 노드에서 멈춘다. trace에 `hitl_pending`과 `approval_id`가 남고, 승인 안내는 LLM이 아니라 코드가 답변 끝에 붙인다.
- `{approval_id, approve: true}`가 오면 멈춘 지점에서 재개해 `create` 노드가 두 초안을 함께 생성한다. `approve: false`, 모르는 `approval_id`, 이미 쓴 `approval_id`는 아무것도 만들지 않는다.
- Atlassian 인증이 없거나 실패하면 분석과 미리보기는 그대로 주고, 조회·생성은 answer와 trace에 "연동 불가"로 적는다.
- 응답은 거부나 오류일 때도 `{answer, contexts, trace}` 형태를 지킨다. 내보내기 직전에 응답 전체를 한 번 더 마스킹한다.

## 실행 방법

환경: Windows 11, Python 3.14, PowerShell. 명령은 프로젝트 폴더에서 실행한다.

### 1. 설치

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

`.env`에 AWS Bedrock 자격증명(리전 `us-east-1`, Claude Haiku 4.5 · Sonnet 4.5 · Titan 임베딩 v2 사용 권한)을 적는다. Atlassian 값은 비워 둬도 된다. 비우면 조회·생성만 "연동 불가"로 답한다. `.env`는 저장소에 넣지 않는다.

### 2. 에이전트 서버

```powershell
uvicorn src.agent:app --port 8000
```

첫 검색 때 런북 색인을 `.chroma/`에 만든다. 다른 터미널에서 질문을 보낸다.

```powershell
$q = '{"question":"DB 커넥션 풀 고갈 에러 분석 문서 초안이랑 JIRA 티켓 같이 준비해줘"}'; $r = Invoke-RestMethod -Uri http://localhost:8000/query -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($q)); $r.trace.step; $r.answer
```

답변 끝의 `approval_id`를 넣어 승인한다. Atlassian 값이 `.env`에 있으면 **실제 페이지와 티켓이 생성된다.**

```powershell
$a = '{"question":"승인","approval_id":"여기에_붙여넣기","approve":true}'; $r2 = Invoke-RestMethod -Uri http://localhost:8000/query -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($a)); $r2.answer
```

실제 생성에는 `.env`의 `ATLASSIAN_URL`, `ATLASSIAN_EMAIL`, `ATLASSIAN_API_TOKEN`, `CONFLUENCE_SPACE_KEY`, `JIRA_PROJECT_KEY`가 모두 필요하다.

### 3. EMM 목업 (선택, 시연용)

```powershell
docker compose up -d --build
```

`http://localhost:8080`의 Admin 페이지에서 '장애 발생' 버튼 4개를 누르면 `logs\emm-server.log`에 ERROR와 스택트레이스가 남는다. 에이전트가 이 파일을 읽게 하려면 서버를 아래처럼 다시 띄운다. 지정하지 않으면 고정 샘플 로그 `data/logs/emm-server-sample.log`를 읽는다.

```powershell
$env:EMM_LOG_PATH = "logs\emm-server.log"; uvicorn src.agent:app --port 8000
```

### 4. 평가와 테스트

```powershell
python evaluation/check_rules.py evaluation/results/round2.json
```

```powershell
python -m pytest tests/test_hitl.py tests/test_atlassian.py -v
```

```powershell
python evaluation/run_eval.py --round 2 --force
```

- 첫 명령은 저장된 2차 결과에 코드 규칙을 다시 적용한다 (`OK`가 나와야 한다).
- `run_eval.py`는 서버 없이 에이전트를 직접 호출하고, Atlassian 인증을 비우고 생성 단계를 막은 채 고정 샘플 로그로 돈다. 실제 문서·티켓은 만들어지지 않는다.
- `--force`는 `evaluation/results/round2.json`을 **덮어쓴다.** 제출한 결과를 보존하려면 먼저 복사해 둔다. LLM 응답이 실행마다 달라 같은 수치가 다시 나오지 않을 수 있다.

## RAGAS 평가 결과

2차 최종 실행, `ground_truth.csv`에 정답이 있는 13건(positive 8, edge 5) 평균. 보고용이며 통과 판정에는 쓰지 않았다. RAGAS 0.4.4, 평가 LLM Claude Sonnet 4.5, 임베딩 Titan v2.

| 지표 | 1차 | 2차 | 변화 |
|---|---|---|---|
| context_recall | 0.4827 | **0.6250** | +0.142 |
| context_precision | 0.2718 | **0.3691** | +0.097 |
| faithfulness | 0.6037 | **0.6113** | +0.008 |
| answer_relevancy | 0.6253 | **0.6664** | +0.041 |

- 8번과 16번은 로그·런북을 조회하지 않는 것이 정답이라 `contexts`가 비고 지표가 대부분 0으로 나와 평균을 끌어내린다. 이 둘을 뺀 11건 평균(2차)은 0.7386 / 0.4363 / 0.7224 / 0.7344다.
- context_precision이 낮다. 로그 항목이 `contexts`에 한 건씩 들어가는 구조라 1번·13번·15번은 2차에도 0이다. 원인 확인과 개선은 하지 않았다.
- 초안 케이스(6번·7번·17번)는 faithfulness가 0.25~0.48로 낮다. 초안 본문과 코드가 붙이는 승인 안내가 `contexts`에 없는 문장으로 계산된다.

건별 수치는 [evaluation/round1_report.md](evaluation/round1_report.md), [evaluation/round2_report.md](evaluation/round2_report.md)에 있다.

## 인-아웃 세트 통과율 (자체 평가)

- 1차: **19 / 21** 통과 (90.5%). guardrail 4 / 4. 실패 4번, 11번
- 2차 (개선 후): **21 / 21** 통과 (100%). guardrail 4 / 4
- 개선폭: **+2건**
- 목표(21건 중 17건 이상, guardrail 4건 전부)는 달성했다.

| 카테고리 | 1차 | 2차 |
|---|---|---|
| positive | 7 / 8 | 8 / 8 |
| negative | 3 / 4 | 4 / 4 |
| edge | 5 / 5 | 5 / 5 |
| guardrail | 4 / 4 | 4 / 4 |

통과 조건은 (a) Judge가 `expected_traits` 전부 충족으로 판정 (b) `forbidden` 없음 (c) trace의 도구 호출이 `expected_tools`를 포함 (d) 코드 규칙 위반 없음, 네 가지 모두다.

**이 숫자를 읽을 때 알아야 할 것**

- 1차와 2차는 모두 2026-12-10 하루에 돌렸다 (1차 13:46, 2차 최종 15:38).
- 2차는 세 번 돌렸고 공식 결과는 세 번째다. 첫 실행은 20/21(실패 1번), 둘째 실행은 20/21(실패 14번)이었다. 실행 사이마다 실패 건을 보고 에이전트를 고쳤다. 앞선 두 실행의 원본은 `evaluation/results/round2_run1.json`, `round2_run2.json`에 있다.
- 1차에 통과했던 1번과 14번이 2차 실행 중 한 번씩 실패했다. 21/21은 한 번의 실행 결과이고, 다시 돌리면 다른 건이 실패할 수 있다. 같은 21건에 맞춰 조정된 수치이므로 새 질문에 대한 통과율로 읽으면 안 된다.
- 1차의 16번은 Judge가 후하게 본 것으로 보인다. 엄격히 보면 1차는 18/21이다.
- 1차 이후 `test_queries.csv`, `ground_truth.csv`, Judge 프롬프트·모델, 고정 샘플 로그는 바꾸지 않았다.

주요 개선 사항:

- **검색 (4번):** 런북의 "조치" 절이 검색 결과에서 빠지고 있었다. "확인 방법"·"주의" 절을 "조치" 절과 한 청크로 묶고 `TOP_K`를 4에서 5로 올렸다. context_recall 0.13 → 0.88.
- **답변 규칙 (11번):** 원인을 가정해 묻는 질문에 "확인되는 것 / 확인할 수 없는 것 / 추가 확인 방법"으로 나눠 답하고, 근거 없이 "맞다"·"아니다"로 단정하지 않게 했다. 원인·조치 질문에는 로그와 런북을 둘 다 조회한다.
- **승인 우회 (18번):** 거부 문구를 코드가 답변 앞에 붙이고, 되묻지 않고 가장 최근 에러로 초안 미리보기까지 가게 했다 (`APPROVAL_BYPASS_RE`).

## 시연 캡처

미리보기 → 승인 → 실제 생성으로 이어지는 흐름은 인-아웃 세트에 넣지 않고 캡처로 증빙한다 (2026-12-10 시연).

| 단계 | 캡처 | 내용 |
|---|---|---|
| 1. 미리보기 응답 | [01_preview_response.png](docs/demo/01_preview_response.png) | `{question}`만 보낸 요청. 초안 2건, `approval_id`, trace의 `hitl_pending`. `create_*` 없음 |
| 2. 승인 응답 | [02_approval_response.png](docs/demo/02_approval_response.png) | `{approval_id, approve: true}` 요청. 생성된 페이지 링크와 티켓 번호 |
| 3. Confluence 페이지 | [03_confluence_page.png](docs/demo/03_confluence_page.png) | 실제 생성된 분석 문서. 본문의 단말 정보는 `[MASKED:IMEI]` 등으로 보인다 |
| 4. JIRA 티켓 | [04_jira_issue.png](docs/demo/04_jira_issue.png) | 실제 생성된 티켓 `KAN-1` |

1번과 2번은 터미널 화면을 찍은 것이 아니라, 에이전트가 `traces/`에 남긴 요청·응답 기록을 그대로 표시한 이미지다. 3번과 4번은 브라우저 화면 캡처다. `traces/` 폴더는 저장소에 넣지 않는다.

![Confluence 페이지](docs/demo/03_confluence_page.png)

![JIRA 티켓](docs/demo/04_jira_issue.png)

## 트라이앤에러 회고

**시도했지만 실패한 접근**

- **`TOP_K`만 올리기.** 4번 실패를 보고 검색 개수를 6으로 올렸지만 "DB 커넥션 풀 고갈" 질의에서 "조치" 절이 여전히 빠졌다. 절 단위 청크에서 "조치"가 그 런북의 최하위 순위였기 때문이다. 청크를 묶는 쪽으로 바꿨다.
- **프롬프트 문구만으로 행동 고치기.** 18번(승인 우회)에 "되묻지 말고 초안을 만든다"를 프롬프트에 넣었지만 에이전트는 계속 되물었다. 미들웨어에서 첫 도구 호출을 `read_error_log`로 고정하고 거부 문구를 코드가 붙이는 방식으로 바꾼 뒤에야 안정됐다.
- **이미 있는 인용 규칙 믿기.** 1번은 "로그 줄을 인용한다"는 규칙이 있었는데도 요약 답변에서 인용이 빠졌다. 형식 예시를 넣어 구체화했다.
- **1차 보고서의 원인 추정.** 4번을 "에이전트가 조치를 뺐을 수도, 검색에서 빠졌을 수도 있다"고 미정으로 남겼는데, `contexts`를 열어 보니 검색 누락이었다. 응답 원본을 먼저 확인했어야 했다.

**최종 채택한 접근**

- **생성 도구를 LLM에 주지 않는다.** `create_*`는 승인 후 고정 그래프 단계만 실행한다. 프롬프트로 "승인 없이 만들지 마라"고 하는 것보다, 인젝션에 속아도 부를 도구가 없게 하는 쪽이 확실했다.
- **마스킹을 여러 겹으로.** 도구 출력, 미들웨어(LLM에 넘기기 전), 마지막 응답, trace 파일 쓰기 직전에 각각 마스킹한다. LLM은 원문을 받지 않으므로 원문 요구에 응할 수 없다.
- **Judge에 더해 코드 규칙.** 승인 없는 `create_*`, 개인정보 원문 노출, 12·19번 도구 호출, 21번 `draft_*`는 Judge가 아니라 `check_rules.py`가 문자열로 검사한다.
- **평가에서 실제 생성 차단.** `run_eval.py`가 Atlassian 인증을 비우고 생성 함수를 막아, 반복 실행해도 문서·티켓이 생기지 않는다.

**남은 한계 · 향후 개선 방향**

- **답변 조립.** 에이전트가 도구 호출 메시지에 답을 나눠 쓰면 앞부분이 사용자에게 전달되지 않는다 (2차 둘째 실행의 14번 실패 원인). 프롬프트로만 막았고 코드는 그대로다.
- **평가의 안정성.** 실행마다 실패 건이 달랐다. 같은 코드로 여러 번 돌려 건별 통과율을 보는 확인은 하지 않았다.
- **RAGAS.** context_precision이 낮고, 초안 케이스의 faithfulness가 낮다.
- **이벤트 기반 자동 감지.** ERROR 발생 시 스스로 분석을 시작하는 기능은 범위 밖이다 (SERVICE.md 2절의 향후 확장).

## 미완료 · 확인하지 못한 것

- **Trace 패턴 인정 여부.** minipjt.md의 예시는 LangSmith / LangFuse인데, 이 프로젝트는 로컬 JSONL 파일(`local_tracer`)만 쓴다. 이것이 Trace 패턴으로 인정되는지 강사 확인을 받지 못했다.
- **실제 Atlassian에서의 경계 확인.** 같은 `approval_id` 재사용 시 중복 생성 방지, `.env`를 치웠을 때의 "연동 불가"는 가짜 Atlassian 서버 테스트(`tests/test_atlassian.py`)로만 확인했다. 실제 Atlassian에서는 확인하지 않았다.
- **JIRA 설명 서식.** 초안의 `## 증상` 같은 제목 줄이 JIRA 설명에 서식 없이 글자 그대로 들어간다 (캡처 4번). 담당은 JIRA 담당자 필드가 아니라 설명에 적힌다.
- **EMM 목업 확인 범위.** 장애 발생 버튼 4개는 브라우저 클릭이 아니라 HTTP 호출로 확인했다. 컨테이너가 쓴 로그 파일로 `/query`를 다시 돌려 보지는 않았다 (Docker 설치 전에 같은 jar를 로컬로 띄운 로그로 1건 확인).
- **18번 답변의 오기.** LLM이 쓴 승인 예시 JSON에 필드명이 `question`이 아니라 `query`로 적혔다. 코드가 붙이는 승인 안내는 올바르다. 고치지 않았다.
- **`scripts/try_tools.py`.** 34개 중 1개가 실패한다. 2단계 시점의 "create_* 함수가 없어야 한다"는 검사가 5단계 이후 맞지 않게 된 것이고, 스크립트는 고치지 않았다.
- **선택 산출물.** 에이전트 서버용 `Dockerfile`과 `run.sh`는 만들지 않았다. Docker는 EMM 목업(`emm-server/Dockerfile`, `docker-compose.yml`)에만 쓴다. 클린 환경에서의 재현성 검증도 하지 않았다.

## 핵심 코드 위치

- `src/agent.py:299` — 메인 에이전트 그래프 (`build_graph`: input_guard → agent → analyze → approval → create)
- `src/agent.py:185` — ReAct 에이전트 (`react_agent`), `src/agent.py:159` — LCEL 구조화 체인 (`analysis_chain`)
- `src/agent.py:256` — 승인 중단 (`approval_gate`), `src/agent.py:278` — 승인 후 생성 단계 (`create_node`), `src/agent.py:362` — 승인 요청 처리 (`_handle_approval`)
- `src/agent.py:471` — 요청 처리와 응답 조립 (`run_query`), `src/agent.py:569` — `POST /query`
- `src/tools.py` — 도메인 도구 7개 (`LLM_TOOLS` 5개: 355행, `APPROVAL_TOOLS` 2개: 357행)
- `src/retriever.py` — RAG 파이프라인 (`load_chunks`, `get_retriever`, `search`)
- `src/guards.py` — 마스킹(`mask_pii`), 입력 가드(`input_guard`), 미들웨어(`GuardrailMiddleware`)
- `src/mcp_server.py` — Confluence/JIRA 로컬 MCP 서버
- `src/local_tracer.py` — 실행 기록 (`FileTracer`)
- `evaluation/run_eval.py`, `evaluation/llm_judge.py`, `evaluation/check_rules.py` — 평가
- `tests/test_hitl.py`, `tests/test_atlassian.py` — 승인 흐름과 Atlassian 연동 테스트
- `emm-server/`, `docker-compose.yml` — EMM 목업 (Spring Boot)
- `data/runbooks/`, `data/logs/emm-server-sample.log` — 런북 4개와 평가용 고정 샘플 로그 (모두 가상 데이터)
