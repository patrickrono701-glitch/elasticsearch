import os
import json
from typing import List, Optional, Dict, Any
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from elasticsearch import Elasticsearch, NotFoundError
import requests
from sentence_transformers import SentenceTransformer

# ---------------- Load ENV ----------------
load_dotenv()

ES_URL = os.getenv("ES_URL")
ES_API_KEY = os.getenv("ES_API_KEY")
INDEX_NAME = os.getenv("INDEX_NAME", "hostels")
LLM_URL = os.getenv("LLM_URL")  # expected to accept a prompt and return structured JSON or text
EMBEDDING_URL = os.getenv("EMBEDDING_URL")  # optional: remote embedding endpoint
EMBEDDING_DIMS = int(os.getenv("EMBEDDING_DIMS") or 0)
RESULT_SIZE = int(os.getenv("RESULT_SIZE", "5"))

if not ES_URL or not ES_API_KEY:
    raise RuntimeError("ES_URL and ES_API_KEY required in .env")

if not LLM_URL:
    raise RuntimeError("LLM_URL required in .env (endpoint to parse the user's query)")

# ---------------- Elasticsearch client ----------------
es = Elasticsearch(ES_URL, api_key=ES_API_KEY)

# Ensure index exists and mapping is appropriate (create if missing)
def ensure_index():
    if not es.indices.exists(index=INDEX_NAME):
        mapping = {
            "mappings": {
                "properties": {
                    "name": {"type": "text"},
                    "city": {"type": "keyword"},
                    "district": {"type": "keyword"},
                    "amenities": {"type": "keyword"},
                    "tags": {"type": "keyword"},
                    "rating": {"type": "float"},
                    "description": {"type": "text"},
                }
            }
        }
        if EMBEDDING_DIMS > 0:
            mapping["mappings"]["properties"]["embedding"] = {"type": "dense_vector", "dims": EMBEDDING_DIMS}
        es.indices.create(index=INDEX_NAME, body=mapping)
        print(f"Created index {INDEX_NAME} with mapping")

ensure_index()

# ---------------- Optional local embedder ----------------
_local_embedder = None
if EMBEDDING_URL is None and EMBEDDING_DIMS > 0:
    # Use sentence-transformers locally if embedding endpoint not provided
    try:
        _local_embedder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        print("Local embedder loaded")
    except Exception as e:
        print("Warning: could not load local embedder:", e)
        _local_embedder = None

# ---------------- FastAPI app ----------------
app = FastAPI(title="Hostel Search RAG", version="1.0")

# Request/response models
class SearchRequest(BaseModel):
    text: str
    size: Optional[int] = RESULT_SIZE

class SearchResult(BaseModel):
    id: str
    score: float
    source: Dict[str, Any]
    explanation: Optional[str] = None

class SearchResponse(BaseModel):
    query: str
    filters: Dict[str, Any]
    results: List[SearchResult]

# ---------------- Helpers ----------------
def call_llm_parse(user_text: str) -> Dict[str, Any]:
    """
    Send user query to LLM to parse into structured filters.
    The LLM should return JSON or plain text JSON-like output.
    Expected keys: city, district, amenities (list), tags (list), rating_min, keywords, vector_search (bool)
    """
    prompt = {
        "task": "parse_query",
        "text": user_text,
        "instructions": (
            "Return a JSON object with any of the fields: city, district, amenities (list), "
            "tags (list), rating_min (number), keywords (string), vector_search (bool). "
            "If none, return {}."
        )
    }
    try:
        r = requests.post(LLM_URL, json=prompt, timeout=20)
        r.raise_for_status()
        # the model may return JSON or a text blob; try to parse
        try:
            parsed = r.json()
            # If the LLM endpoint wraps response: {"filters": {...}} handle that too
            if isinstance(parsed, dict) and "filters" in parsed and isinstance(parsed["filters"], dict):
                return parsed["filters"]
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            # non-json; try to parse text as JSON
            text = r.text.strip()
            try:
                return json.loads(text)
            except Exception:
                # fallback: return empty
                return {}
    except requests.RequestException as e:
        # LLM parse failed — do best-effort naive parse: look for city words (very naive)
        print("LLM parse error:", e)
        return {}

def get_embedding(text: str) -> Optional[List[float]]:
    """
    Get embedding from remote EMBEDDING_URL or local model if configured.
    Remote expected to return {"embedding": [...]}.
    """
    if EMBEDDING_URL:
        try:
            r = requests.post(EMBEDDING_URL, json={"text": text}, timeout=20)
            r.raise_for_status()
            data = r.json()
            return data.get("embedding")
        except Exception as e:
            print("Embedding call failed:", e)
            return None
    elif _local_embedder:
        try:
            emb = _local_embedder.encode([text])[0].tolist()
            return emb
        except Exception as e:
            print("Local embedding failed:", e)
            return None
    else:
        return None

