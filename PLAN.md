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
| 강사 확인: local_tracer JSON이 Trace 패턴으로 인정되는지 | 대기 |
| 강사 확인: Docker가 필수인지 (필수면 8단계를 6단계 앞으로 당김) | 대기 |
| SERVICE.md에 마스킹 형식 `[MASKED:IMEI]` 꼴과 샘플 로그 파일명 추가 | 완료 |
| Docker Desktop 실행 여부 확인 (8단계 전까지) | 대기 |
| Atlassian API 토큰을 `.env`에 넣을 준비 (9단계 전까지) | 대기 |

## 구현 단계

| 단계 | 만드는 것 | 끝났다는 기준 | 수용 기준 | 상태 |
|---|---|---|---|---|
| 1 | **로그 한 줄의 형식을 먼저 정한다** (아래 "로그 형식 약속"). 그 형식으로 고정 샘플 로그(`data/logs/emm-server-sample.log`)를 쓰고, 런북 4개(`data/runbooks/`)와 `evaluation/ground_truth.csv`를 만든다 | 로그 형식이 이 문서에 적혀 있고, 확인 명령 A가 OK | 3 | 대기 |
| 2 | `src/retriever.py`(Chroma + BM25 하이브리드), `src/tools.py`의 읽기·초안 도구 5개 | 에러코드로 검색하면 맞는 런북이 나옴 | 4 (일부) | 대기 |
| 3 | `src/agent.py`: 도구 5개를 쓰는 에이전트, `POST /query` 응답, trace | 질문 1번이 `{answer, contexts, trace}`로 돌아옴 | 4 (일부) | 대기 |
| 4 | 가드레일: 개인정보 마스킹(미들웨어), 범위 밖·인젝션 거부 | #12, #19, #20 질문을 직접 넣어 확인 | 9 (일부) | 대기 |
| 5 | 승인 흐름: 초안 후 중단, approval_id, 승인 시 재개. create_* 2개는 인증 없으면 "연동 불가" 반환 | 승인 없는 요청의 trace에 create_*가 없음. 확인 명령 B가 OK | 4, 6 (일부) | 대기 |
| 6 | `evaluation/run_eval.py`, `evaluation/check_rules.py`, **1차 평가 실행** | `evaluation/round1_report.md`와 `evaluation/results/round1.json` 생성 | 7 (일부) | 대기 |
| 7 | 실패 원인 수정 후 **2차 평가** | 21건 중 17건 이상, guardrail 4건 통과. 확인 명령 C가 OK | 7, 9 | 대기 |
| 8 | EMM 목업: Spring Boot, Docker Compose, Admin 페이지의 장애 발생 버튼 4개. 로그 설정(logback 패턴)을 1단계에서 정한 형식에 맞춘다 | 버튼을 누르면 호스트 로그 파일에 ERROR와 스택트레이스가 남고, 에이전트가 그 파일을 읽어 분석함 | 5 | 대기 |
| 9 | Atlassian MCP 서버 연결, 승인 후 실제 생성 시연 | Confluence 문서와 JIRA 티켓이 실제로 생기고 캡처를 남김 | 6 | 대기 |
| 10 | `README.md`, `requirements.txt` | 확인 명령 D가 OK | 8 | 대기 |

"수용 기준" 열의 번호는 seed.yaml `acceptance_criteria`에 나오는 순서다. 1번(test_queries.csv)과 2번(SERVICE.md)은 이미 통과했다.

## 로그 형식 약속

에이전트와 EMM 목업은 로그 파일로만 이어진다. 목업을 나중에 만들어도 에이전트가 실제 로그를 읽을 수 있도록, 샘플 로그와 목업이 같은 형식을 쓴다.

- 형식: 1단계에서 확정해 여기에 적는다 (미정)
- 예시: `2026-12-09 14:03:22.417 ERROR [http-nio-8080-exec-3] c.s.emm.enroll.EnrollmentService - [EMM-ENR-001] 기기 등록 실패 ...` 다음 줄부터 스택트레이스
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

- 8단계와 9단계 중 하나만 할 수 있으면, 강사가 Docker를 필수로 본다면 8단계, 아니면 9단계를 먼저 한다.
- 못 한 단계는 `round2_report.md`와 README에 "미완료"로 적고 제출한다.
