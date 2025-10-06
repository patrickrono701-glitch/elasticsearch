import os
import sys
import pandas as pd
from dotenv import load_dotenv
from elasticsearch import Elasticsearch
from sentence_transformers import SentenceTransformer

# Load environment variables
load_dotenv()

ES_URL = os.getenv("ES_URL")
ES_API_KEY = os.getenv("ES_API_KEY")
ES_USER = os.getenv("ES_USER")
ES_PASS = os.getenv("ES_PASS")
INDEX_NAME = "hostels"

if not ES_URL:
    raise RuntimeError("Missing ES_URL in .env file")

# Connect to Elasticsearch
if ES_API_KEY:
    es = Elasticsearch(
        ES_URL,
        api_key=ES_API_KEY,
        verify_certs=True
    )
else:
    if not (ES_USER and ES_PASS):
        raise RuntimeError("Provide ES_API_KEY or ES_USER + ES_PASS in .env")
    es = Elasticsearch(
        ES_URL,
        basic_auth=(ES_USER, ES_PASS),
        verify_certs=True
    )

print("🔗 Connected to Elasticsearch!")

# Load embedding model
print("🔄 Loading embedding model...")
model = SentenceTransformer("all-MiniLM-L6-v2")

# Interactive query loop
while True:
    query_text = input("\n🔍 Enter your search query (or type 'exit' to quit): ").strip()
    if query_text.lower() in ["exit", "quit"]:
        print("👋 Exiting search.")
        sys.exit(0)

    # Create embedding
    print("🔄 Generating embedding for query...")
    query_vector = model.encode(query_text).tolist()

    # Vector search query
    search_query = {
        "field": "embedding",
        "query_vector": query_vector,
        "k": 5,  # top 5 results
        "num_candidates": 50
    }

    response = es.search(
        index=INDEX_NAME,
        knn=search_query,
        source=["name", "city", "amenities", "tags", "rating", "description"]
    )

    hits = response["hits"]["hits"]

    if not hits:
        print("⚠️ No results found.")
    else:
        print("\n✅ Top results:")
        for i, hit in enumerate(hits, start=1):
            src = hit["_source"]
            print(f"\n{i}. {src.get('name','N/A')} ({src.get('city','Unknown')})")
            print(f"   ⭐ Rating: {src.get('rating','N/A')}")
            print(f"   🏷️ Tags: {src.get('tags','N/A')}")
            print(f"   🛎️ Amenities: {src.get('amenities','N/A')}")
            print(f"   📖 {src.get('description','')[:200]}...")
