from __future__ import annotations

from pathlib import Path
import re

from storage import (
    get_scan_session,
    list_search_chunks,
    list_text_documents,
    recommended_version_paths,
    save_search_index,
    save_search_index_status,
    search_summary,
)
from text_extractor import extract_texts
from version_detector import analyze_versions


MODEL_NAME = "BAAI/bge-small-zh-v1.5"
PROJECT_ROOT = Path(__file__).resolve().parents[3]
INDEX_DIR = PROJECT_ROOT / "data" / "search_index"
MODEL_CACHE_DIR = PROJECT_ROOT / "data" / "model_cache"
CHUNK_SIZE = 300
CHUNK_OVERLAP = 60
DEFAULT_TOP_K = 5
_MODEL = None


def _model_snapshot_path() -> Path | None:
    model_root = MODEL_CACHE_DIR / f"models--{MODEL_NAME.replace('/', '--')}"
    snapshot_root = model_root / "snapshots"
    if not snapshot_root.exists():
        return None
    snapshots = sorted(path for path in snapshot_root.iterdir() if path.is_dir())
    return snapshots[-1] if snapshots else None


def _dependency_error(message: str) -> dict:
    return {
        "status": "dependency_missing",
        "model_name": MODEL_NAME,
        "error_code": "dependency_missing",
        "error_message": (
            "Missing BGE/FAISS dependencies. Install requirements.txt before building search index: "
            f"{message}"
        ),
    }


def _load_model_dependencies() -> tuple[object | None, object | None, dict | None]:
    try:
        import numpy as np  # type: ignore
        from sentence_transformers import SentenceTransformer  # type: ignore
    except ImportError as exc:
        return None, None, _dependency_error(str(exc))
    return np, SentenceTransformer, None


def _load_faiss_dependency() -> tuple[object | None, dict | None]:
    try:
        import faiss  # type: ignore
    except ImportError as exc:
        return None, _dependency_error(str(exc))
    return faiss, None


def _load_bge_model(SentenceTransformer: object) -> object:
    global _MODEL
    if _MODEL is not None:
        return _MODEL

    snapshot_path = _model_snapshot_path()
    if snapshot_path:
        _MODEL = SentenceTransformer(str(snapshot_path), local_files_only=True)
    else:
        _MODEL = SentenceTransformer(MODEL_NAME, cache_folder=str(MODEL_CACHE_DIR))
    return _MODEL


