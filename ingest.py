import os
import pandas as pd
from elasticsearch import Elasticsearch, helpers
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

ES_URL = os.getenv("ES_URL", "https://my-elasticsearch-project-d34d60.es.us-central1.gcp.elastic.cloud:443")
ES_API_KEY = os.getenv("ES_API_KEY", "YOUR_API_KEY")
INDEX_NAME = "hostels"

# Connect to Elasticsearch
es_client = Elasticsearch(
    ES_URL,
    api_key=ES_API_KEY
)

# Load embedding model (MiniLM is light & 384 dimensions)
print("🔄 Loading embedding model...")
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

# Load dataset
df = pd.read_csv("hostels.csv")

# Generate embeddings for description field
print("🔄 Generating embeddings...")
df["embedding"] = df["description"].apply(lambda x: model.encode(x).tolist())

# Prepare documents for bulk upload
def doc_generator(df):
    for _, row in df.iterrows():
        yield {
            "_index": INDEX_NAME,
            "_source": {
                "name": row["name"],
                "description": row["description"],
                "city": row["city"],
                "district": row["district"],
                "amenities": row["amenities"],
                "tags": row["tags"],
                "rating": float(row["rating"]),
                "embedding": row["embedding"]
            }
        }

# Bulk insert into Elasticsearch
print("🔄 Uploading documents to Elasticsearch...")
helpers.bulk(es_client, doc_generator(df))
print("✅ Ingestion complete! Documents indexed into:", INDEX_NAME)
