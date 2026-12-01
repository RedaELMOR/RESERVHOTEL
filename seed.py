import random
import time
from datetime import date, timedelta
from faker import Faker
from pymongo import ASCENDING, DESCENDING, MongoClient

from config import MONGO_DB_NAME, MONGO_URI, VILLES

RANDOM_SEED = 42

VILLES_COTIERES = {"Agadir", "Essaouira", "Tanger", "Dakhla", "Casablanca", "Rabat"}

NOMS_PREFIXES = [
    "Hôtel",
    "Riad",
    "Palais",
    "Resort",
    "Kasbah",
    "Villa",
    "Résidence",
    "Domaine",
    "Dar",
    "Auberge",
]

NOMS_SUFFIXES = [
    "Atlas",
    "Azur",
    "Majorelle",
    "Mogador",
    "Alizés",
    "Oasis",
    "Palmeraie",
    "Médina",
    "Océan",
    "Royal",
    "Sérénité",
    "Andalou",
    "du Détroit",
    "des Dunes",
    "Émeraude",
    "Horizon",
    "Impérial",
    "Soleil d'Or",
]

PROFILS_COTIERS = [
    {
        "theme": "mer_calme",
        "descriptions": [
            "Hôtel calme près de la mer offrant un accès direct à une plage de sable fin, loin de l'agitation urbaine.",
            "Établissement paisible en bord de mer avec terrasse panoramique face à l'océan Atlantique et jardin silencieux.",
            "Refuge tranquille à deux pas de la plage, idéal pour se reposer au son des vagues dans une atmosphère sereine.",
        ],
        "ambiances": [
            "Chambres lumineuses insonorisées avec balcon vue mer, transats privés et petit-déjeuner bio servi face au littoral.",
            "Atmosphère intimiste réservée au repos, brise marine rafraîchissante et promenade côtière piétonne au pied de l'hôtel.",
        ],
        "equipements": ["wifi", "vue_mer", "plage_privee", "terrasse", "climatisation", "restaurant"],
        "base_prix": (65, 145),
    },
    {
        "theme": "surf_ocean",
        "descriptions": [
            "Écolodge décontracté face aux spots de surf et de kitesurf, directement sur le front de mer.",
            "Auberge balnéaire conviviale proche de l'océan, pensée pour les amateurs de sports nautiques et de grands espaces.",
        ],
        "ambiances": [
            "Rooftop ensoleillé avec vue sur la baie, local à planches sécurisé, cours de yoga au coucher du soleil.",
            "Décoration bohème en bois flotté, cuisine de poissons grillés du jour et ambiance jeune et chaleureuse.",
        ],
        "equipements": ["wifi", "vue_mer", "cours_surf", "terrasse", "parking", "restaurant"],
        "base_prix": (45, 95),
    },
]

PROFILS_GENERAUX = [
    {
        "theme": "famille_piscine",
        "descriptions": [
            "Grand complexe hôtelier idéal pour famille avec piscine chauffée, toboggans aquatiques et vastes jardins sécurisés.",
            "Resort familial convivial doté d'une immense piscine extérieure, d'un bassin enfants et d'espaces de jeux ombragés.",
            "Hôtel de vacances parfait pour un séjour en famille avec grande piscine lagon, club enfants et animations douces.",
        ],
        "ambiances": [
            "Chambres familiales communicantes, buffets variés adaptés aux petits comme aux grands et parking gratuit sur place.",
            "Parc arboré de deux hectares, terrain multisports, équipe accueillante et navette gratuite vers le centre.",
        ],
        "equipements": ["wifi", "piscine", "club_enfants", "jardin", "parking", "restaurant", "climatisation"],
        "base_prix": (70, 150),
    },
    {
        "theme": "riad_medina",
        "descriptions": [
            "Riad traditionnel authentique niché au cœur de la médina historique, autour d'un patio fleuri avec fontaine en zellige.",
            "Demeure de charme marocaine au centre-ville ancien, alliant artisanat traditionnel, calme absolu et hospitalité locale.",
            "Maison d'hôtes typique dans une ruelle calme de la vieille ville, à proximité immédiate des souks et monuments.",
        ],
        "ambiances": [
            "Toit-terrasse ensoleillé avec vue sur les toits de la ville, thé à la menthe d'accueil et cuisine maison aux épices douces.",
            "Salons en tadelakt, bois de cèdre sculpté, bassin rafraîchissant dans la cour intérieure et service personnalisé.",
        ],
        "equipements": ["wifi", "patio", "terrasse", "climatisation", "petit_dejeuner_inclus"],
        "base_prix": (50, 120),
    },
    {
        "theme": "luxe_spa",
        "descriptions": [
            "Palace cinq étoiles dédié au bien-être avec spa oriental, hammam traditionnel, soins à l'huile d'argan et piscine à débordement.",
            "Hôtel boutique romantique et luxueux proposant suites raffinées, centre thermal complet et gastronomie étoilée.",
        ],
        "ambiances": [
            "Service de conciergerie 24h/24, cabines de massage en duo, jardins parfumés au jasmin et literie haut de gamme.",
            "Architecture contemporaine épurée, silence absolu, piscine intérieure chauffée et bar lounge feutré.",
        ],
        "equipements": ["wifi", "spa", "hammam", "piscine", "room_service", "parking", "restaurant", "climatisation"],
        "base_prix": (140, 290),
    },
    {
        "theme": "affaires_urbain",
        "descriptions": [
            "Hôtel d'affaires moderne situé en plein centre économique, proche de la gare TGV et des axes principaux.",
            "Établissement urbain fonctionnel et économique offrant connexion fibre très haut débit, salles de réunion et accès rapide à l'aéroport.",
        ],
        "ambiances": [
            "Chambres ergonomiques avec grand bureau, insonorisation renforcée, check-in express et buffet matinal dès 6h00.",
            "Espace coworking ouvert toute la journée, salle de fitness moderne et parking souterrain surveillé.",
        ],
        "equipements": ["wifi", "salle_reunion", "salle_sport", "parking", "climatisation", "navette_aeroport"],
        "base_prix": (45, 95),
    },
    {
        "theme": "nature_montagne_desert",
        "descriptions": [
            "Kasbah de caractère entourée de palmeraies et de paysages naturels grandioses, idéale pour la randonnée et l'évasion.",
            "Auberge écologique au calme en pleine nature, offrant une vue dégagée sur les montagnes et un ciel étoilé exceptionnel.",
        ],
        "ambiances": [
            "Terrasse panoramique au coucher du soleil, excursions guidées, feu de cheminée en soirée et produits du terroir.",
            "Construction traditionnelle en pisé écologique, piscine naturelle entourée d'oliviers et sérénité totale.",
        ],
        "equipements": ["wifi", "jardin", "piscine", "parking", "terrasse", "restaurant"],
        "base_prix": (55, 115),
    },
]

