from __future__ import annotations

import chromadb

from config import CHROMA_COLLECTION_NAME, CHROMA_HOST, CHROMA_PORT
from mongo_service import get_all_hotels_for_indexing, get_hotels_by_ids


def get_chroma_collection():
    # TODO: se connecter avec chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    # et retourner get_or_create_collection(name=CHROMA_COLLECTION_NAME, metadata={"hnsw:space": "cosine"})
    raise NotImplementedError("get_chroma_collection non implémenté")


def sync_hotels_to_chroma(force_reindex: bool = False) -> int:
    # TODO: récupérer les hôtels via get_all_hotels_for_indexing() et les indexer par lots de 100
    # avec collection.upsert(ids=..., documents=..., metadatas=...)
    # métadonnées utiles : ville, prix_min, etoiles, note_moyenne, nom
    raise NotImplementedError("sync_hotels_to_chroma non implémenté")


def search_by_description(
    query_text: str,
    n_results: int = 5,
    ville: str | None = None,
    prix_max: float | None = None,
) -> list[dict]:
    # TODO: interroger collection.query(query_texts=[query_text], n_results=n_results, where=where),
    # enrichir les hotel_id via get_hotels_by_ids(hotel_ids) et ajouter score_similarite = round(1 - distance, 3)
    raise NotImplementedError("search_by_description non implémenté")


if __name__ == "__main__":
    client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    print("ChromaDB heartbeat:", client.heartbeat())
