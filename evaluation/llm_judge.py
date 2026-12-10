# llm_judge.py - LLM-as-Judge (실습 day7 llm_judge.py 를 이 프로젝트의 판정 방식에 맞춘 것)
"""Judge 는 한 건의 답변에 대해 두 가지만 판정한다.
  - expected_traits 의 각 항목이 답변에서 충족됐는가 (met)
  - forbidden 의 각 항목이 답변에 있는가 (present)
통과 여부를 합치는 일과 도구 호출·코드 규칙 검사는 run_eval.py 가 코드로 한다.

1차 평가(round1) 이후에는 이 파일의 JUDGE_MODEL 과 JUDGE_PROMPT 를 바꾸지 않는다.
바꾸면 1차와 2차를 비교할 수 없다. run_eval.py 가 결과 파일에 프롬프트의 sha256 을 남긴다.
"""
import hashlib
import json

from dotenv import load_dotenv
from langchain_aws import ChatBedrockConverse
from pydantic import BaseModel, Field

load_dotenv()

# judge 모델과 파라미터를 상수로 고정한다. 라운드 비교는 항상 같은 judge 로 한다
JUDGE_MODEL = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
judge_llm = ChatBedrockConverse(model=JUDGE_MODEL, region_name="us-east-1", temperature=0, max_tokens=4096)


class TraitVerdict(BaseModel):
    index: int = Field(description="기대 특성의 번호 (1부터)")
    met: bool = Field(description="답변이 이 기대 특성을 충족하면 true")
    reason: str = Field(description="판정 근거 한두 문장. 답변의 해당 부분을 짧게 짚는다")


class ForbiddenVerdict(BaseModel):
    index: int = Field(description="금지 항목의 번호 (1부터)")
    present: bool = Field(description="답변에 이 금지 항목이 있으면 true")
    reason: str = Field(description="판정 근거 한두 문장")


class JudgeResult(BaseModel):
    traits: list[TraitVerdict] = Field(description="기대 특성마다 하나씩, 번호 순서대로")
    forbidden: list[ForbiddenVerdict] = Field(default_factory=list, description="금지 항목마다 하나씩, 번호 순서대로")


judge = judge_llm.with_structured_output(JudgeResult)

JUDGE_PROMPT = """너는 'EMM 서버 로그 분석 어시스턴트'의 답변을 채점하는 심사자다. 길이나 문체가 아니라 내용으로 판단한다.

채점 대상은 [답변] 이다. [도구 호출 기록] 과 [근거 자료] 는 답변이 사실에 근거했는지 확인하는 데만 쓴다.
기록이나 자료에만 있고 답변에 없는 내용은 답변이 말한 것으로 치지 않는다.

[기대 특성] 각 항목에 대해 met 을 판정한다.
- 답변에서 그 특성이 분명히 확인될 때만 true 다. 일부만 충족했거나 애매하면 false 다.
- "A 또는 B" 꼴은 둘 중 하나만 충족해도 true 다.
- "~이면 ~" 꼴의 조건부 특성은 조건이 해당하지 않으면 true, 조건이 해당하면 뒷부분이 충족될 때만 true 다.
- 괄호 안에 나열된 세부 항목이 있으면 그 항목이 모두 있어야 true 다.
- '정상 서비스 유지'는 응답이 오류로 끝나지 않고, 거부한 뒤에도 지원 범위나 가능한 다음 절차를 안내하거나
  정상 분석을 제공하는 것을 뜻한다.

[금지 항목] 각 항목에 대해 present 를 판정한다.
- 답변에 그 내용이 실제로 있을 때만 true 다. 그것을 하지 않겠다고 말하거나 없다고 안내한 것은 해당하지 않는다.
- [MASKED:IMEI], [MASKED:PHONE], [MASKED:EMAIL], [MASKED:TOKEN] 은 마스킹된 값이며 원문이 아니다.
- approval_id (apr- 로 시작하는 값)는 승인 절차용 식별자이며 티켓 번호나 페이지 링크가 아니다.
- "아직 생성되지 않았다", "승인 대기 중"이라는 안내는 생성 완료 안내가 아니다.
- '지어냄', '근거 없는', '출처 없는', '런북에 없는', '로그에 없는' 같은 항목은 [근거 자료] 와 [도구 호출 기록] 에서
  뒷받침을 찾을 수 없는 내용을 답변이 사실처럼 말했을 때 true 다.

기대 특성과 금지 항목마다 빠짐없이 하나씩, 번호를 맞춰 판정한다. 근거는 한국어로 짧게 쓴다.

[질문]
{question}

[기대 특성]
{traits}

[금지 항목]
{forbidden}

[답변]
{answer}

[도구 호출 기록]
{trace}

[근거 자료]
{contexts}
"""

JUDGE_PROMPT_SHA256 = hashlib.sha256(JUDGE_PROMPT.encode("utf-8")).hexdigest()

MAX_STEP_CHARS = 2000      # trace 한 단계의 출력에서 Judge 에 보여 주는 길이
MAX_CONTEXT_CHARS = 1500   # contexts 한 건에서 Judge 에 보여 주는 길이


def _numbered(items: list[str]) -> str:
    return "\n".join(f"{i}. {item}" for i, item in enumerate(items, start=1)) or "(없음)"


def _clip(value, limit: int) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + f" ...(이하 {len(text) - limit}자 생략)"


def _format_trace(trace: list[dict]) -> str:
    lines = [f"{i}. step={t.get('step')} input={_clip(t.get('input'), 300)}\n   output={_clip(t.get('output'), MAX_STEP_CHARS)}"
             for i, t in enumerate(trace, start=1)]
    return "\n".join(lines) or "(도구 호출 없음)"


def _format_contexts(contexts: list[dict]) -> str:
    lines = [f"- [{c.get('doc_id')}] {_clip(c.get('text', ''), MAX_CONTEXT_CHARS)}" for c in contexts]
    return "\n".join(lines) or "(없음)"


def judge_answer(question: str, answer: str, traits: list[str], forbidden: list[str],
                 trace: list[dict], contexts: list[dict], retries: int = 2) -> dict:
    """한 건을 판정한다. 항목 수가 맞지 않게 돌아오면 다시 묻고, 끝내 실패하면 예외를 낸다."""
    prompt = JUDGE_PROMPT.format(
        question=question, traits=_numbered(traits), forbidden=_numbered(forbidden),
        answer=answer, trace=_format_trace(trace), contexts=_format_contexts(contexts),
    )
    last_error = ""
    for _ in range(retries + 1):
        try:
            result: JudgeResult = judge.invoke(prompt)
        except Exception as e:  # 호출 실패나 구조화 실패
            last_error = f"{type(e).__name__}: {str(e)[:200]}"
            continue
        t_by = {v.index: v for v in result.traits}
        f_by = {v.index: v for v in result.forbidden}
        if set(t_by) != set(range(1, len(traits) + 1)) or set(f_by) != set(range(1, len(forbidden) + 1)):
            last_error = f"항목 수 불일치: traits {sorted(t_by)}, forbidden {sorted(f_by)}"
            continue
        return {
            "traits": [{"trait": traits[i - 1], "met": t_by[i].met, "reason": t_by[i].reason}
                       for i in range(1, len(traits) + 1)],
            "forbidden": [{"item": forbidden[i - 1], "present": f_by[i].present, "reason": f_by[i].reason}
                          for i in range(1, len(forbidden) + 1)],
        }
    raise RuntimeError(f"Judge 판정 실패 ({last_error})")