TYPES_CHAMBRES = [
    ("Chambre Simple Économique", 1, 0.80),
    ("Chambre Double Classique", 2, 1.00),
    ("Chambre Double Supérieure", 2, 1.20),
    ("Chambre Twin Confort", 2, 1.10),
    ("Chambre Familiale Spacieuse", 4, 1.50),
    ("Suite Junior Panoramique", 3, 1.85),
]

COMMENTAIRES_POSITIFS = [
    "Séjour exceptionnel ! L'endroit est très propre, fidèle à la description et le personnel est aux petits soins.",
    "Excellent rapport qualité-prix. Literie très confortable, calme la nuit et petit-déjeuner copieux.",
    "Nous avons adoré l'emplacement et l'accueil chaleureux. Nous reviendrons sans hésiter lors d'un prochain voyage.",
    "Cadre magnifique et reposant, équipements impeccables, tout était parfait du début à la fin.",
    "Très belle découverte, service rapide et attentionné, chambre spacieuse et lumineuse.",
]

COMMENTAIRES_MOYENS = [
    "Bon séjour dans l'ensemble. L'emplacement est pratique même si le petit-déjeuner pourrait être plus varié.",
    "Chambre correcte et propre, accueil sympathique, un peu d'attente à l'arrivée mais rien de grave.",
    "Prestation honnête pour le tarif payé, wifi stable et bonne literie.",
]

COMMENTAIRES_NEGATIFS = [
    "Un peu bruyant côté rue et climatisation capricieuse la première nuit, dommage car l'équipe est gentille.",
    "Rapport qualité-prix moyen, la chambre mériterait un petit rafraîchissement.",
]


