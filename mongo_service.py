from __future__ import annotations

import re
import time
import uuid
from datetime import date, datetime
from pymongo import MongoClient
from pymongo.database import Database

from config import MONGO_DB_NAME, MONGO_URI

_client: MongoClient | None = None


def get_db() -> Database:
    global _client
    if _client is None:
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    return _client[MONGO_DB_NAME]


def get_booked_room_ids(
    date_debut: str,
    date_fin: str,
    ville: str | None = None,
    hotel_id: str | None = None,
) -> set[str]:
    # Chevauchement d'intervalles : debut_existant < fin_demandee ET fin_existante > debut_demandee
    db = get_db()
    filtre: dict = {
        "statut": "CONFIRMEE",
        "date_debut": {"$lt": date_fin},
        "date_fin": {"$gt": date_debut},
    }
    if ville:
        filtre["ville"] = {"$regex": f"^{re.escape(ville.strip())}$", "$options": "i"}
    if hotel_id:
        filtre["hotel_id"] = hotel_id

    docs = db.reservations.find(filtre, {"room_id": 1, "_id": 0})
    return {doc["room_id"] for doc in docs}


def search_hotels_by_city(
    ville: str,
    date_debut: str | None = None,
    date_fin: str | None = None,
) -> list[dict]:
    db = get_db()
    ville_regex = {"$regex": f"^{re.escape(ville.strip())}$", "$options": "i"}

    hotels = list(
        db.hotels.find({"ville": ville_regex}).sort([("note_moyenne", -1), ("prix_min", 1)])
    )
    if not hotels:
        return []

    rooms = list(db.rooms.find({"ville": ville_regex, "disponible": True}).sort("prix_nuit", 1))

    booked_ids: set[str] = set()
    if date_debut and date_fin:
        booked_ids = get_booked_room_ids(date_debut=date_debut, date_fin=date_fin, ville=ville)

    rooms_by_hotel: dict[str, list[dict]] = {}
    for room in rooms:
        if room["_id"] not in booked_ids:
            rooms_by_hotel.setdefault(room["hotel_id"], []).append(room)

    resultats = []
    for hotel in hotels:
        chambres_dispo = rooms_by_hotel.get(hotel["_id"], [])
        if date_debut and date_fin and not chambres_dispo:
            continue
        resultats.append(
            {
                **hotel,
                "nb_chambres_dispo": len(chambres_dispo),
                "chambres_disponibles": chambres_dispo,
            }
        )

    return resultats


def get_available_rooms(hotel_id: str, date_debut: str, date_fin: str) -> list[dict]:
    db = get_db()
    booked_ids = get_booked_room_ids(date_debut=date_debut, date_fin=date_fin, hotel_id=hotel_id)
    rooms = list(db.rooms.find({"hotel_id": hotel_id, "disponible": True}).sort("prix_nuit", 1))
    return [r for r in rooms if r["_id"] not in booked_ids]


def get_hotels_by_ids(hotel_ids: list[str]) -> list[dict]:
    if not hotel_ids:
        return []
    db = get_db()
    docs = list(db.hotels.find({"_id": {"$in": hotel_ids}}))
    docs_map = {doc["_id"]: doc for doc in docs}

    # Conserve l'ordre des IDs renvoyés par ChromaDB
    ordered_hotels = []
    for hid in hotel_ids:
        if hid in docs_map:
            hotel_doc = dict(docs_map[hid])
            hotel_doc["avis_recents"] = list(
                db.reviews.find({"hotel_id": hid}, {"_id": 0, "auteur": 1, "note": 1, "commentaire": 1})
                .sort("date_avis", -1)
                .limit(2)
            )
            ordered_hotels.append(hotel_doc)
    return ordered_hotels


def get_all_hotels_for_indexing() -> list[dict]:
    db = get_db()
    return list(
        db.hotels.find(
            {},
            {
                "_id": 1,
                "nom": 1,
                "ville": 1,
                "description": 1,
                "prix_min": 1,
                "etoiles": 1,
                "note_moyenne": 1,
                "categorie": 1,
            },
        )
    )


