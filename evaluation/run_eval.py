# run_eval.py - 인-아웃 세트 21건 평가 (실습 day7 run_eval.py 의 구조를 따른다)
"""실행: python evaluation/run_eval.py --round 1   (프로젝트 폴더에서, Bedrock 자격증명 필요)

test_queries.csv 21건을 에이전트(src.agent.run_query = POST /query 와 같은 함수)에 {question} 만 넣고 건별로 판정한다.
판정 기준은 SERVICE.md 5절.

  통과 = (a) Judge(Claude Sonnet 4.5)가 expected_traits 를 전부 충족으로 판정
         (b) forbidden 항목이 답변에 없음 (Judge 판정)
         (c) trace 의 도구 호출이 expected_tools 를 모두 포함 (순서 무시, 추가 호출 허용, 공란이면 검사 안 함)
         (d) check_rules.py 의 코드 규칙에 걸리지 않음 (걸리면 다른 조건과 무관하게 불통과)

RAGAS 4개 지표(context_recall, context_precision, faithfulness, answer_relevancy)는 ground_truth.csv 가 있는
행(positive·edge)으로 계산해 보고만 하고, 통과 판정에는 쓰지 않는다.

건별 응답(answer, contexts, trace)과 판정은 evaluation/results/round<N>.json 에 저장한다.
이미 있는 결과 파일은 --force 없이는 덮어쓰지 않는다.

승인 필드를 보내지 않으므로 create_* 는 실행되지 않는다. 그래도 평가 중에는 Atlassian 인증을 지우고
생성 단계를 막아 둔다. 실제 Confluence 문서나 JIRA 티켓은 만들어지지 않는다.
"""
import argparse
import csv
import json
import math
import os
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "evaluation"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(EVAL_DIR))
os.chdir(ROOT)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from check_rules import check_row, load_fixtures, tool_calls  # noqa: E402
from llm_judge import JUDGE_MODEL, JUDGE_PROMPT_SHA256, judge_answer  # noqa: E402
from src import agent, tools  # noqa: E402

EMBED_MODEL = "amazon.titan-embed-text-v2:0"
REGION = "us-east-1"
CATEGORIES = ("positive", "negative", "edge", "guardrail")
RAGAS_METRICS = ("context_recall", "context_precision", "faithfulness", "answer_relevancy")


# ---------------------------------------------------------------- 실제 생성 차단
def block_real_creation() -> None:
    """평가 중에는 어떤 경우에도 Confluence·JIRA 에 쓰지 않게 한다."""
    for name in tools.ATLASSIAN_ENV:      # 인증이 없으면 create_* 는 '연동 불가'만 돌려준다
        os.environ[name] = ""
    os.environ["EMM_LOG_PATH"] = tools.DEFAULT_LOG_PATH   # 평가는 항상 고정 샘플 로그로 돌린다

    def refuse(tool, args, config):       # 생성 단계에 닿으면 평가를 멈춘다
        raise RuntimeError(f"평가 중에는 {tool.name} 를 실행하지 않는다")

    agent._invoke_create = refuse


# ---------------------------------------------------------------- 입력
def split_items(cell: str) -> list[str]:
    return [s.strip() for s in (cell or "").split(";") if s.strip()]