def generate_dataset():
    random.seed(RANDOM_SEED)
    fake = Faker("fr_FR")
    Faker.seed(RANDOM_SEED)

    hotels = []
    rooms = []
    reviews = []
    reservations = []

    hotel_counter = 1
    review_counter = 1

    for ville in VILLES:
        profils_disponibles = list(PROFILS_GENERAUX)
        if ville in VILLES_COTIERES:
            profils_disponibles = PROFILS_COTIERS * 2 + PROFILS_GENERAUX

        for _ in range(50):
            hotel_id = f"H{hotel_counter:04d}"
            profil = random.choice(profils_disponibles)

            prefix = "Riad" if profil["theme"] == "riad_medina" else random.choice(NOMS_PREFIXES)
            suffix = random.choice(NOMS_SUFFIXES)
            nom_hotel = f"{prefix} {suffix} {ville}"

            desc_principale = random.choice(profil["descriptions"])
            desc_ambiance = random.choice(profil["ambiances"])
            description_complete = f"{desc_principale} {desc_ambiance} Situé à {ville}."

            low_p, high_p = profil["base_prix"]
            tarif_base = random.randint(low_p, high_p)
            etoiles = 5 if profil["theme"] == "luxe_spa" else random.choices([3, 4, 5], weights=[35, 45, 20])[0]

            hotel_rooms_prices = []
            for idx_room, (label_chambre, capacite, multiplicateur) in enumerate(TYPES_CHAMBRES, start=1):
                room_id = f"R{hotel_counter:04d}_{idx_room:02d}"
                prix_nuit = float(max(35, round((tarif_base * multiplicateur) / 5) * 5))
                hotel_rooms_prices.append(prix_nuit)

                if ville in VILLES_COTIERES and idx_room in (3, 6) and "vue_mer" in profil["equipements"]:
                    type_affiche = f"{label_chambre} Vue Mer"
                else:
                    type_affiche = label_chambre

                rooms.append(
                    {
                        "_id": room_id,
                        "hotel_id": hotel_id,
                        "ville": ville,
                        "numero": f"{idx_room}0{random.randint(1, 9)}",
                        "type_chambre": type_affiche,
                        "capacite": capacite,
                        "prix_nuit": prix_nuit,
                        "disponible": True,
                    }
                )

            qualite_cible = random.uniform(3.4, 4.9)
            nb_avis_hotel = 8
            somme_notes = 0

            for _ in range(nb_avis_hotel):
                review_id = f"AV{review_counter:05d}"
                note = int(min(5, max(1, round(random.gauss(qualite_cible, 0.6)))))
                somme_notes += note

                if note >= 4:
                    commentaire = random.choice(COMMENTAIRES_POSITIFS)
                elif note == 3:
                    commentaire = random.choice(COMMENTAIRES_MOYENS)
                else:
                    commentaire = random.choice(COMMENTAIRES_NEGATIFS)

                date_avis = (date(2026, 1, 1) + timedelta(days=random.randint(0, 320))).isoformat()

                reviews.append(
                    {
                        "_id": review_id,
                        "hotel_id": hotel_id,
                        "ville": ville,
                        "auteur": fake.name(),
                        "note": note,
                        "commentaire": commentaire,
                        "date_avis": date_avis,
                    }
                )
                review_counter += 1

            hotels.append(
                {
                    "_id": hotel_id,
                    "nom": nom_hotel,
                    "ville": ville,
                    "adresse": f"{random.randint(1, 180)} Boulevard {fake.last_name()}, {ville}",
                    "etoiles": etoiles,
                    "categorie": profil["theme"],
                    "description": description_complete,
                    "equipements": profil["equipements"],
                    "prix_min": min(hotel_rooms_prices),
                    "note_moyenne": round(somme_notes / nb_avis_hotel, 2),
                    "nb_avis": nb_avis_hotel,
                }
            )

            hotel_counter += 1

    # 1 000 réservations initiales sur des chambres distinctes pour éviter tout chevauchement
    sampled_rooms = random.sample(rooms, 1000)
    for res_idx, room in enumerate(sampled_rooms, start=1):
        start_offset = random.randint(10, 150)
        duree_nuits = random.randint(2, 7)
        d_debut = date(2026, 6, 1) + timedelta(days=start_offset)
        d_fin = d_debut + timedelta(days=duree_nuits)

        reservations.append(
            {
                "_id": f"RES_INIT_{res_idx:04d}",
                "hotel_id": room["hotel_id"],
                "ville": room["ville"],
                "room_id": room["_id"],
                "client_nom": fake.name(),
                "date_debut": d_debut.isoformat(),
                "date_fin": d_fin.isoformat(),
                "nb_nuits": duree_nuits,
                "prix_total": round(duree_nuits * room["prix_nuit"], 2),
                "statut": "CONFIRMEE",
                "created_at": f"{(d_debut - timedelta(days=15)).isoformat()}T10:00:00",
            }
        )

    return hotels, rooms, reviews, reservations


def seed_mongodb():
    start_time = time.perf_counter()
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    db = client[MONGO_DB_NAME]

    hotels, rooms, reviews, reservations = generate_dataset()

    for col_name in ("hotels", "rooms", "reviews", "reservations"):
        db[col_name].drop()

    db.hotels.insert_many(hotels)
    db.rooms.insert_many(rooms)
    db.reviews.insert_many(reviews)
    db.reservations.insert_many(reservations)

    db.hotels.create_index([("ville", ASCENDING), ("prix_min", ASCENDING), ("note_moyenne", DESCENDING)])
    db.rooms.create_index([("hotel_id", ASCENDING), ("prix_nuit", ASCENDING)])
    db.rooms.create_index([("ville", ASCENDING), ("prix_nuit", ASCENDING)])
    db.reviews.create_index([("hotel_id", ASCENDING)])
    db.reviews.create_index([("ville", ASCENDING)])
    db.reservations.create_index(
        [("room_id", ASCENDING), ("statut", ASCENDING), ("date_debut", ASCENDING), ("date_fin", ASCENDING)]
    )
    db.reservations.create_index([("ville", ASCENDING)])

    elapsed = time.perf_counter() - start_time
    total_docs = len(hotels) + len(rooms) + len(reviews) + len(reservations)
    print(f"Base '{MONGO_DB_NAME}' initialisée en {elapsed:.2f} s ({total_docs} documents).")
    print(f"Hôtels: {len(hotels)} | Chambres: {len(rooms)} | Avis: {len(reviews)} | Réservations: {len(reservations)}")


if __name__ == "__main__":
    seed_mongodb()
