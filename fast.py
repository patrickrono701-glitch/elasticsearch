import os
import sys
from dotenv import load_dotenv
from elasticsearch import Elasticsearch
from sentence_transformers import SentenceTransformer

# ----------------------------
# Load environment variables
# ----------------------------
load_dotenv()

ES_URL = os.getenv("ES_URL")
ES_API_KEY = os.getenv("ES_API_KEY")
INDEX_NAME = os.getenv("INDEX_NAME", "hostels")

if not ES_URL or not ES_API_KEY:
    raise RuntimeError("ES_URL or ES_API_KEY missing in .env")

# ----------------------------
# Connect to Elasticsearch
# ----------------------------
es = Elasticsearch(
    ES_URL,
    api_key=ES_API_KEY,
    verify_certs=True
)
print("🔗 Connected to Elasticsearch!")

# ----------------------------
# Load embedding model (optional for semantic search)
# ----------------------------
print("🔄 Loading embedding model...")
model = SentenceTransformer("all-MiniLM-L6-v2")

# ----------------------------
# Terminal-based conversational search
# ----------------------------
def search_hostels(query_text):
    """Search Elasticsearch index for hostels based on query_text."""
    
    # Simple keyword-based search for now (can integrate embedding-based search later)
    es_query = {
        "query": {
            "multi_match": {
                "query": query_text,
                "fields": ["name^3", "city^2", "tags", "amenities", "description"]
            }
        }
    }

    try:
        response = es.search(index=INDEX_NAME, body=es_query, size=5)
    except Exception as e:
        print(f"⚠️ Search error: {e}")
        return []

    hits = response.get("hits", {}).get("hits", [])
    return hits

def print_results(hits):
    if not hits:
        print("⚠️ No results found for your query.\n")
        return

    print("\n✅ Top results:\n")
    for i, hit in enumerate(hits, start=1):
        src = hit["_source"]
        print(f"{i}. {src.get('name','N/A')} ({src.get('city','Unknown')})")
        print(f"   ⭐ Rating: {src.get('rating','N/A')}")
        print(f"   🏷️ Tags: {src.get('tags','N/A')}")
        print(f"   🛎️ Amenities: {src.get('amenities','N/A')}")
        print(f"   📖 {src.get('description','')[:200]}...\n")

# ----------------------------
# Interactive loop
# ----------------------------
print("🔍 Ask about hostels (type 'exit' to quit):")
while True:
    query_text = input(">> ").strip()
    if query_text.lower() in ["exit", "quit"]:
        print("👋 Exiting search.")
        sys.exit(0)

    hits = search_hostels(query_text)
    print_results(hits)