def build_es_query(filters: Dict[str, Any], text: str, use_vector: bool=False, vector: Optional[List[float]]=None, size: int=5):
    """
    Build an Elasticsearch query using must + filters. If use_vector=True and vector given,
    build a kNN-style query for Elasticsearch (8.x serverless API).
    """
    bool_q = {"must": [], "filter": []}

    # Keyword match
    if filters.get("keywords"):
        bool_q["must"].append({"match": {"description": {"query": filters["keywords"], "fuzziness": "AUTO"}}})
    else:
        # fallback: full text match on name/description
        bool_q["must"].append({"multi_match": {"query": text, "fields": ["name^2", "description"]}})

    # Exact/term filters
    if filters.get("city"):
        bool_q["filter"].append({"term": {"city": filters["city"]}})
    if filters.get("district"):
        bool_q["filter"].append({"term": {"district": filters["district"]}})
    if filters.get("amenities"):
        # amenities is a list -> use terms
        bool_q["filter"].append({"terms": {"amenities": filters["amenities"]}})
    if filters.get("tags"):
        bool_q["filter"].append({"terms": {"tags": filters["tags"]}})
    if filters.get("rating_min") is not None:
        bool_q["filter"].append({"range": {"rating": {"gte": filters["rating_min"]}}})

    # If vector search requested and we have a vector, use knn-style query body (Elasticsearch dense_vector)
    if use_vector and vector:
        body = {
            "size": size,
            "query": {
                "knn": {
                    "field": "embedding",
                    "query_vector": vector,
                    "k": size,
                    "num_candidates": size * 2
                }
            }
        }
        # We can also combine with filter via bool + script_score, but serverless knn may not accept bool wrapper.
        # For simplicity, apply filters post-hoc if necessary.
        return body
    else:
        body = {
            "size": size,
            "query": {"bool": bool_q}
        }
        return body

def apply_post_filters(hits: List[Dict[str, Any]], filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    If vector knn was used (which may not support complex filters), apply strict filters after retrieval.
    """
    def passes(hit):
        src = hit.get("_source", {})
        if filters.get("city") and src.get("city") != filters["city"]:
            return False
        if filters.get("district") and src.get("district") != filters["district"]:
            return False
        if filters.get("amenities"):
            a = src.get("amenities") or []
            if not set(filters["amenities"]).issubset(set(a)):
                return False
        if filters.get("tags"):
            t = src.get("tags") or []
            if not set(filters["tags"]).issubset(set(t)):
                return False
        if filters.get("rating_min") is not None:
            if (src.get("rating") or 0) < filters["rating_min"]:
                return False
        return True
    return [h for h in hits if passes(h)]

# ---------------- API endpoints ----------------
@app.post("/search", response_model=SearchResponse)
def search(req: SearchRequest):
    user_text = req.text
    size = req.size or RESULT_SIZE

    # 1) Ask LLM to parse the query into filters
    filters = call_llm_parse(user_text) or {}

    # LLM may indicate preferred vector search
    vector_search_flag = filters.get("vector_search", False)

    # 2) If vector search desired and embedding capability exists, get embedding
    vector = None
    if vector_search_flag and EMBEDDING_DIMS > 0:
        vector = get_embedding(user_text)
        if vector is None:
            # fallback to keyword search if embedding not available
            vector_search_flag = False

    # 3) Build ES query
    es_body = build_es_query(filters, user_text, use_vector=vector_search_flag, vector=vector, size=size)

    # 4) Execute query
    try:
        # Elasticsearch Python client supports .search(index=..., body=...)
        res = es.search(index=INDEX_NAME, body=es_body)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ES query failed: {str(e)}")

    hits = res.get("hits", {}).get("hits", [])

    # 5) If vector search used and filters exist, apply post-filters (because knn may not allow complex filters)
    if vector_search_flag and any(k in filters for k in ("city", "district", "amenities", "tags", "rating_min")):
        hits = apply_post_filters(hits, filters)

    # 6) Build SearchResult objects
    results = []
    for h in hits[:size]:
        r = SearchResult(
            id=h.get("_id"),
            score=float(h.get("_score") or 0.0),
            source=h.get("_source", {}),
            explanation=None
        )
        results.append(r)

    return SearchResponse(query=user_text, filters=filters, results=results)

@app.get("/health")
def health():
    return {"ok": True, "es": es.ping()}

# Optional: ingestion endpoint for adding docs quickly
class DocIn(BaseModel):
    id: Optional[str]
    name: str
    city: Optional[str]
    district: Optional[str]
    amenities: Optional[List[str]] = []
    tags: Optional[List[str]] = []
    rating: Optional[float] = None
    description: Optional[str] = None
    embedding: Optional[List[float]] = None

@app.post("/ingest")
def ingest(doc: DocIn):
    body = doc.dict()
    _id = body.pop("id", None)
    # remove None values
    body = {k: v for k, v in body.items() if v is not None}
    try:
        r = es.index(index=INDEX_NAME, id=_id, body=body)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Indexing failed: {e}")
    return {"result": r}

# ---------------- Run instructions ----------------
# Use: uvicorn app:app --host 0.0.0.0 --port 8000
# Example POST /search body: {"text": "I want a place in Paris with free breakfast", "size": 5}
