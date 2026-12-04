from __future__ import annotations

import chromadb

from config import CHROMA_COLLECTION_NAME, CHROMA_HOST, CHROMA_PORT, VILLES
from mongo_service import get_all_hotels_for_indexing, get_hotels_by_ids

_chroma_client: chromadb.ClientAPI | None = None
_VILLES_NORMALISEES = {v.lower(): v for v in VILLES}


def get_chroma_collection():
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    return _chroma_client.get_or_create_collection(
        name=CHROMA_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def sync_hotels_to_chroma(force_reindex: bool = False) -> int:
    collection = get_chroma_collection()
    existing_count = collection.count()
    if existing_count >= 500 and not force_reindex:
        return existing_count

    hotels = get_all_hotels_for_indexing()
    if not hotels:
        return 0

    batch_size = 100
    for start in range(0, len(hotels), batch_size):
        batch = hotels[start : start + batch_size]
        collection.upsert(
            ids=[h["_id"] for h in batch],
            documents=[h["description"] for h in batch],
            metadatas=[
                {
                    "ville": str(h["ville"]),
                    "prix_min": float(h["prix_min"]),
                    "etoiles": int(h["etoiles"]),
                    "note_moyenne": float(h["note_moyenne"]),
                    "nom": str(h["nom"]),
                }
                for h in batch
            ],
        )
    return collection.count()


def search_by_description(
    query_text: str,
    n_results: int = 5,
    ville: str | None = None,
    prix_max: float | None = None,
) -> list[dict]:
    if not query_text or not query_text.strip():
        return []

    collection = get_chroma_collection()
    total = collection.count()
    if total == 0:
        return []

    conditions: list[dict] = []
    if ville and ville.strip():
        ville_clean = _VILLES_NORMALISEES.get(ville.strip().lower(), ville.strip())
        conditions.append({"ville": ville_clean})
    if prix_max is not None:
        conditions.append({"prix_min": {"$lte": float(prix_max)}})

    where: dict | None = None
    if len(conditions) == 1:
        where = conditions[0]
    elif len(conditions) > 1:
        where = {"$and": conditions}

    res = collection.query(
        query_texts=[query_text.strip()],
        n_results=min(n_results, total),
        where=where,
        include=["distances"],
    )

    ids_list = res.get("ids") or []
    distances_list = res.get("distances") or []
    if not ids_list or not ids_list[0]:
        return []

    hotel_ids = ids_list[0]
    distances = distances_list[0] if distances_list else [1.0] * len(hotel_ids)
    score_by_id = {
        hid: round(1.0 - float(dist), 3)
        for hid, dist in zip(hotel_ids, distances)
    }

    hotels = get_hotels_by_ids(hotel_ids)
    for hotel in hotels:
        hotel["score_similarite"] = score_by_id.get(hotel["_id"], 0.0)
    return hotels


def _afficher_resultats(titre: str, resultats: list[dict]) -> None:
    print(f"{titre} -> {len(resultats)} résultats :")
    for h in resultats:
        print(
            f"  [{h['_id']}] {h['nom']} ({h['ville']}, {h['etoiles']}*) | "
            f"Score: {h['score_similarite']} | Dès {h['prix_min']:.0f} EUR"
        )
        print(f"    {h['description']}")


if __name__ == "__main__":
    nb_indexes = sync_hotels_to_chroma(force_reindex=False)
    print(f"ChromaDB prêt : {nb_indexes} hôtels indexés dans '{CHROMA_COLLECTION_NAME}'.\n")

    _afficher_resultats(
        "[Recherche sémantique] 'hôtel calme près de la mer'",
        search_by_description("hôtel calme près de la mer", n_results=5),
    )
    print()
    _afficher_resultats(
        "[Recherche hybride] 'idéal pour famille avec piscine' (ville=Marrakech)",
        search_by_description("idéal pour famille avec piscine", n_results=5, ville="Marrakech"),
    )
