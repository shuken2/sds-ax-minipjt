"""local_tracer.py - 실행 기록을 JSONL 파일로 남기는 콜백 핸들러

실습 day7_practice/local_tracer.py 의 FileTracer 를 가져왔다. 달라진 점:
- 요청 한 건마다 traces/<trace_id>.jsonl 파일 하나를 쓴다 (폴더가 없으면 만든다).
- tool_end 에도 도구 이름을 남긴다.
- 도구 오류(tool_error)를 기록한다.
- 파일에 쓰기 직전에 모든 문자열의 개인정보·토큰을 마스킹한다 (4단계, src.guards.mask_obj).
LangSmith 는 쓰지 않는다 (seed.yaml constraints).
"""
import json
import time
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler

from src.guards import mask_obj, mask_pii

MAX_CHARS = 500  # 파일에 남기는 입력·출력 미리보기 길이 (마스킹한 뒤에 자른다: 잘린 원문 조각이 남지 않게)


def get_text(message):
    """ChatBedrockConverse는 content를 블록 리스트로 주기도 하므로 텍스트만 모아 반환합니다."""
    content = message.content
    if isinstance(content, list):
        return "".join(block.get("text", "") for block in content if isinstance(block, dict))
    return content


class FileTracer(BaseCallbackHandler):
    """LLM 호출, 도구 호출을 JSONL 한 줄씩 기록한다."""

    def __init__(self, path: str | Path = "trace.jsonl"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._starts = {}   # run_id -> 시작 시각
        self._tools = {}    # run_id -> 도구 이름

    def write(self, record: dict):
        record["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
        record = mask_obj(json.loads(json.dumps(record, ensure_ascii=False, default=str)))
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    # ---- LLM ----
    def on_chat_model_start(self, serialized, messages, *, run_id, **kw):
        self._starts[run_id] = time.time()
        flat = [mask_pii(str(get_text(m)))[:MAX_CHARS] for batch in messages for m in batch]
        self.write({"event": "llm_start", "run_id": str(run_id), "input": flat})

    def on_llm_end(self, response, *, run_id, **kw):
        elapsed = time.time() - self._starts.pop(run_id, time.time())
        usage = {}
        gen = response.generations[0][0]
        msg = getattr(gen, "message", None)
        if msg is not None and getattr(msg, "usage_metadata", None):
            usage = msg.usage_metadata     # 입력, 출력 토큰 수
        tool_calls = [c["name"] for c in getattr(msg, "tool_calls", None) or []]
        self.write({
            "event": "llm_end", "run_id": str(run_id),
            "output": mask_pii(gen.text)[:MAX_CHARS], "tool_calls": tool_calls,
            "latency_s": round(elapsed, 2), "usage": usage,
        })

    def on_llm_error(self, error, *, run_id, **kw):
        self.write({"event": "llm_error", "run_id": str(run_id), "error": str(error)})

    # ---- 도구 ----
    def on_tool_start(self, serialized, input_str, *, run_id, **kw):
        self._starts[run_id] = time.time()
        self._tools[run_id] = (serialized or {}).get("name")
        self.write({"event": "tool_start", "run_id": str(run_id),
                    "tool": self._tools[run_id], "input": mask_pii(str(input_str))[:MAX_CHARS]})

    def on_tool_end(self, output, *, run_id, **kw):
        elapsed = time.time() - self._starts.pop(run_id, time.time())
        self.write({"event": "tool_end", "run_id": str(run_id),
                    "tool": self._tools.pop(run_id, None),
                    "output": mask_pii(str(getattr(output, "content", output)))[:MAX_CHARS],
                    "latency_s": round(elapsed, 2)})

    def on_tool_error(self, error, *, run_id, **kw):
        self._starts.pop(run_id, None)
        self.write({"event": "tool_error", "run_id": str(run_id),
                    "tool": self._tools.pop(run_id, None), "error": str(error)})
