from config import VILLES
from mongo_service import (
    get_database_stats,
    query_1_filtered_hotels,
    query_2_city_stats_aggregation,
)
from redis_service import book_room_safely, demo_concurrent_reservations, get_hotels_by_city_cached
from chroma_service import search_by_description, sync_hotels_to_chroma


def menu_recherche_ville() -> None:
    print(f"\nVilles disponibles : {', '.join(VILLES)}")
    ville = input("Ville (défaut: Agadir) : ").strip() or "Agadir"
    date_debut = input("Date d'arrivée YYYY-MM-DD (Entrée pour ignorer) : ").strip() or None
    date_fin = input("Date de départ YYYY-MM-DD (Entrée pour ignorer) : ").strip() or None

    reponse = get_hotels_by_city_cached(ville=ville, date_debut=date_debut, date_fin=date_fin)
    hotels = reponse["data"]
    print(
        f"\nSource: {reponse['source']} | Temps: {reponse['duration_ms']} ms "
        f"| TTL: {reponse['ttl']}s | {len(hotels)} hôtels trouvés"
    )
    for h in hotels[:8]:
        print(
            f"  [{h['_id']}] {h['nom']} ({h['etoiles']}*) | Note {h['note_moyenne']}/5 "
            f"| Dès {h['prix_min']:.0f} EUR ({h['nb_chambres_dispo']} ch. dispo)"
        )


def menu_recherche_description() -> None:
    try:
        nb_index = sync_hotels_to_chroma(force_reindex=False)
        print(f"\nCollection ChromaDB prête ({nb_index} hôtels indexés).")
        query = (
            input("Description recherchée (défaut: hôtel calme près de la mer) : ").strip()
            or "hôtel calme près de la mer"
        )
        ville = input("Filtrer par ville (Entrée pour toutes) : ").strip() or None
        resultats = search_by_description(query_text=query, n_results=5, ville=ville)
        print(f"\nTop {len(resultats)} résultats :")
        for h in resultats:
            score = h.get("score_similarite", "N/A")
            print(f"  [{h['_id']}] {h['nom']} ({h['ville']}) | Score: {score} | Dès {h['prix_min']:.0f} EUR")
            print(f"    {h['description']}")
    except NotImplementedError as exc:
        print(f"\nModule ChromaDB non encore implémenté : {exc}")


def menu_reserver_chambre() -> None:
    client_nom = input("\nNom du client (défaut: Reda Elmor) : ").strip() or "Reda Elmor"
    hotel_id = input("ID hôtel (défaut: H0001) : ").strip() or "H0001"
    room_id = input("ID chambre (défaut: R0001_01) : ").strip() or "R0001_01"
    date_debut = input("Date d'arrivée YYYY-MM-DD (défaut: 2026-11-10) : ").strip() or "2026-11-10"
    date_fin = input("Date de départ YYYY-MM-DD (défaut: 2026-11-14) : ").strip() or "2026-11-14"

    res = book_room_safely(
        client_nom=client_nom,
        hotel_id=hotel_id,
        room_id=room_id,
        date_debut=date_debut,
        date_fin=date_fin,
    )
    if res.get("success"):
        r = res["reservation"]
        print(
            f"Réservation confirmée : {r['_id']} | Chambre {r['room_id']} "
            f"| {r['nb_nuits']} nuits | Total: {r['prix_total']} EUR"
        )
    else:
        print(f"Réservation refusée : {res.get('error')}")


def menu_demo_concurrence() -> None:
    print("\nTest de 2 réservations simultanées sur la même chambre...")
    try:
        rapports = demo_concurrent_reservations()
        for item in rapports:
            print(" ", item)
    except NotImplementedError as exc:
        print(f"Démo concurrence non encore implémentée : {exc}")


def menu_statistiques() -> None:
    stats = get_database_stats()
    print("\nCollections MongoDB :", stats)
    print("\nStatistiques par ville :")
    for row in query_2_city_stats_aggregation():
        print(
            f"  {row['ville']:<13} : {row['nb_hotels']} hôtels | Note {row['note_moyenne_avis']}/5 "
            f"| {row['total_reservations']} réservations | CA {row['chiffre_affaires_eur']:,.0f} EUR"
        )
    agadir_top = query_1_filtered_hotels("Agadir", 100.0, 4.0)
    print(f"\nHôtels à Agadir (< 100 EUR et note >= 4.0) : {len(agadir_top)}")


def main() -> None:
    while True:
        print("\nRESERVHOTEL - Menu principal")
        print("  1. Rechercher les hôtels d'une ville")
        print("  2. Rechercher par description (ChromaDB)")
        print("  3. Réserver une chambre")
        print("  4. Démontrer 2 réservations simultanées")
        print("  5. Statistiques des bases")
        print("  0. Quitter")
        choix = input("\nChoix : ").strip()

        if choix == "1":
            menu_recherche_ville()
        elif choix == "2":
            menu_recherche_description()
        elif choix == "3":
            menu_reserver_chambre()
        elif choix == "4":
            menu_demo_concurrence()
        elif choix == "5":
            menu_statistiques()
        elif choix == "0":
            break
        else:
            print("Choix invalide.")


if __name__ == "__main__":
    main()
