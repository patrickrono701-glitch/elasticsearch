import os
import sys
from dotenv import load_dotenv
from elasticsearch import Elasticsearch, NotFoundError

# -----------------------------
# Load environment variables
# -----------------------------
load_dotenv()

ES_URL = os.getenv("ES_URL")
ES_API_KEY = os.getenv("ES_API_KEY")   # format: ID:API_KEY
INDEX_NAME = os.getenv("INDEX_NAME")     # e.g., "embalming"

if not ES_URL or not ES_API_KEY or not INDEX_NAME:
    raise RuntimeError("Missing ES_URL, ES_API_KEY, or ES_INDEX in .env")

# -----------------------------
# Split API key into ID and Key
# -----------------------------
try:
    api_id, api_key = ES_API_KEY.strip().split(":")
except ValueError:
    raise RuntimeError("ES_API_KEY must be in format ID:API_KEY")

# -----------------------------
# Connect to Elasticsearch using API key
# -----------------------------
try:
    es = Elasticsearch(
        ES_URL,
        api_key=(api_id, api_key),
        verify_certs=True
    )
    # Test connection
    info = es.info()
    print(f"✅ Connected to cluster: {info['cluster_name']}")
except Exception as e:
    raise RuntimeError(f"❌ Could not connect: {e}")

# -----------------------------
# Interactive search loop
# -----------------------------
while True:
    query = input("\n🔍 Enter search term (or 'exit'): ").strip()
    if query.lower() in ["exit", "quit"]:
        print("👋 Exiting")
        sys.exit(0)

    es_query = {
        "size": 5,
        "query": {
            "multi_match": {
                "query": query,
                "fields": ["Item", "Brand", "Category"]  # search across all CSV fields
            }
        },
        "_source": ["Brand", "Category", "Item"]
    }

    try:
        resp = es.search(index=INDEX_NAME, body=es_query)
        hits = resp["hits"]["hits"]
    except NotFoundError:
        print(f"⚠️ Index '{INDEX_NAME}' does not exist.")
        continue
    except Exception as e:
        print(f"❌ Search failed: {e}")
        continue

    if not hits:
        print(f"⚠️ No results found for '{query}'.")
    else:
        print(f"\n✅ Top results for '{query}':")
        for i, hit in enumerate(hits, 1):
            src = hit["_source"]
            print(f"{i}. {src.get('Item','N/A')} (Brand: {src.get('Brand','N/A')}, Category: {src.get('Category','N/A')})")
