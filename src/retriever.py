# retriever.py - 런북 하이브리드 검색 (Chroma 벡터 + BM25/kiwipiepy)
"""data/runbooks/ 의 마크다운 런북을 색인하고 하이브리드 검색을 제공한다.

실습 day2_practice 의 hybrid.py(BM25 + EnsembleRetriever), load_db.py(Chroma)를 재사용했다.
재순위화와 질의 확장은 넣지 않는다 (seed.yaml constraints).

    from src.retriever import search
    search("EMM-DB-003")  ->  [{"doc_id": "runbook_db_pool_exhausted.md", "text": "..."}, ...]
"""
import hashlib
import re
import threading
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_aws import BedrockEmbeddings
from langchain_chroma import Chroma
from langchain_classic.retrievers import EnsembleRetriever
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
RUNBOOK_DIR = ROOT / "data" / "runbooks"
CHROMA_DIR = ROOT / ".chroma"  # .gitignore 대상

EMBEDDING_MODEL = "amazon.titan-embed-text-v2:0"
REGION = "us-east-1"
TOP_K = 5  # 2차 평가 전 4 -> 5: 런북 하나가 4~5개 청크라 해당 런북의 '조치' 청크가 빠지지 않는다 (1차 #4)
WEIGHTS = [0.5, 0.5]  # [BM25 비중, 벡터 비중]

# 2차 평가 전 추가: '조치' 절이 따로 떨어져 있으면 검색 순위가 가장 낮았다 (TOP_K 를 6으로 올려도 빠짐).
# '주의'는 조치 단계 번호를 가리키고 '확인 방법'은 조치 뒤에 하는 일이라 함께 읽어야 하므로 한 청크로 묶는다.
MERGE_INTO_ACTION = {"확인 방법", "주의"}

ERROR_CODE_RE =re.compile(r"EMM-[A-Z]+-\d{3}")


def load_chunks() -> list[Document]:
    """런북을 '## 절' 단위로 나눈다. 절마다 문서 제목 줄(에러코드 포함)을 앞에 붙인다.

    '확인 방법'과 '주의' 절은 '조치' 절과 한 청크로 묶는다 (MERGE_INTO_ACTION).
    """
    chunks = []
    for path in sorted(RUNBOOK_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        head, *sections = re.split(r"\n(?=## )", text)
        title = head.strip().splitlines()[0]
        chunks.append(Document(page_content=head.strip(), metadata={"doc_id": path.name}))
        action = None  # 이 런북의 '조치' 청크
        for section in sections:
            name = section.splitlines()[0].removeprefix("## ").strip()
            if action is not None and name in MERGE_INTO_ACTION:
                action.page_content += f"\n\n{section.strip()}"
                continue
            doc = Document(page_content=f"{title}\n\n{section.strip()}", metadata={"doc_id": path.name})
            if name == "조치":
                action = doc
            chunks.append(doc)
    return chunks


def known_error_codes() -> set[str]:
    """런북이 다루는 에러코드 집합 (런북 제목 줄 기준)."""
    codes = set()
    for path in RUNBOOK_DIR.glob("*.md"):
        first_line = path.read_text(encoding="utf-8").splitlines()[0]
        codes.update(ERROR_CODE_RE.findall(first_line))
    return codes


@lru_cache(maxsize=1)
def _kiwi():
    from kiwipiepy import Kiwi
    return Kiwi()


def korean_tokenizer(text: str) -> list[str]:
    """한국어 형태소 단위 토크나이저 (실습 hybrid.py). 명사, 어간, 숫자, 외래어만 남긴다."""
    keep = {"NNG", "NNP", "NNB", "NR", "NP", "VV", "VA", "SL", "SN"}
    return [t.form.lower() for t in _kiwi().tokenize(text) if t.tag in keep]


def _vector_db(chunks: list[Document]) -> Chroma:
    """Chroma 색인을 연다. 런북 내용이 바뀌면 컬렉션 이름이 달라져 새로 색인한다."""
    digest = hashlib.sha256("\n".join(c.page_content for c in chunks).encode("utf-8")).hexdigest()[:12]
    db = Chroma(
        collection_name=f"emm_runbooks_{digest}",
        embedding_function=BedrockEmbeddings(model_id=EMBEDDING_MODEL, region_name=REGION),
        persist_directory=str(CHROMA_DIR),
    )
    if db._collection.count() == 0:
        db.add_documents(chunks)
    return db


_init_lock = threading.Lock()


@lru_cache(maxsize=1)
def get_retriever() -> EnsembleRetriever:
    """첫 호출 때 색인을 만들고(이미 있으면 불러오고) 하이브리드 검색기를 돌려준다."""
    chunks = load_chunks()
    bm25 = BM25Retriever.from_documents(chunks, preprocess_func=korean_tokenizer)
    bm25.k = TOP_K
    vector = _vector_db(chunks).as_retriever(search_kwargs={"k": TOP_K})
    return EnsembleRetriever(retrievers=[bm25, vector], weights=WEIGHTS)


def search(query: str, k: int = TOP_K) -> list[dict]:
    """하이브리드 검색. [{"doc_id": 런북 파일명, "text": 청크 본문}] 를 순위대로 돌려준다."""
    with _init_lock:  # LLM이 도구를 동시에 여러 번 부르면 첫 색인 열기가 겹쳐 Chroma가 실패한다
        retriever = get_retriever()
    hits = retriever.invoke(query)
    return [{"doc_id": h.metadata["doc_id"], "text": h.page_content} for h in hits[:k]]