def create_reservation_in_mongo(
    client_nom: str,
    hotel_id: str,
    room_id: str,
    date_debut: str,
    date_fin: str,
) -> dict:
    db = get_db()

    try:
        d_in = date.fromisoformat(date_debut)
        d_out = date.fromisoformat(date_fin)
    except ValueError:
        return {"success": False, "error": "Format de date invalide (attendu : YYYY-MM-DD)."}

    nb_nuits = (d_out - d_in).days
    if nb_nuits <= 0:
        return {"success": False, "error": "La date de départ doit être postérieure à la date d'arrivée."}

    room = db.rooms.find_one({"_id": room_id, "hotel_id": hotel_id})
    if not room:
        return {"success": False, "error": f"Chambre '{room_id}' introuvable pour l'hôtel '{hotel_id}'."}

    conflit = db.reservations.find_one(
        {
            "room_id": room_id,
            "statut": "CONFIRMEE",
            "date_debut": {"$lt": date_fin},
            "date_fin": {"$gt": date_debut},
        }
    )
    if conflit:
        return {
            "success": False,
            "error": (
                f"Chambre {room_id} déjà réservée du {conflit['date_debut']} au {conflit['date_fin']} "
                f"(Réf: {conflit['_id']})."
            ),
        }

    reservation_doc = {
        "_id": f"RES_{uuid.uuid4().hex[:8].upper()}",
        "hotel_id": hotel_id,
        "ville": room["ville"],
        "room_id": room_id,
        "client_nom": client_nom.strip(),
        "date_debut": date_debut,
        "date_fin": date_fin,
        "nb_nuits": nb_nuits,
        "prix_total": round(nb_nuits * float(room["prix_nuit"]), 2),
        "statut": "CONFIRMEE",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }

    db.reservations.insert_one(reservation_doc)
    return {"success": True, "reservation": reservation_doc}


def get_database_stats() -> dict:
    db = get_db()
    return {
        "hotels": db.hotels.count_documents({}),
        "rooms": db.rooms.count_documents({}),
        "reviews": db.reviews.count_documents({}),
        "reservations": db.reservations.count_documents({}),
    }


def query_1_filtered_hotels(
    ville: str = "Agadir",
    prix_max: float = 100.0,
    note_min: float = 4.0,
) -> list[dict]:
    db = get_db()
    pipeline = [
        {
            "$match": {
                "ville": {"$regex": f"^{re.escape(ville.strip())}$", "$options": "i"},
                "note_moyenne": {"$gte": note_min},
                "prix_min": {"$lt": prix_max},
            }
        },
        {
            "$lookup": {
                "from": "rooms",
                "let": {"hid": "$_id"},
                "pipeline": [
                    {
                        "$match": {
                            "$expr": {"$eq": ["$hotel_id", "$$hid"]},
                            "disponible": True,
                            "prix_nuit": {"$lt": prix_max},
                        }
                    },
                    {"$sort": {"prix_nuit": 1}},
                ],
                "as": "chambres_eligibles",
            }
        },
        {"$match": {"chambres_eligibles.0": {"$exists": True}}},
        {
            "$project": {
                "_id": 1,
                "nom": 1,
                "ville": 1,
                "etoiles": 1,
                "note_moyenne": 1,
                "prix_min": 1,
                "nb_chambres_moins_100": {"$size": "$chambres_eligibles"},
            }
        },
        {"$sort": {"note_moyenne": -1, "prix_min": 1}},
    ]
    return list(db.hotels.aggregate(pipeline))