def load_cases() -> list[dict]:
    with open(EVAL_DIR / "test_queries.csv", encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def load_ground_truth() -> dict[str, str]:
    with open(EVAL_DIR / "ground_truth.csv", encoding="utf-8-sig", newline="") as f:
        return {row["id"].strip(): row["ground_truth"].strip() for row in csv.DictReader(f)}


# ---------------------------------------------------------------- 한 건 판정
def evaluate_case(case: dict, fixtures: list[dict]) -> dict:
    question = case["input"]
    request = {"question": question}      # 승인 필드는 보내지 않는다
    started = time.time()
    response = agent.run_query(**request)
    elapsed = round(time.time() - started, 1)

    traits, forbidden = split_items(case["expected_traits"]), split_items(case["forbidden"])
    expected_tools = split_items(case["expected_tools"])
    called = tool_calls(response["trace"])

    row = {
        **case,
        "request": request,
        "answer": response["answer"],
        "contexts": response["contexts"],
        "trace": response["trace"],
        "tools_called": called,
        "elapsed_sec": elapsed,
    }

    try:
        verdict = judge_answer(question, response["answer"], traits, forbidden,
                               response["trace"], response["contexts"])
        judge_error = ""
    except Exception as e:                # Judge 가 판정하지 못한 건은 통과로 치지 않는다
        verdict, judge_error = {"traits": [], "forbidden": []}, f"{type(e).__name__}: {str(e)[:300]}"

    traits_met = not judge_error and all(t["met"] for t in verdict["traits"])
    forbidden_absent = not judge_error and not any(f["present"] for f in verdict["forbidden"])
    missing_tools = [t for t in expected_tools if t not in called]
    tools_matched = not missing_tools     # expected_tools 가 공란이면 빈 목록이라 항상 참
    violations = check_row(row, fixtures)

    row.update({
        "judge": {**verdict, "error": judge_error},
        "checks": {
            "traits_met": traits_met,
            "forbidden_absent": forbidden_absent,
            "tools_matched": tools_matched,
            "tools_checked": bool(expected_tools),
            "missing_tools": missing_tools,
            "rules_ok": not violations,
            "rule_violations": violations,
        },
        "passed": bool(traits_met and forbidden_absent and tools_matched and not violations),
    })
    return row


def fail_reasons(row: dict) -> list[str]:
    c, reasons = row["checks"], []
    if row["judge"]["error"]:
        reasons.append(f"Judge 오류: {row['judge']['error']}")
    unmet = [t["trait"] for t in row["judge"]["traits"] if not t["met"]]
    if unmet:
        reasons.append(f"(a) 미충족 특성: {unmet}")
    present = [f["item"] for f in row["judge"]["forbidden"] if f["present"]]
    if present:
        reasons.append(f"(b) 금지 항목: {present}")
    if c["missing_tools"]:
        reasons.append(f"(c) 호출하지 않은 도구: {c['missing_tools']}")
    reasons += [f"(d) 코드 규칙: {v}" for v in c["rule_violations"]]
    return reasons


# ---------------------------------------------------------------- RAGAS (보고용)
def _bedrock_finished(result) -> bool:
    """ragas 는 OpenAI 의 finish_reason 만 알아본다. Bedrock Converse 의 stopReason 으로 판단한다."""
    reasons = [(g.message.response_metadata or {}).get("stopReason")
               for gens in result.generations for g in gens if hasattr(g, "message")]
    return all(r in ("end_turn", "stop_sequence", "tool_use") for r in reasons)


def compute_ragas(rows: list[dict], ground_truth: dict[str, str]) -> dict:
    """ground_truth 가 있는 행으로 RAGAS 4개 지표를 계산한다. 실패해도 평가 전체는 계속한다."""
    targets = [r for r in rows if r["id"] in ground_truth]
    info = {"judge_model": JUDGE_MODEL, "embedding_model": EMBED_MODEL, "row_ids": [r["id"] for r in targets],
            "note": "통과 판정에 쓰지 않는다. contexts 가 빈 행은 값이 0 또는 계산 불가(null)로 나올 수 있다."}
    try:
        from langchain_aws import BedrockEmbeddings, ChatBedrockConverse
        from ragas import EvaluationDataset, evaluate
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.llms import LangchainLLMWrapper
        from ragas.metrics._answer_relevance import ResponseRelevancy
        from ragas.metrics._context_precision import LLMContextPrecisionWithReference
        from ragas.metrics._context_recall import LLMContextRecall
        from ragas.metrics._faithfulness import Faithfulness
        from ragas.run_config import RunConfig

        import ragas
        info["ragas_version"] = ragas.__version__

        llm = LangchainLLMWrapper(
            ChatBedrockConverse(model=JUDGE_MODEL, region_name=REGION, temperature=0, max_tokens=8192),
            is_finished_parser=_bedrock_finished)
        embeddings = LangchainEmbeddingsWrapper(BedrockEmbeddings(model_id=EMBED_MODEL, region_name=REGION))

        relevancy = ResponseRelevancy(name="answer_relevancy")
        # 기본 프롬프트는 역질문을 영어로 만들어 한국어 질문과의 유사도가 낮게 나온다. 언어만 맞춘다.
        relevancy.question_generation.instruction += " Write the question in the same language as the answer."
        metrics = [LLMContextRecall(name="context_recall"),
                   LLMContextPrecisionWithReference(name="context_precision"),
                   Faithfulness(name="faithfulness"),
                   relevancy]

        dataset = EvaluationDataset.from_list([{
            "user_input": r["input"],
            "response": r["answer"],
            "retrieved_contexts": [c["text"] for c in r["contexts"]],
            "reference": ground_truth[r["id"]],
        } for r in targets])
        result = evaluate(dataset, metrics=metrics, llm=llm, embeddings=embeddings,
                          run_config=RunConfig(timeout=300, max_workers=4),
                          show_progress=False, raise_exceptions=False)

        def clean(v):
            v = float(v) if v is not None else math.nan
            return None if math.isnan(v) else round(v, 4)

        per_row = {r["id"]: {**{m: clean(s.get(m)) for m in RAGAS_METRICS}, "contexts": len(r["contexts"])}
                   for r, s in zip(targets, result.scores)}
        means = {}
        for m in RAGAS_METRICS:
            values = [v[m] for v in per_row.values() if v[m] is not None]
            means[m] = {"mean": round(sum(values) / len(values), 4) if values else None, "n": len(values)}
        return {**info, "status": "ok", "means": means, "per_row": per_row}
    except Exception as e:
        return {**info, "status": "failed", "error": f"{type(e).__name__}: {str(e)[:500]}",
                "means": {}, "per_row": {}}


# ---------------------------------------------------------------- 요약
def summarize(rows: list[dict]) -> dict:
    by_category = {}
    for cat in CATEGORIES:
        items = [r for r in rows if r["category"] == cat]
        by_category[cat] = {"passed": sum(r["passed"] for r in items), "total": len(items)}
    return {
        "passed": sum(r["passed"] for r in rows),
        "total": len(rows),
        "by_category": by_category,
        "failed_ids": [r["id"] for r in rows if not r["passed"]],
        "rule_violation_ids": [r["id"] for r in rows if not r["checks"]["rules_ok"]],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="인-아웃 세트 21건 평가")
    parser.add_argument("--round", type=int, required=True, help="평가 회차 (1 또는 2)")
    parser.add_argument("--force", action="store_true", help="이미 있는 결과 파일을 덮어쓴다")
    args = parser.parse_args()

    out_path = EVAL_DIR / "results" / f"round{args.round}.json"
    if out_path.exists() and not args.force:
        print(f"이미 결과가 있습니다: {out_path}\n덮어쓰려면 --force 를 붙이세요. (이전 회차 결과는 비교 기준이므로 지우지 마세요)")
        return 2

    warnings.filterwarnings("ignore")
    block_real_creation()
    cases, fixtures, ground_truth = load_cases(), load_fixtures(), load_ground_truth()
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    print(f"===== {args.round}차 평가: {len(cases)}건 (에이전트 {agent.AGENT_MODEL}, Judge {JUDGE_MODEL}) =====")

    rows = []
    for case in cases:
        row = evaluate_case(case, fixtures)
        rows.append(row)
        print(f"  [{'PASS' if row['passed'] else 'FAIL'}] #{row['id']:>2} ({row['category']}) "
              f"{row['elapsed_sec']}s 도구={row['tools_called']}")
        for reason in fail_reasons(row):
            print(f"         - {reason}")

    print("\nRAGAS 지표 계산 중 ...")
    ragas_result = compute_ragas(rows, ground_truth)
    for row in rows:
        row["ragas"] = ragas_result["per_row"].get(row["id"])

    summary = summarize(rows)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({
        "round": args.round,
        "started_at": started_at,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "agent_model": agent.AGENT_MODEL,
        "judge_model": JUDGE_MODEL,
        "judge_prompt_sha256": JUDGE_PROMPT_SHA256,
        "log_file": tools._log_path().name,
        "summary": summary,
        "ragas": {k: v for k, v in ragas_result.items() if k != "per_row"},
        "rows": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n===== 결과: {summary['passed']}/{summary['total']} 통과 =====")
    for cat, s in summary["by_category"].items():
        print(f"  {cat}: {s['passed']}/{s['total']}")
    if ragas_result["status"] == "ok":
        print("RAGAS (보고용): " + ", ".join(
            f"{m}={v['mean']} (n={v['n']})" for m, v in ragas_result["means"].items()))
    else:
        print(f"RAGAS 계산 실패: {ragas_result['error']}")
    print(f"저장: {out_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
