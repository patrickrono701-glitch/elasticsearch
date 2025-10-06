import os
from elasticsearch import Elasticsearch, helpers
from dotenv import load_dotenv

# Load .env
load_dotenv()
ES_URL = os.getenv("ES_URL")
ES_API_KEY = os.getenv("ES_API_KEY")

client = Elasticsearch(
    ES_URL,
    api_key=ES_API_KEY
)

INDEX_NAME = "addresses"

# Define index with analyzers for synonyms
index_body = {
    "settings": {
        "analysis": {
            "filter": {
                "street_synonyms": {
                    "type": "synonym",
                    "synonyms": [
                        "st, st., street",
                        "rd, rd., road",
                        "ave, ave., avenue",
                        "blvd, blvd., boulevard",
                        "ln, ln., lane",
                        "dr, dr., drive",
                        "ct, ct., court",
                        "pl, pl., place",
                        "w, w., west",
                        "e, e., east",
                        "n, n., north",
                        "s, s., south"
                    ]
                }
            },
            "analyzer": {
                "address_analyzer": {
                    "tokenizer": "standard",
                    "filter": ["lowercase", "street_synonyms"]
                }
            }
        }
    },
    "mappings": {
        "properties": {
            "address": {
                "type": "text",
                "analyzer": "address_analyzer"
            }
        }
    }
}

# Delete existing index
if client.indices.exists(index=INDEX_NAME):
    client.indices.delete(index=INDEX_NAME)

# Create new index
client.indices.create(index=INDEX_NAME, body=index_body)
print(f"✅ Created index: {INDEX_NAME}")

# Sample addresses
addresses = [
    "1222 Golf Ln, Wheaton, IL",
    "1222 W Golf Rd, Libertyville, IL",
    "1222 Golf View Dr, Mondovi, WI",
    "1222 Golf Club, Wheaton, IL",
    "1000 West Main St, Chicago, IL",
    "250 E Lake Shore Dr, Chicago, IL"
]

# Bulk insert
actions = [
    {"_index": INDEX_NAME, "_source": {"address": addr}}
    for addr in addresses
]
helpers.bulk(client, actions)

print("✅ Inserted sample addresses")