def _normalize_space(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _chunk_text(text: str) -> list[str]:
    text = _normalize_space(text)
    if not text:
        return []
    if len(text) <= CHUNK_SIZE:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = max(end - CHUNK_OVERLAP, start + 1)
    return chunks


def _document_chunks(documents: list[dict]) -> list[dict]:
    chunks = []
    for document in documents:
        name = document["name"] or Path(document["path"]).name
        prefix = f"文件名：{name} 路径：{document['path']} 内容："
        for chunk_index, chunk_text in enumerate(_chunk_text(document["text_content"])):
            searchable_text = f"{prefix}{chunk_text}"
            chunks.append(
                {
                    "chunk_id": f"{document['file_id']}:{chunk_index}",
                    "vector_position": len(chunks),
                    "file_id": document["file_id"],
                    "path": document["path"],
                    "name": name,
                    "chunk_index": chunk_index,
                    "snippet": chunk_text[:180],
                    "char_count": len(chunk_text),
                    "searchable_text": searchable_text,
                }
            )
    return chunks


def _buildable_text_documents(session_id: str) -> list[dict]:
    documents = list_text_documents(session_id)
    if documents:
        return documents
    extract_texts(session_id)
    return list_text_documents(session_id)


def build_search_index(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return search_summary(session_id)

    np, SentenceTransformer, dependency_error = _load_model_dependencies()
    if dependency_error:
        return save_search_index_status(session["session_id"], dependency_error)

    documents = _buildable_text_documents(session["session_id"])
    chunks = _document_chunks(documents)
    if not chunks:
        return save_search_index_status(
            session["session_id"],
            {
                "status": "failed",
                "model_name": MODEL_NAME,
                "error_code": "no_searchable_text",
                "error_message": "No extracted text is available for building a vector index.",
            },
        )

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    index_path = INDEX_DIR / f"{session['session_id']}.faiss"

    try:
        model = _load_bge_model(SentenceTransformer)
        embeddings = model.encode(
            [chunk["searchable_text"] for chunk in chunks],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        embeddings = np.asarray(embeddings, dtype="float32")
        faiss, faiss_error = _load_faiss_dependency()
        if faiss_error:
            return save_search_index_status(session["session_id"], faiss_error)
        index = faiss.IndexFlatIP(embeddings.shape[1])
        index.add(embeddings)
        faiss.write_index(index, str(index_path))
    except Exception as exc:  # Model download/load errors should be explicit, not mock fallback.
        return save_search_index_status(
            session["session_id"],
            {
                "status": "failed",
                "model_name": MODEL_NAME,
                "error_code": "index_build_failed",
                "error_message": str(exc),
            },
        )

    return save_search_index(
        session["session_id"],
        {
            "status": "completed",
            "model_name": MODEL_NAME,
            "chunk_count": len(chunks),
            "searchable_file_count": len({chunk["path"] for chunk in chunks}),
            "index_path": str(index_path),
            "chunks": [{key: value for key, value in chunk.items() if key != "searchable_text"} for chunk in chunks],
        },
    )


def _query_has_latest_intent(query: str) -> bool:
    return any(token in query.lower() for token in ["最新版", "最新", "简历", "提交版", "final", "v2"])


def _keyword_boost(query: str, chunk: dict) -> float:
    query = query.lower()
    haystack = f"{chunk['path']} {chunk['name']} {chunk['snippet']}".lower()
    boost = 0.0
    for token in re.findall(r"[\w\u4e00-\u9fff]+", query):
        if len(token) >= 2 and token in haystack:
            boost += 0.04
    if "pdf" in query and chunk["path"].lower().endswith(".pdf"):
        boost += 0.06
    return min(boost, 0.18)


def _result_reason(score: float, boosted: bool, source: str) -> str:
    reason = f"BGE embedding + FAISS top-k 命中，重排后得分 {score:.3f}。"
    if boosted:
        reason += " Day 9 版本组推荐路径提供最新版排序加权。"
    if source != "bge_faiss":
        reason += " 当前未生成真实索引。"
    return reason


def search_results(query: str, session_id: str | None = None, top_k: int = DEFAULT_TOP_K) -> dict:
    normalized_query = query.strip() or "找最新版简历"
    session = get_scan_session(session_id)
    if not session:
        return {"query": normalized_query, "status": "not_started", "results": []}

    summary = search_summary(session["session_id"])
    if summary["status"] != "completed" or not summary.get("index_path"):
        summary = build_search_index(session["session_id"])

    if summary["status"] != "completed":
        return {
            "query": normalized_query,
            "status": summary["status"],
            "error_code": summary.get("error_code"),
            "error_message": summary.get("error_message"),
            "results": [],
        }

    np, SentenceTransformer, dependency_error = _load_model_dependencies()
    if dependency_error:
        return {
            "query": normalized_query,
            "status": "dependency_missing",
            "error_code": dependency_error["error_code"],
            "error_message": dependency_error["error_message"],
            "results": [],
        }

    chunks = list_search_chunks(session["session_id"])
    if not chunks:
        return {"query": normalized_query, "status": "not_started", "results": []}

    try:
        model = _load_bge_model(SentenceTransformer)
        query_embedding = model.encode(
            [normalized_query],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        query_embedding = np.asarray(query_embedding, dtype="float32")
        faiss, faiss_error = _load_faiss_dependency()
        if faiss_error:
            return {
                "query": normalized_query,
                "status": "dependency_missing",
                "error_code": faiss_error["error_code"],
                "error_message": faiss_error["error_message"],
                "results": [],
            }
        index = faiss.read_index(summary["index_path"])
        search_k = min(len(chunks), max(top_k * 5, 20))
        scores, positions = index.search(query_embedding, search_k)
    except Exception as exc:
        return {
            "query": normalized_query,
            "status": "failed",
            "error_code": "search_failed",
            "error_message": str(exc),
            "results": [],
        }

    chunk_by_position = {chunk["vector_position"]: chunk for chunk in chunks}
    recommended_paths = recommended_version_paths(session["session_id"])
    latest_intent = _query_has_latest_intent(normalized_query)
    if latest_intent and not recommended_paths:
        analyze_versions(session["session_id"])
        recommended_paths = recommended_version_paths(session["session_id"])

    best_by_path: dict[str, dict] = {}
    for raw_score, raw_position in zip(scores[0], positions[0]):
        position = int(raw_position)
        if position < 0 or position not in chunk_by_position:
            continue
        chunk = chunk_by_position[position]
        boosted = latest_intent and chunk["path"] in recommended_paths
        score = float(raw_score)
        if boosted:
            score += 0.16
        score += _keyword_boost(normalized_query, chunk)
        current = best_by_path.get(chunk["path"])
        if current and current["score"] >= score:
            continue
        best_by_path[chunk["path"]] = {
            "file_id": chunk["file_id"],
            "path": chunk["path"],
            "score": round(score, 4),
            "reason": _result_reason(score, boosted, "bge_faiss"),
            "snippet": chunk["snippet"],
            "chunk_index": chunk["chunk_index"],
            "source": "bge_faiss",
        }

    results = sorted(best_by_path.values(), key=lambda item: item["score"], reverse=True)[:top_k]
    return {"query": normalized_query, "status": "completed", "results": results}
