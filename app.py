from datetime import date, timedelta
import streamlit as st

from config import VILLES
from mongo_service import (
    get_available_rooms,
    get_database_stats,
    query_1_filtered_hotels,
    query_2_city_stats_aggregation,
)
from redis_service import book_room_safely, demo_concurrent_reservations, get_hotels_by_city_cached
from chroma_service import search_by_description, sync_hotels_to_chroma

st.set_page_config(
    page_title="Réservation hôtelière",
    page_icon=":material/hotel:",
    layout="wide",
)

st.title("Réservation hôtelière", icon=":material/hotel:")
st.markdown(
    "Un site de recherche et de réservation de chambres d'hôtel. "
    "Parcourez les établissements par ville, décrivez l'ambiance souhaitée ou réservez votre séjour en ligne."
)

stats = get_database_stats()
col_m1, col_m2, col_m3, col_m4 = st.columns(4)
col_m1.metric("Hôtels référencés", f"{stats['hotels']:,}".replace(",", " "), border=True)
col_m2.metric("Chambres", f"{stats['rooms']:,}".replace(",", " "), border=True)
col_m3.metric("Avis clients", f"{stats['reviews']:,}".replace(",", " "), border=True)
col_m4.metric("Réservations confirmées", f"{stats['reservations']:,}".replace(",", " "), border=True)

tab_ville, tab_semantique, tab_resa, tab_stats = st.tabs(
    [
        ":material/location_city: Recherche par ville",
        ":material/search: Recherche par description",
        ":material/book_online: Réservation",
        ":material/bar_chart: Statistiques",
    ]
)

with tab_ville:
    st.subheader("Rechercher les hôtels d'une ville")
    c1, c2, c3, c4 = st.columns([2, 1, 1, 1], vertical_alignment="bottom")
    ville_choisie = c1.selectbox("Ville", VILLES, index=0)
    d_arrivee = c2.date_input("Arrivée", value=date(2026, 7, 10))
    d_depart = c3.date_input("Départ", value=date(2026, 7, 15))
    rechercher_ville = c4.button("Rechercher", type="primary", icon=":material/search:", width="stretch")

    if rechercher_ville:
        rep = get_hotels_by_city_cached(
            ville=ville_choisie,
            date_debut=d_arrivee.isoformat(),
            date_fin=d_depart.isoformat(),
        )
        ttl_txt = f" · Expiration : {rep['ttl']} s" if rep["ttl"] is not None else ""
        st.caption(
            f"{len(rep['data'])} établissements disponibles · Temps de réponse : {rep['duration_ms']} ms · "
            f"Source : {rep['source']}{ttl_txt}"
        )
        for h in rep["data"][:12]:
            with st.expander(
                f"{h['nom']} ({h['etoiles']}*) — Note {h['note_moyenne']}/5 — Dès {h['prix_min']:.0f} €/nuit "
                f"({h['nb_chambres_dispo']} ch. disponibles)"
            ):
                st.write(h["description"])
                st.caption(f"{h['adresse']} · Équipements : {', '.join(h['equipements'])}")