def query_2_city_stats_aggregation() -> list[dict]:
    db = get_db()

    avis_par_ville = {
        doc["_id"]: doc
        for doc in db.reviews.aggregate(
            [
                {
                    "$group": {
                        "_id": "$ville",
                        "note_moyenne_avis": {"$avg": "$note"},
                        "nb_avis": {"$sum": 1},
                    }
                }
            ]
        )
    }

    res_stats = list(
        db.reservations.aggregate(
            [
                {"$match": {"statut": "CONFIRMEE"}},
                {
                    "$group": {
                        "_id": "$ville",
                        "total_reservations": {"$sum": 1},
                        "chiffre_affaires_eur": {"$sum": "$prix_total"},
                        "duree_moyenne_nuits": {"$avg": "$nb_nuits"},
                    }
                },
                {"$sort": {"total_reservations": -1}},
            ]
        )
    )

    nb_hotels_ville = {
        doc["_id"]: doc["nb_hotels"]
        for doc in db.hotels.aggregate([{"$group": {"_id": "$ville", "nb_hotels": {"$sum": 1}}}])
    }

    rapport = []
    for item in res_stats:
        ville = item["_id"]
        info_avis = avis_par_ville.get(ville, {})
        rapport.append(
            {
                "ville": ville,
                "nb_hotels": nb_hotels_ville.get(ville, 0),
                "note_moyenne_avis": round(info_avis.get("note_moyenne_avis", 0.0), 2),
                "nb_avis": info_avis.get("nb_avis", 0),
                "total_reservations": item["total_reservations"],
                "duree_moyenne_nuits": round(item["duree_moyenne_nuits"], 1),
                "chiffre_affaires_eur": round(item["chiffre_affaires_eur"], 2),
            }
        )
    return rapport


def run_demo() -> None:
    stats = get_database_stats()
    print(
        f"MongoDB: {stats['hotels']} hôtels | {stats['rooms']} chambres | "
        f"{stats['reviews']} avis | {stats['reservations']} réservations\n"
    )

    t0 = time.perf_counter()
    resultats_q1 = query_1_filtered_hotels(ville="Agadir", prix_max=100.0, note_min=4.0)
    dt1 = (time.perf_counter() - t0) * 1000
    print(f"[Requête 1] Agadir, chambre < 100 EUR, note >= 4.0 : {len(resultats_q1)} résultats ({dt1:.2f} ms)")
    for h in resultats_q1[:5]:
        print(
            f"  [{h['_id']}] {h['nom']} ({h['etoiles']}*) | Note: {h['note_moyenne']}/5 "
            f"| Dès {h['prix_min']:.0f} EUR ({h['nb_chambres_moins_100']} ch. < 100 EUR)"
        )

    t0 = time.perf_counter()
    resultats_q2 = query_2_city_stats_aggregation()
    dt2 = (time.perf_counter() - t0) * 1000
    print(f"\n[Requête 2] Agrégation par ville ({dt2:.2f} ms) :")
    print(f"{'Ville':<14} | {'Hôtels':>6} | {'Note Moy.':>9} | {'Avis':>6} | {'Réserv.':>7} | {'CA Cumulé (EUR)':>15}")
    for row in resultats_q2:
        print(
            f"{row['ville']:<14} | {row['nb_hotels']:>6} | "
            f"{row['note_moyenne_avis']:>7.2f}/5 | {row['nb_avis']:>6} | "
            f"{row['total_reservations']:>7} | {row['chiffre_affaires_eur']:>13,.2f}"
        )

    print("\n[Test anti-chevauchement MongoDB]")
    res1 = create_reservation_in_mongo("Client Test A", "H0001", "R0001_01", "2027-08-10", "2027-08-15")
    res2 = create_reservation_in_mongo("Client Test B", "H0001", "R0001_01", "2027-08-12", "2027-08-16")
    print(f"  1er essai (10->15 août) : {'OK ' + res1['reservation']['_id'] if res1['success'] else res1['error']}")
    print(f"  2e  essai (12->16 août) : {'OK' if res2['success'] else 'BLOQUÉ -> ' + res2['error']}")

    if res1.get("success"):
        get_db().reservations.delete_one({"_id": res1["reservation"]["_id"]})


if __name__ == "__main__":
    run_demo()
