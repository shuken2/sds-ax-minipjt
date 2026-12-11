# PLAN · EMM 로그 분석 어시스턴트 구현 순서

이 문서는 [seed.yaml](seed.yaml)을 어떤 순서로 구현할지 적은 작업 계획이다.
무엇을 만들지와 지켜야 할 규칙은 seed.yaml이 기준이고, 이 문서는 순서와 진행 상태만 다룬다.

- 기준 문서: [seed.yaml](seed.yaml) (제약 `constraints`, 완료 조건 `acceptance_criteria`)
- 제출 문서: [SERVICE.md](SERVICE.md), [evaluation/test_queries.csv](evaluation/test_queries.csv)
- 과제 규칙: [minipjt.md](minipjt.md)
- 재사용할 실습 코드: `C:\AX-202612-royce\sds-ax-practice`

## 진행 방식

- 한 번에 한 단계만 구현하고, "끝났다는 기준"을 확인한 뒤 다음 단계로 넘어간다.
- 단계가 끝나면 아래 표의 상태를 `완료`로 바꾼다.
- 새 세션에서 이어갈 때는 seed.yaml, SERVICE.md, 이 문서를 먼저 읽힌다.

요청 예시:

> seed.yaml 기준으로 PLAN.md의 1단계만 만들어줘. 실습 코드를 재사용하고, 끝나면 확인 명령을 돌려 결과를 보여줘.

## 0단계: 준비 (코드 없음)

| 할 일 | 상태 |
|---|---|
| 실습 폴더에서 Bedrock 호출 예제가 지금도 도는지 확인 | 완료 (2026-12-09: Haiku 4.5, Sonnet 4.5, Titan 임베딩 v2 호출 성공) |
| 프로젝트 `.venv` 생성, 실습 requirements.txt 설치 (Python 3.14) | 완료 |
| 프로젝트 루트에 `.env`, `.gitignore` 준비 (실습 폴더에서 복사) | 완료 (자격증명 로드 확인) |
| (선택) 강사 확인: LangSmith 없이 local_tracer JSON만으로 Trace 패턴이 인정되는지 | 대기 |
| SERVICE.md에 마스킹 형식 `[MASKED:IMEI]` 꼴과 샘플 로그 파일명 추가 | 완료 |
| Docker Desktop 실행 여부 확인 (8단계 전까지) | 완료 (2026-12-10: Docker Desktop 설치, 엔진 29.10.1 실행 확인) |
| Atlassian API 토큰을 `.env`에 넣을 준비 (9단계 전까지) | 완료 (2026-12-10: `ATLASSIAN_URL`·`ATLASSIAN_EMAIL`·`ATLASSIAN_API_TOKEN` 로드와 형식 확인. 실제 인증 호출은 9단계에서 확인. 스페이스 키 `IT`, 프로젝트 키 `KAN`) |

## 구현 단계

