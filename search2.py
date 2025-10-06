import os
import sys
from dotenv import load_dotenv
from elasticsearch import Elasticsearch

# Load environment variables
load_dotenv()

ES_URL = os.getenv("ES_URL")
ES_API_KEY = os.getenv("ES_API_KEY")
INDEX_NAME = "hostels"

if not ES_URL:
    raise RuntimeError("Missing ES_URL in .env file")

# Connect to Elasticsearch
es = Elasticsearch(ES_URL, api_key=ES_API_KEY, verify_certs=True)

print("🔗 Connected to Elasticsearch!")

# Interactive query loop
while True:
    query_text = input("\n🔍 Enter your city/state (or type 'exit' to quit): ").strip()
    if query_text.lower() in ["exit", "quit"]:
        print("👋 Exiting search.")
        sys.exit(0)

    # Elasticsearch keyword search on city field
    es_query = {
        "size": 5,
        "query": {
            "match": {
                "city": query_text  # only matches the city field
            }
        },
        "_source": ["name", "city", "amenities", "tags", "rating", "description"]
    }

    response = es.search(index=INDEX_NAME, body=es_query)
    hits = response["hits"]["hits"]

    if not hits:
        print(f"⚠️ No hostels found in '{query_text}'.")
    else:
        print(f"\n✅ Hostels in '{query_text}':")
        for i, hit in enumerate(hits, start=1):
            src = hit["_source"]
            print(f"\n{i}. {src.get('name','N/A')} ({src.get('city','Unknown')})")
            print(f"   ⭐ Rating: {src.get('rating','N/A')}")
            print(f"   🏷️ Tags: {src.get('tags','N/A')}")
            print(f"   🛎️ Amenities: {src.get('amenities','N/A')}")
            print(f"   📖 {src.get('description','')[:200]}...")
