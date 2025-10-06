import os
from flask import Flask, request, jsonify
from elasticsearch import Elasticsearch
from dotenv import load_dotenv

# Load .env
load_dotenv()

ES_URL = os.getenv("ES_URL")
ES_API_KEY = os.getenv("ES_API_KEY")
INDEX_NAME = "addresses"

if not ES_URL or not ES_API_KEY:
    raise ValueError("❌ Missing ES_URL or ES_API_KEY in .env")

client = Elasticsearch(
    ES_URL,
    api_key=ES_API_KEY
)

app = Flask(__name__)

@app.route("/search", methods=["GET"])
def search():
    query = request.args.get("q", "")

    body = {
        "size": 10,
        "query": {
            "multi_match": {
                "query": query,
                "fields": ["address^3", "city", "state", "zip"],
                "fuzziness": "AUTO"
            }
        }
    }

    resp = client.search(index=INDEX_NAME, body=body)
    results = [hit["_source"] for hit in resp["hits"]["hits"]]
    return jsonify(results)

if __name__ == "__main__":
    app.run(debug=True)