with tab_semantique:
    st.subheader("Trouver un hôtel par description")
    st.caption("Décrivez librement le cadre recherché pour obtenir les établissements les plus proches.")
    prompt_desc = st.text_input(
        "Description du séjour souhaité",
        value="hôtel calme près de la mer",
        placeholder="Ex : riad traditionnel au centre-ville, idéal pour famille avec piscine...",
    )
    c_f1, c_f2, c_f3 = st.columns([2, 2, 1], vertical_alignment="bottom")
    filtre_ville = c_f1.selectbox("Filtrer par ville", ["Toutes les villes"] + VILLES)
    filtre_prix = c_f2.slider("Budget max par nuit (€)", min_value=40, max_value=300, value=250, step=10)
    lancer_desc = c_f3.button("Rechercher", key="btn_desc", type="primary", icon=":material/travel_explore:", width="stretch")

    if lancer_desc:
        try:
            with st.spinner("Recherche en cours..."):
                sync_hotels_to_chroma(force_reindex=False)
                ville_arg = None if filtre_ville == "Toutes les villes" else filtre_ville
                resultats = search_by_description(
                    query_text=prompt_desc,
                    n_results=5,
                    ville=ville_arg,
                    prix_max=float(filtre_prix),
                )
            if not resultats:
                st.info("Aucun établissement ne correspond à vos critères.")
            for h in resultats:
                with st.container(border=True):
                    st.markdown(
                        f"**{h['nom']}** — {h['ville']} ({h['etoiles']}*) · Pertinence : `{h.get('score_similarite', 'N/A')}`"
                    )
                    st.write(h["description"])
                    st.caption(f"Dès {h['prix_min']:.0f} €/nuit · Note moyenne : {h['note_moyenne']}/5")
                    avis = h.get("avis_recents") or []
                    if avis:
                        dernier = avis[0]
                        st.caption(f"Dernier avis ({dernier['note']}/5 — {dernier['auteur']}) : « {dernier['commentaire']} »")
        except NotImplementedError as exc:
            st.warning(f"Recherche par description en attente d'activation : {exc}")

with tab_resa:
    col_form, col_bonus = st.columns(2)

    with col_form:
        with st.container(border=True):
            st.subheader("Réserver une chambre")
            nom_client = st.text_input("Nom du client", value="Reda Elmor")
            hid_resa = st.text_input("Identifiant de l'hôtel", value="H0001")
            c_d1, c_d2 = st.columns(2)
            d1_resa = c_d1.date_input("Arrivée", value=date.today() + timedelta(days=14), key="res_in")
            d2_resa = c_d2.date_input("Départ", value=date.today() + timedelta(days=17), key="res_out")

            chambres_libres = get_available_rooms(hid_resa, d1_resa.isoformat(), d2_resa.isoformat())
            options_chambres = [
                f"{r['_id']} — {r['type_chambre']} ({r['prix_nuit']:.0f} €/nuit)" for r in chambres_libres
            ]
            choix_chambre = st.selectbox(
                "Chambres disponibles",
                options_chambres if options_chambres else ["Aucune chambre disponible"],
            )

            if st.button(
                "Confirmer la réservation",
                type="primary",
                icon=":material/check_circle:",
                disabled=not options_chambres,
                width="stretch",
            ):
                room_id_choisi = choix_chambre.split(" — ")[0]
                resultat = book_room_safely(
                    client_nom=nom_client,
                    hotel_id=hid_resa,
                    room_id=room_id_choisi,
                    date_debut=d1_resa.isoformat(),
                    date_fin=d2_resa.isoformat(),
                )
                if resultat.get("success"):
                    st.success(f"Réservation confirmée : {resultat['reservation']['_id']}")
                    st.json(resultat["reservation"])
                else:
                    st.error(resultat.get("error"))

    with col_bonus:
        with st.container(border=True):
            st.subheader("Test de réservations simultanées")
            st.write(
                "Simule deux demandes simultanées sur la même chambre afin de démontrer "
                "l'absence de double réservation."
            )
            if st.button("Lancer la simulation", icon=":material/bolt:", width="stretch"):
                try:
                    logs = demo_concurrent_reservations()
                    st.json(logs)
                except NotImplementedError as exc:
                    st.warning(f"Simulation de concurrence en attente d'activation : {exc}")

with tab_stats:
    st.subheader("Statistiques par ville")
    st.dataframe(
        query_2_city_stats_aggregation(),
        width="stretch",
        alt="Statistiques agrégées par ville : nombre d'hôtels, note moyenne des avis, réservations et chiffre d'affaires",
    )

    st.subheader("Sélection Agadir : chambres à moins de 100 € et note ≥ 4,0")
    st.dataframe(
        query_1_filtered_hotels("Agadir", 100.0, 4.0),
        width="stretch",
        alt="Liste des hôtels à Agadir ayant une note moyenne d'au moins 4,0 et des chambres à moins de 100 euros",
    )
