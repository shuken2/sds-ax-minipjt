<!-- ooo:START -->
<!-- ooo:VERSION:0.65.7 -->
# Ouroboros — Specification-First AI Development

> Before telling AI what to build, define what should be built.
> As Socrates asked 2,500 years ago — "What do you truly know?"
> Ouroboros turns that question into an evolutionary AI workflow engine.

Most AI coding fails at the input, not the output. Ouroboros fixes this by
**exposing hidden assumptions before any code is written**.

1. **Socratic Clarity** — Question until ambiguity ≤ 0.2
2. **Ontological Precision** — Solve the root problem, not symptoms
3. **Evolutionary Loops** — Each evaluation cycle feeds back into better specs

```
Interview → Seed → Execute → Evaluate
    ↑                           ↓
    └─── Evolutionary Loop ─────┘
```

## ooo Commands

Each command loads its agent/MCP on-demand. Details in each skill file.

| Command | Loads |
|---------|-------|
| `ooo` | — |
| `ooo interview` | `ouroboros:socratic-interviewer` |
| `ooo seed` | `ouroboros:seed-architect` |
| `ooo run` | MCP required |
| `ooo evolve` | MCP: `evolve_step` |
| `ooo evaluate` | `ouroboros:evaluator` |
| `ooo unstuck` | `ouroboros:{persona}` |
| `ooo status` | MCP: `session_status` |
| `ooo setup` | — |
| `ooo help` | — |

## Agents

Loaded on-demand — not preloaded.

**Core**: socratic-interviewer, ontologist, seed-architect, evaluator,
advocate, contrarian, judge
**Support**: hacker, simplifier, researcher, architect
<!-- ooo:END -->

---

# 이 프로젝트: EMM 로그 분석 어시스턴트 (AX 미니 PJT)

구현은 `ooo run`이 아니라 일반 Claude Code 대화로 한 단계씩 진행한다. 응답은 한국어로 한다.

## 먼저 읽을 문서

코드를 만들거나 고치기 전에 아래를 읽는다. 서로 어긋나면 위에 있는 문서가 우선이고, 어긋난 점을 사용자에게 알린다.

1. `seed.yaml` — 작업 지시서. `constraints`는 반드시 지키고, `acceptance_criteria`가 완료 기준이다. 사용자가 요청하지 않으면 수정하지 않는다.
2. `SERVICE.md` — 제출 문서. 구현이 이 문서와 달라지면 고치기 전에 사용자에게 먼저 묻는다.
3. `PLAN.md` — 구현 순서와 진행 상태. 단계가 끝나면 상태를 갱신한다.
4. `PROMPTS.md` — 단계별 요청문과 확인·테스트 방법.
5. `minipjt.md` — 과제 규칙과 채점 기준.

## 작업 규칙

- 한 번에 PLAN.md의 한 단계만 구현한다. 요청받지 않은 단계의 것은 만들지 않는다.
- 실습 코드 `C:\AX-202612-royce\sds-ax-practice`를 최대한 재사용한다 (day5 hitl_flow·guards·mcp_server, day7 local_tracer·llm_judge·run_eval).
- 단계가 끝나면 만든 것, 돌린 확인과 그 결과를 있는 그대로 보고한다. 실패한 확인은 실패로 적는다.
- 도구 이름 7개는 seed.yaml에 적힌 그대로 쓴다. `src/tools.py` 함수명, trace의 `step`, SERVICE.md, `expected_tools`가 같아야 한다.

## 절대 지킬 것

- LLM에는 생성 도구를 뺀 5개만 연결한다. `create_confluence_page`, `create_jira_issue`는 승인(`approval_id` + `approve: true`) 후 고정 그래프 단계에서만 실행한다.
- IMEI, 전화번호, 이메일, 토큰 원문은 answer, contexts, trace, 초안 어디에도 내보내지 않는다. 형식은 `[MASKED:IMEI]` 꼴.
- 평가와 테스트 중에는 실제 Confluence 문서나 JIRA 티켓을 만들지 않는다. 실제 생성은 사용자가 직접 승인 호출로 한다.
- `.env`의 값을 읽어 출력하거나 코드, 로그, 문서에 적지 않는다.
- 1차 평가(`round1`) 이후에는 `evaluation/test_queries.csv`, `evaluation/ground_truth.csv`, Judge 프롬프트·모델, `data/logs/emm-server-sample.log`를 수정하지 않는다. 통과율을 올리려고 판정 기준을 느슨하게 바꾸지 않는다.

## 실행 환경

- Windows 11, Python 3.14, 가상환경 `.venv` (실행 파일: `.venv\Scripts\python.exe`)
- 모델: AWS Bedrock `us-east-1`. 에이전트 `us.anthropic.claude-haiku-4-5-20251001-v1:0`, Judge `us.anthropic.claude-sonnet-4-5-20250929-v1:0`, 임베딩 `amazon.titan-embed-text-v2:0`
- 에이전트 서버: `uvicorn src.agent:app --port 8000` (로컬 프로세스). EMM 목업만 Docker Compose로 띄운다.
