"""
One-time setup: creates the Atlas Vector Search index on the `knowledge`
collection. Run this once after MONGODB_URI is configured, before running
ingest_knowledge.py or starting the backend with RAG enabled.

Usage: python scripts/setup_vector_index.py
"""
import os
import sys

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.operations import SearchIndexModel

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv()

from rag import VECTOR_INDEX_NAME, EMBEDDING_DIM  # noqa: E402


def main():
    uri = os.getenv("MONGODB_URI")
    if not uri:
        print("[!] MONGODB_URI is not set. Add it to backend/.env first.")
        sys.exit(1)

    db_name = os.getenv("MONGODB_DB", "jarvis_tracking")
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    collection = client[db_name]["knowledge"]

    existing = list(collection.list_search_indexes())
    if any(idx.get("name") == VECTOR_INDEX_NAME for idx in existing):
        print(f"[=] Index '{VECTOR_INDEX_NAME}' already exists on {db_name}.knowledge — nothing to do.")
        return

    index_model = SearchIndexModel(
        definition={
            "fields": [
                {
                    "type": "vector",
                    "path": "embedding",
                    "numDimensions": EMBEDDING_DIM,
                    "similarity": "cosine",
                },
                {"type": "filter", "path": "source"},
            ]
        },
        name=VECTOR_INDEX_NAME,
        type="vectorSearch",
    )

    print(f"[*] Creating vector index '{VECTOR_INDEX_NAME}' on {db_name}.knowledge "
          f"(dim={EMBEDDING_DIM})...")
    collection.create_search_index(model=index_model)
    print("[+] Index creation requested. Atlas builds it asynchronously — "
          "it's usually ready within a minute or two. Check status in the "
          "Atlas UI under Search & Vector Search if retrieval returns "
          "nothing at first.")


if __name__ == "__main__":
    main()
