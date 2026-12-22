"""Persistent vector store (ChromaDB). Cosine space: distance = 1 - cosine similarity."""
from __future__ import annotations

import chromadb

COLLECTION = "mednova_policies"


def get_collection(path: str, reset: bool = False):
    client = chromadb.PersistentClient(path=path)
    if reset:
        try:
            client.delete_collection(COLLECTION)
        except Exception:  # noqa: BLE001 - collection did not exist
            pass
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