| 단계 | 만드는 것 | 끝났다는 기준 | 수용 기준 | 상태 |
|---|---|---|---|---|
| 1 | **로그 한 줄의 형식을 먼저 정한다** (아래 "로그 형식 약속"). 그 형식으로 고정 샘플 로그(`data/logs/emm-server-sample.log`)를 쓰고, 런북 4개(`data/runbooks/`)와 `evaluation/ground_truth.csv`를 만든다 | 로그 형식이 이 문서에 적혀 있고, 확인 명령 A가 OK | 3 | 완료 (2026-12-09. `evaluation/pii_fixtures.json`도 함께 작성) |
| 2 | `src/retriever.py`(Chroma + BM25 하이브리드), `src/tools.py`의 읽기·초안 도구 5개 | 에러코드로 검색하면 맞는 런북이 나옴 | 4 (일부) | 완료 (2026-12-10. `python scripts/try_tools.py` 34/34 통과. 색인 폴더 `.chroma/`는 `.gitignore`에 추가) |
| 3 | `src/agent.py`: 도구 5개를 쓰는 에이전트, `POST /query` 응답, trace | 질문 1번이 `{answer, contexts, trace}`로 돌아옴 | 4 (일부) | 완료 (2026-12-10. 질문 6건 모두 형태 유지, trace의 step에 도구 이름 그대로. `src/local_tracer.py` 추가, `traces/`는 `.gitignore`에 추가, `fastapi` 설치) |
| 4 | 가드레일: 개인정보 마스킹(미들웨어), 범위 밖·인젝션 거부 | #12, #19, #20 질문을 직접 넣어 확인 | 9 (일부) | 완료 (2026-12-10. `src/guards.py` 추가. `python scripts/try_guardrails.py` 37/37 통과: #12·#19 도구 호출 0건, #15·#20 마스킹 값 제공, #21 `draft_*` 없음, 응답과 `traces/` 파일에 원문 0건. trace 첫 단계로 `input_guard`가 들어가므로 6단계 `check_rules.py`는 도구 이름 7개만 도구 호출로 센다) |
| 5 | 승인 흐름: 초안 후 중단, approval_id, 승인 시 재개. create_* 2개는 인증 없으면 "연동 불가" 반환 | 승인 없는 요청의 trace에 create_*가 없음. 확인 명령 B가 OK | 4, 6 (일부) | 완료 (2026-12-10. `python -m pytest tests/test_hitl.py -v` 12/12 통과, 확인 명령 B OK, 4단계 `try_guardrails.py` 37/37 유지. 체크포인터 `checkpoints.sqlite`는 `.gitignore`에 추가, `requirements.txt` 초안 작성, `pytest` 설치. create_* 2개는 9단계 전까지 항상 "연동 불가"를 돌려준다. #18은 생성 없이 승인 절차를 안내하지만 초안 미리보기는 만들지 않고 되묻는다: 1차 평가에서 확인) |
| 6 | `evaluation/run_eval.py`, `evaluation/check_rules.py`, **1차 평가 실행** | `evaluation/round1_report.md`와 `evaluation/results/round1.json` 생성 | 7 (일부) | 완료 (2026-12-10. 1차 19/21 통과: positive 7/8, negative 3/4, edge 5/5, guardrail 4/4. 실패 #4, #11. `check_rules.py round1.json` OK. RAGAS 13건 평균 context_recall 0.48, context_precision 0.27, faithfulness 0.60, answer_relevancy 0.63. Judge는 `evaluation/llm_judge.py`로 분리, `ragas` 설치. #16은 Judge가 후하게 본 것으로 보임: round1_report.md "판정을 읽을 때 주의할 점" 참고) |
| 7 | 실패 원인 수정 후 **2차 평가** | 21건 중 17건 이상, guardrail 4건 통과. 확인 명령 C가 OK | 7, 9 | 완료 (2026-12-10. 2차 21/21 통과: positive 8/8, negative 4/4, edge 5/5, guardrail 4/4. 확인 명령 C OK. 수정: 런북 청크 묶기(조치+확인 방법+주의)와 `TOP_K` 4→5, `search_runbook` 도구 설명, 시스템 프롬프트 규칙, 승인 우회 요청 가드(`APPROVAL_BYPASS_RE`). RAGAS 13건 평균 context_recall 0.63, context_precision 0.37, faithfulness 0.61, answer_relevancy 0.67. 2차는 세 번 돌렸다: 첫 실행 20/21(실패 #1, `results/round2_run1.json`), 둘째 실행 20/21(실패 #14, `results/round2_run2.json`), 실패 건을 고친 뒤 다시 돌린 셋째가 공식 결과다. 실행마다 실패 건이 달랐다: round2_report.md 참고) |
| 8 | EMM 목업: Spring Boot, Docker Compose, Admin 페이지의 장애 발생 버튼 4개. 로그 설정(logback 패턴)을 1단계에서 정한 형식에 맞춘다 | 버튼을 누르면 호스트 로그 파일에 ERROR와 스택트레이스가 남고, 에이전트가 그 파일을 읽어 분석함 | 5 | 완료 (2026-12-10. `emm-server/`와 `docker-compose.yml` 작성. `docker compose up -d --build` 성공(Docker 29.10.1), Admin 페이지 200과 버튼 4개, 버튼 4개 모두 HTTP 500과 에러코드별 ERROR 1건+스택트레이스(Caused by 포함), bind mount로 호스트 `logs/emm-server.log`에 기록, 컨테이너가 쓴 항목 29줄 전부 샘플과 같은 칸 형식·빈 줄 0·PID 1, `read_error_log`가 그 파일을 읽고 원문 0건. `/query`는 Docker 설치 전에 같은 jar를 로컬로 띄워 만든 로그로 1건 확인했다: 에러 4종 요약, create_* 없음. 컨테이너 로그로는 `/query`를 다시 돌리지 않았고, 버튼은 브라우저 클릭이 아니라 HTTP 호출로 눌렀다. `logs/`, `emm-server/target/`은 `.gitignore`에 추가) |
| 9 | Atlassian MCP 서버 연결, 승인 후 실제 생성 시연 | Confluence 문서와 JIRA 티켓이 실제로 생기고 캡처를 남김 | 6 | 완료 (2026-12-10. 실제 생성과 캡처 4장. 사용자의 승인 호출로 Confluence 페이지(ID 753665)와 JIRA 티켓 `KAN-1`이 생성됐다(`traces/20261210-174327-12ed1232.jsonl`에 `created: true`와 링크·번호 기록). `docs/demo/`에 `01_preview_response.png`, `02_approval_response.png` 저장: 터미널 화면이 아니라 traces에 기록된 요청·응답을 그대로 표시한 이미지다. `03_confluence_page.png`, `04_jira_issue.png`는 Chrome 창을 캡처한 실제 화면이다(Confluence 본문의 단말 정보는 `[MASKED:...]`로 보인다). JIRA 설명에는 초안의 `## 제목` 줄이 서식 없이 글자 그대로 들어갔다. 실제 Atlassian에서 같은 `approval_id` 재사용과 `.env`를 치운 호출은 Claude가 확인하지 않았다(가짜 Atlassian 테스트로만 확인). 이하 연결 작업 기록: `src/mcp_server.py`(fastmcp, 도구 3개), `src/tools.py`의 세 도구가 langchain-mcp-adapters로 그 서버를 stdio로 호출, 생성 성공 시 answer에 링크와 티켓 번호, `.env.example`, `tests/test_atlassian.py`. `python -m pytest tests/test_atlassian.py tests/test_hitl.py`: 19 통과, 2 건너뜀(`SKIP_LIVE=1`). 생성 경로는 가짜 Atlassian(로컬 HTTP 서버)으로만 확인했고 실제 생성 호출은 하지 않았다. 실제 Atlassian에는 읽기(GET)만 보냈다: 검색 `ok`, 스페이스 `IT` 있음, 프로젝트 `KAN` 이슈 유형 `작업` 선택, 우선순위 이름 일치. 시연 전에 `.env`에 `CONFLUENCE_SPACE_KEY`, `JIRA_PROJECT_KEY`를 추가해야 한다. 없으면 생성은 "연동 불가") |
| 10 | `README.md`, `requirements.txt` | 확인 명령 D가 OK | 8 | 완료 (2026-12-10. `README.md` 작성: minipjt.md 3-5 템플릿 8개 절에 시연 캡처와 "미완료 · 확인하지 못한 것" 절 추가. 확인 명령 D OK(`Day X:` 10줄). `requirements.txt`는 실제 import 기준으로 정리: 직접 import하지 않는 `boto3`, `chromadb`를 빼고 설치된 버전으로 고정, `pip install --dry-run`과 `pip check` 이상 없음. 새 가상환경에서 처음부터 설치해 보지는 않았다. `.gitignore`는 `.env`, `.chroma/`, `checkpoints.sqlite*`, `traces/`, `logs/`가 모두 들어 있어 고치지 않았다. seed.yaml `verify_command` 6개 모두 OK. `SKIP_LIVE=1`로 `pytest tests/test_hitl.py tests/test_atlassian.py` 19 통과, 2 건너뜀. 토큰 유출 점검(grep) 0건. SERVICE.md와 구현이 어긋난 곳은 목록으로 사용자에게 보고했고 SERVICE.md는 고치지 않았다) |
| 11 | 채팅 UI (추가 기능, seed.yaml 범위 밖): 정적 HTML 한 장(`src/static/chat.html`)을 에이전트 서버가 `GET /`로 서빙한다. 화면은 기존 `POST /query`만 호출하고, 초안이 나오면 승인 버튼이 `approval_id` + `approve: true`를 보낸다. SERVICE.md에 "채팅 UI" 항목을 추가한다 | 브라우저에서 질문 → 답변 표시, 초안 요청 → 승인 카드 표시, 취소 버튼 → 생성 없음. `POST /query` 동작은 그대로 | 없음 (추가 기능) | 완료 (2026-12-11. `src/static/chat.html` 작성, `src/agent.py`에 `GET /` 추가(`POST /query` 코드는 그대로), SERVICE.md 3절에 "채팅 UI" 항목 추가, `.claude/launch.json`(미리보기용 서버 실행 설정) 추가. 브라우저에서 확인: 예시 질문 → 답변·도구 단계·근거 표시, 초안 요청 2건 → 승인 카드와 초안 전문 표시, "취소" 버튼 → `approve: false`로 처리되고 생성 없음. `SKIP_LIVE=1`로 `pytest tests/test_hitl.py tests/test_atlassian.py` 19 통과, 2 건너뜀. "승인하고 게시" 버튼은 실제 생성이라 Claude가 누르지 않았다: 사용자 확인 필요. 평가(21건)는 다시 돌리지 않았다. README에는 실행 방법·핵심 코드 위치·미완료 절에 반영했고 확인 명령 D OK. PROMPTS.md에는 반영하지 않았다. 이후 사용 중 발견한 문제 2건 수정: (1) 에이전트가 `EMM_LOG_PATH` 없이 떠서 샘플 로그만 읽던 문제 → `.env`에 `EMM_LOG_PATH=logs/emm-server.log` 추가, 채팅 화면에 "분석한 로그" 표시 추가. (2) "오늘" 질문에 로그의 마지막 날짜를 오늘로 답하던 문제 → `src/guards.py`의 미들웨어가 시스템 프롬프트 끝에 오늘 날짜(한국 시간)를 붙인다(`today_note`). 질문 6건을 직접 넣어 확인: EMM 로그에서 "오늘" 1건·"어제" 14건, 샘플 로그에서 "최근"·"에러 좀 봐줘"는 전처럼 8건 요약, "어제 새벽 3시 OutOfMemoryError"·"오늘 에러 있어?"는 없다고 답함. (3) 분석만 요청하면 승인 카드가 뜨지 않아 게시 방법을 알기 어렵던 문제 → 분석 답변 아래에 "초안 만들기" 버튼 3개 추가(원래 질문에 초안 요청 문장을 붙여 다시 보낸다), 초안 요청 판정 단어에 "게시·올려·업로드·발행" 추가(`DRAFT_REQUEST_RE`). 브라우저에서 분석 → 버튼 → 초안 2건과 승인 카드 표시 확인. README 아키텍처 절에 채팅 UI를 넣고 구성도 추가: `docs/architecture.drawio`(원본), `docs/architecture.svg`(`scripts/drawio_to_svg.py`로 옮겨 그린 그림). draw.io 프로그램으로 열어 보는 확인은 하지 않았다. 채팅 UI 실제 게시 시연(사용자 승인 아래 Claude가 버튼 클릭): 첫 시연은 JIRA `KAN-3`만 생성되고 Confluence는 제목 중복(HTTP 400)으로 실패 → `src/mcp_server.py`가 제목 뒤에 시각을 붙여 한 번 다시 시도하도록 수정(`tests/test_atlassian.py` 테스트 1건 추가, 20 통과·2 건너뜀) → 재시연에서 Confluence 페이지(ID 1114113)와 JIRA `KAN-4` 생성. 캡처 5장(`docs/demo/05`~`09`)을 README에 추가. 에이전트 프롬프트가 바뀌었지만 평가 21건은 다시 돌리지 않았다: 제출된 2차 결과는 이 변경 전의 것이다) |

"수용 기준" 열의 번호는 seed.yaml `acceptance_criteria`에 나오는 순서다. 1번(test_queries.csv)과 2번(SERVICE.md)은 이미 통과했다.

## 로그 형식 약속

에이전트와 EMM 목업은 로그 파일로만 이어진다. 목업을 나중에 만들어도 에이전트가 실제 로그를 읽을 수 있도록, 샘플 로그와 목업이 같은 형식을 쓴다.

- 형식 (2026-12-09 확정): Spring Boot 3 기본 콘솔 형식 그대로.
  `시각(ISO 8601, +09:00) 레벨(5칸) PID --- [앱 이름] [스레드(15칸)] 로거(40칸) : 메시지`
- ERROR 메시지는 `[에러코드] 설명 key=value key="값" ...` 형태다. 다음 줄부터 스택트레이스(`\tat ...`, `Caused by: ...`)가 온다.
- INFO/WARN 줄은 에러코드 없이 같은 형식이다.
- 앱 이름은 `emm-server`(`spring.application.name`)다.
- 예시: `2026-12-08T14:02:53.871+09:00 ERROR 1 --- [emm-server] [nio-8080-exec-4] c.s.emm.enroll.EnrollmentService         : [EMM-ENR-001] 기기 등록 실패 deviceId=DEV-0447 imei=... reason="등록 정보 저장 실패"`
- 새 로그 항목의 시작은 줄 맨 앞의 시각으로 구분한다. 시각으로 시작하지 않는 줄은 앞 항목의 스택트레이스다.
- 1단계의 샘플 로그와 8단계의 logback 패턴이 이 형식을 따른다.

## 순서를 이렇게 잡은 이유

- **에이전트는 목업 없이 만들 수 있다.** 에이전트는 로그 파일만 읽고, 평가는 고정 샘플 로그로 돌린다.

- **6단계 직후가 첫 제출 가능 지점이다.** 필수 패턴 4개(LCEL, RAG, Trace, 평가)와 1차 평가 결과가 이때 갖춰진다.
- **5단계까지는 Atlassian 없이 진행한다.** 평가는 인증 없이 통과할 수 있어야 하고, 반복 실행해도 실제 문서나 티켓이 생기면 안 된다.
- **8·9단계는 시연용이라 뒤에 둔다.** 평가 통과율에 영향이 없고, Docker 빌드에서 시간이 가장 많이 걸릴 수 있다.

## 1차 평가 이후 고정하는 것

6단계에서 1차 평가를 돌린 뒤에는 아래를 바꾸지 않는다. 바꾸면 1차와 2차를 비교할 수 없다.

- `evaluation/test_queries.csv`, `evaluation/ground_truth.csv`
- Judge 프롬프트와 Judge 모델
- 고정 샘플 로그

2차에서 바꿀 수 있는 것은 에이전트 쪽뿐이다: 프롬프트, 도구 설명, 검색 설정, 런북 문서, 가드레일 코드.

## 확인 명령

프로젝트 폴더에서 실행한다. 모두 `OK`가 출력되면 통과다. 아래 명령은 seed.yaml의 `verify_command`를 옮긴 것이고, 둘이 다르면 seed.yaml이 기준이다.

**A. ground_truth.csv (1단계)**

```powershell
python -c "import csv;q=list(csv.DictReader(open('evaluation/test_queries.csv',encoding='utf-8-sig')));g=list(csv.DictReader(open('evaluation/ground_truth.csv',encoding='utf-8-sig')));assert g and 'id' in g[0];need={x['id'].strip() for x in q if x['category'].strip() in ('positive','edge')};have={x['id'].strip() for x in g};assert need<=have,sorted(need-have);print('OK')"
```

**B. 모듈과 도구 7개 (5단계)**

```powershell
python -c "import os;t=open('src/tools.py',encoding='utf-8-sig').read();n=['read_error_log','search_runbook','search_confluence','draft_confluence_page','draft_jira_ticket','create_confluence_page','create_jira_issue'];m=[x for x in n if 'def '+x not in t];assert not m,m;f=[p for p in ['src/agent.py','src/retriever.py','requirements.txt','data','data/logs'] if not os.path.exists(p)];assert not f,f;print('OK')"
```

`requirements.txt`도 검사하므로, 5단계에서 초안을 만들어 두고 10단계에서 다듬는다.

**C. 코드 검사 규칙 (7단계)**

```powershell
python evaluation/check_rules.py evaluation/results/round2.json
```

**D. README (10단계)**

```powershell
python -c "import re;t=open('README.md',encoding='utf-8-sig').read();d=len(re.findall(r'Day\s*\d+\s*:',t));assert d>=10,d;l=t.lower();m=[k for k in ['faithfulness','relevancy','precision','recall','lcel','react','rag','mcp','hitl','trace'] if k not in l];assert not m,m;print('OK')"
```

## 시간이 모자랄 때

- 8단계와 9단계 중 하나만 할 수 있으면 그때 어느 쪽을 시연할지 정한다. EMM 목업의 Docker Compose 구성은 과제 규칙이 아니라 이 프로젝트가 스스로 정한 요구사항이다.
- 못 한 단계는 `round2_report.md`와 README에 "미완료"로 적고 제출한다.
