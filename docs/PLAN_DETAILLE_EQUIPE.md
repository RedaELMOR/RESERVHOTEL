# Projet BDD Avancées — Sujet 5 : Réservation Hôtelière
**Dépôt GitHub :** [RedaELMOR/RESERVHOTEL](https://github.com/RedaELMOR/RESERVHOTEL)  
**Architecture :** Persistance Polyglotte (MongoDB + Redis + ChromaDB) avec Docker Compose & Python

---

## 1. Audit du Plan Initial : Ce qui est bon vs Ce qu'il faut corriger

Le PDF généré précédemment a une **excellente base organisationnelle** : la règle **« 1 personne = 1 base de données = 1 fichier de service »** évite 95 % des conflits Git et permet à chacun de maîtriser sa partie à l'oral.

Cependant, en l'appliquant tel quel, vous auriez rencontré **5 pièges techniques majeurs** lors de l'intégration. Voici comment nous les corrigeons dès le départ :

| Piège dans le PDF initial | Pourquoi c'est un problème | Notre correction dans `RESERVHOTEL` |
| :--- | :--- | :--- |
| **1. Confusion entre Verrou Redis et Disponibilité MongoDB** | Le PDF dit : poser un verrou Redis 30s → écrire dans MongoDB → supprimer le verrou (`DEL`). Si un autre client arrive 2 secondes plus tard pour les **mêmes dates**, le verrou n'existe plus ! | **Double barrière :** **Redis** protège la *section critique* (anti *race condition* pendant la transaction / paiement), et **MongoDB** vérifie le non-chevauchement des dates (`check_in` / `check_out`) de façon durable. |
| **2. Dépendance bloquante dans `seed.py`** | Page 2, `seed.py` (Personne 1) doit insérer les vecteurs ChromaDB, alors que ChromaDB est la tâche de la Personne 3 ! | `seed.py` (Personne 1) peuple **MongoDB** (hôtels, chambres, avis, **et réservations historiques**). La Personne 3 écrit `sync_hotels_to_chroma()` qui lit MongoDB et indexe dans ChromaDB. |
| **3. Bug JSON avec `ObjectId` et `datetime`** | MongoDB renvoie des objets `ObjectId` qui font planter `json.dumps()` dans Redis (Personne 2) et les métadonnées ChromaDB (Personne 3). | Nous utilisons des **identifiants String propres** (`"H0001"`, `"R0001_01"`) et des dates ISO (`"2026-07-10"`). Tout dictionnaire renvoyé par `mongo_service.py` est 100 % sérialisable en JSON. |
| **4. Requête d'agrégation sans réservations initiales** | Le PDF génère hôtels, chambres et avis, mais **0 réservation** dans `seed.py`, rendant la requête #2 (*nombre de réservations par ville*) vide au démarrage ! | `seed.py` génère aussi **~1 000 réservations initiales** pour que les statistiques par ville soient riches dès la première seconde. |
| **5. Le sujet dit « Un site de recherche... »** | Uniquement un menu terminal peut sembler austère face à l'intitulé *« Un site de recherche et de réservation »*. | Garder les scripts testables en terminal **ET** fournir une interface Web légère **Streamlit (`app.py`)** avec un bouton visuel pour la démo des **2 réservations simultanées**. |

---

## 2. Comprendre toute l'Architecture (Pour le Rapport & la Soutenance)

### 2.1 Pourquoi 3 bases de données ? (Persistance Polyglotte & Théorème CAP)

En NoSQL, aucune base unique n'excelle partout. On combine chaque moteur selon sa force :

```mermaid
flowchart TD
    UI["Interface Web (Streamlit) / CLI (main.py)"]

    subgraph P2["Personne 2 — Redis (En mémoire / Clé-Valeur)"]
        CACHE["Cache Recherches\ncache:city:{ville} (TTL 60s)"]
        LOCK["Verrou Distribué Atomique\nlock:room:{room_id} (SET NX EX 30)"]
    end

    subgraph P1["Personne 1 — MongoDB (Orientée Documents - Source de Vérité)"]
        MONGO[("Catalogue & Transactions\nhotels (500)\nrooms (3 000)\nreviews (4 000)\nreservations (1 000+)")]
    end

    subgraph P3["Personne 3 — ChromaDB (Base Vectorielle)"]
        CHROMA[("Index Sémantique\nhotels_descriptions (500 vecteurs)\nEmbeddings + Métadonnées")]
    end

    UI -->|"1. Recherche par ville"| CACHE
    CACHE -->|"Cache MISS : lecture"| MONGO
    MONGO -->|"Mise en cache JSON"| CACHE

    UI -->|"2. Recherche par description\n« hôtel calme près de la mer »"| CHROMA
    CHROMA -->|"Top 5 hotel_id + score"| MONGO

    UI -->|"3. Réserver une chambre"| LOCK
    LOCK -->|"Verrou acquis (True)\nVérif dates + Insert"| MONGO
    MONGO -.->|"Invalidation cache ville"| CACHE
```

### 2.2 Ce que chaque membre doit savoir expliquer à l'oral (Théorème CAP)

1. **Personne 1 — MongoDB (Système CP : Cohérence + Tolérance au partitionnement)**
   - **Pourquoi orienté documents ?** Un hôtel possède des attributs riches et variables (`equipements`: piscine, spa, wifi, parking ; `adresse` imbriquée). Le format BSON/JSON évite les jointures coûteuses.
   - **Choix de modélisation (Question classique du prof !) :** *Pourquoi 4 collections (`hotels`, `rooms`, `reviews`, `reservations`) plutôt que tout imbriquer dans `hotels` ?*
     - On **dénormalise** dans `hotels` les infos fréquemment lues (`prix_min`, `note_moyenne`, `nb_avis`) pour afficher la liste d'une ville en 1 seule lecture rapide.
     - On **sépare** `rooms`, `reviews` et `reservations` car le nombre d'avis et de réservations croît indéfiniment (*unbounded array anti-pattern* en MongoDB) et chaque chambre a besoin de son propre `room_id` pour être verrouillée individuellement dans Redis.
   - **CAP :** Configuré en réplica principal unique / majorité, MongoDB privilégie **CP** : impossible de lire ou confirmer deux états contradictoires sur une réservation persistée.

2. **Personne 2 — Redis (En mémoire, Latence < 1 ms, Données éphémères)**
   - **Cas d'usage 1 — Cache (`Cache-Aside Pattern`) :** Les recherches par ville (`Marrakech`, `Agadir`, `Paris`...) représentent 90 % du trafic lecture. `GET cache:city:agadir` répond en `< 1 ms` depuis la RAM au lieu de recalculer la disponibilité dans MongoDB. Le `TTL` (60s) garantit la fraîcheur automatique, complété par une invalidation lors d'une réservation.
   - **Cas d'usage 2 — Verrou atomique (`Distributed Lock`) :** Redis est **mono-threadé** sur l'exécution des commandes. La commande `SET lock:room:R0001_01 user_A NX EX 30` est **100 % atomique** :
     - `NX` (*Not Exists*) : réussit uniquement si personne ne détient la clé.
     - `EX 30` (*Expire 30s*) : évite tout *deadlock* (blocage infini) si le serveur Python plante avant de libérer le verrou !
     - **Libération sécurisée (Script Lua) :** On vérifie que la valeur du verrou correspond bien au `token` de l'utilisateur avant de faire `DEL`, pour ne jamais supprimer le verrou d'un autre utilisateur.

3. **Personne 3 — ChromaDB (Base Vectorielle & Recherche Sémantique)**
   - **Pourquoi pas un `$regex` ou index texte MongoDB ?** Si un client cherche *« endroit paisible au bord de l'océan »* et que la fiche dit *« hôtel calme face à la plage »*, une recherche par mots-clés échoue (0 mot en commun).
   - **Fonctionnement :** Chaque description est transformée en un **vecteur dense** (ex. 384 dimensions avec un modèle *Sentence-Transformers* multilingue) capturant le sens. ChromaDB utilise l'index **HNSW** (*Hierarchical Navigable Small World*) avec la **distance Cosinus** pour trouver les $k$ plus proches voisins en quelques millisecondes, combiné à un pré-filtrage sur métadonnées (`where={"ville": "Marrakech"}`).

---

## 3. Contrat de Données & Interfaces entre les 3 Membres

> [!IMPORTANT]
> Ce contrat est la **clé du travail en équipe**. Tant que chacun respecte ces noms de champs et ces signatures de fonctions, la Personne 2 et la Personne 3 peuvent coder en autonomie totale dès que la Personne 1 pousse l'Étape 1 sur GitHub.

### 3.1 Schéma exact des collections MongoDB (créées par Personne 1)

#### Collection `hotels` (500 documents)
```json
{
  "_id": "H0001",
  "nom": "Hôtel Atlas Vue Mer",
  "ville": "Agadir",
  "adresse": "Boulevard du 20 Août, Agadir",
  "etoiles": 4,
  "description": "Hôtel calme près de la mer avec accès direct à la plage privée, terrasse panoramique sur l'océan et ambiance reposante idéale pour les couples.",
  "equipements": ["wifi", "plage_privee", "piscine", "spa", "restaurant"],
  "prix_min": 85.0,
  "note_moyenne": 4.4,
  "nb_avis": 8
}
```

#### Collection `rooms` (3 000 documents — ~6 par hôtel)
```json
{
  "_id": "R0001_01",
  "hotel_id": "H0001",
  "numero": "101",
  "type_chambre": "Double Vue Mer",
  "capacite": 2,
  "prix_nuit": 85.0,
  "disponible": true
}
```

#### Collection `reviews` (4 000 documents)
```json
{
  "_id": "AV00001",
  "hotel_id": "H0001",
  "ville": "Agadir",
  "auteur": "Yassine B.",
  "note": 5,
  "commentaire": "Séjour très reposant, vue magnifique sur la plage.",
  "date_avis": "2026-05-14"
}
```

#### Collection `reservations` (~1 000 initiales + nouvelles réservations)
```json
{
  "_id": "RES_a1b2c3d4",
  "hotel_id": "H0001",
  "ville": "Agadir",
  "room_id": "R0001_01",
  "client_nom": "Alice Martin",
  "date_debut": "2026-07-10",
  "date_fin": "2026-07-15",
  "prix_total": 425.0,
  "statut": "CONFIRMEE",
  "created_at": "2026-06-01T14:30:00"
}
```

---

### 3.2 Signatures Python exactes par fichier

#### Fichier `mongo_service.py` (Personne 1 — Vous)
```python
# --- Fonctions utilisées par Personne 2 et Personne 3 ---
def search_hotels_by_city(ville: str, date_debut: str = None, date_fin: str = None) -> list[dict]:
    """Retourne les hôtels d'une ville avec leurs chambres disponibles pour ces dates."""

def get_hotels_by_ids(hotel_ids: list[str]) -> list[dict]:
    """Utilisé par Personne 3 (ChromaDB) pour enrichir les IDs vectoriels avec les fiches complètes."""

def get_all_hotels_for_indexing() -> list[dict]:
    """Utilisé par Personne 3 pour récupérer les 500 hôtels à vectoriser dans ChromaDB."""

def get_available_rooms(hotel_id: str, date_debut: str, date_fin: str) -> list[dict]:
    """Liste les chambres d'un hôtel qui n'ont aucune réservation chevauchante sur [date_debut, date_fin]."""

def create_reservation_in_mongo(
    client_nom: str, hotel_id: str, room_id: str, date_debut: str, date_fin: str
) -> dict:
    """
    Appelé par Personne 2 UNE FOIS le verrou Redis acquis.
    Vérifie dans MongoDB qu'aucune réservation ne chevauche [date_debut, date_fin],
    calcule le prix total et insère la réservation.
    Retourne {"success": True, "reservation": {...}} ou {"success": False, "error": "..."}.
    """

# --- Les 2 requêtes MongoDB obligatoires pour la démo Personne 1 ---
def query_1_filtered_hotels(ville: str = "Agadir", prix_max: float = 100.0, note_min: float = 4.0) -> list[dict]:
    """Requête 1 : Hôtels d'une ville avec chambre dispo <= prix_max et note_moyenne >= note_min."""

def query_2_city_stats_aggregation() -> list[dict]:
    """Requête 2 : Pipeline d'agrégation ($group, $avg, $lookup/$count) donnant par ville :
    nombre d'hôtels, note moyenne des avis, chiffre d'affaires et total des réservations."""
```

#### Fichier `redis_service.py` (Personne 2)
```python
def get_hotels_by_city_cached(ville: str, date_debut: str = None, date_fin: str = None) -> dict:
    """
    1. Construit la clé 'cache:city:{ville}:{date_debut}:{date_fin}'
    2. Si présente dans Redis (HIT) -> renvoie {"source": "REDIS_CACHE", "ttl": ttl, "duration_ms": ..., "data": ...}
    3. Si absente (MISS) -> appelle mongo_service.search_hotels_by_city(...), stocke avec SETEX (60s),
       et renvoie {"source": "MONGODB", "ttl": 60, "duration_ms": ..., "data": ...}
    """

def acquire_room_lock(room_id: str, date_debut: str, date_fin: str, lock_TTL: int = 30) -> str | None:
    """
    Pose un verrou atomique : SET lock:room:{room_id} {token_unique} NX EX {lock_TTL}
    Retourne le token_unique si acquis, ou None si la chambre est déjà verrouillée.
    """

def release_room_lock(room_id: str, token: str) -> bool:
    """Libère atomiquement le verrou (via script Lua) uniquement si la valeur correspond au token."""

def book_room_safely(
    client_nom: str, hotel_id: str, room_id: str, date_debut: str, date_fin: str, simulate_delay: float = 0.0
) -> dict:
    """
    Flux complet :
    1. Tente d'acquérir lock:room:{room_id} dans Redis. Si échec -> refus immédiat ("Verrou Redis actif").
    2. Optionnel : time.sleep(simulate_delay) pour démontrer la concurrence en direct !
    3. Appelle mongo_service.create_reservation_in_mongo(...)
    4. Invalide le cache Redis de la ville concernée.
    5. Libère le verrou dans un bloc finally.
    """

def demo_concurrent_reservations(hotel_id: str, room_id: str, date_debut: str, date_fin: str) -> list[dict]:
    """
    BONUS : Lance 2 threads simultanés (Alice et Bob) avec threading.Barrier(2)
    au même instant précis sur la même chambre, et retourne le journal chronologique des deux threads.
    """
```

#### Fichier `chroma_service.py` (Personne 3)
```python
def sync_hotels_to_chroma(force_reindex: bool = False) -> int:
    """
    Lit les 500 hôtels via mongo_service.get_all_hotels_for_indexing() et les indexe
    dans la collection ChromaDB 'hotels_descriptions' avec métadonnées (ville, prix_min, etoiles, note_moyenne).
    Utilise un modèle d'embedding multilingue (ex. paraphrase-multilingual-MiniLM-L12-v2 ou modèle par défaut).
    """

def search_by_description(
    query_text: str, n_results: int = 5, ville: str = None, prix_max: float = None
) -> list[dict]:
    """
    1. Interroge ChromaDB (avec filtre 'where' optionnel sur ville et/ou prix_min <= prix_max).
    2. Récupère les hotel_id et distances de similarité.
    3. Appelle mongo_service.get_hotels_by_ids(ids) pour renvoyer les fiches complètes + score de pertinence.
    """
```

---

## 4. Structure finale du dépôt GitHub `RESERVHOTEL`

```text
RESERVHOTEL/
├── docker-compose.yml       # [Personne 1] MongoDB 7 + Redis 7 + ChromaDB
├── requirements.txt         # [Personne 1] Dépendances Python figées
├── .gitignore               # [Personne 1] Ignore venv/, __pycache__/, volumes Docker
├── config.py                # [Personne 1] URLs et ports centralisés (surchargeables par .env)
├── seed.py                  # [Personne 1] Génère 500 hôtels, 3000 chambres, 4000 avis, 1000 réservations
├── mongo_service.py         # [Personne 1] Service MongoDB + 2 requêtes démo (filtre + agrégation)
├── redis_service.py         # [Personne 2] Cache TTL + Verrou NX EX + Bonus 2 réservations simultanées
├── chroma_service.py        # [Personne 3] Indexation vectorielle + Recherche sémantique pure & hybride
├── app.py                   # [Personne 3 + Équipe] Site Web Streamlit (Recherche, Réservation, Démo Concurrence)
├── main.py                  # [Personne 3 + Équipe] Menu CLI interactif (alternative rapide en terminal)
└── README.md                # [Les 3] Guide d'installation + Justifications CAP + Flux entre bases
```

---

## 5. Organisation GitHub à 3 (Zéro conflit Git)

Voici le workflow exact pour travailler proprement sur `https://github.com/RedaELMOR/RESERVHOTEL` :

1. **Initialisation (Personne 1 — Aujourd'hui) :**
   - Vous poussez sur `main` le socle commun : `docker-compose.yml`, `config.py`, `requirements.txt`, `.gitignore`, `seed.py`, `mongo_service.py`, et le `README.md` avec le contrat ci-dessus (ainsi que des fichiers squelettes `redis_service.py` et `chroma_service.py` contenant les signatures documentées en `TODO` pour guider vos coéquipiers !).
2. **Travail en parallèle sur branches dédiées :**
   - **Personne 1 :** branche `feat/mongodb` (améliorations requêtes / index MongoDB)
   - **Personne 2 :** `git clone` → `git checkout -b feat/redis` → lance `docker compose up -d` puis `python seed.py` → code uniquement dans `redis_service.py`.
   - **Personne 3 :** `git clone` → `git checkout -b feat/chromadb` → lance `docker compose up -d` puis `python seed.py` → code dans `chroma_service.py` et `app.py` / `main.py`.
3. **Fusion (Pull Requests) :**
   - Comme chacun modifie **son propre fichier**, les *Pull Requests* sur GitHub fusionneront automatiquement sans aucun conflit !

---

## 6. Plan d'action immédiat pour VOUS (Personne 1)

Pour vous faire démarrer proprement en tant que **Personne 1**, nous allons réaliser ces étapes ensemble :

1. **Étape 1.1 — Infrastructure Docker (`docker-compose.yml` & `config.py`) :**
   - Configurer `mongo:7` (port `27017`), `redis:7-alpine` (port `6379`) et `chromadb/chroma:latest` (port `8000`) avec des *healthchecks* et des volumes persistants.
2. **Étape 1.2 — Générateur réaliste (`seed.py`) :**
   - Générer **8 500 documents cohérents en français** répartis sur 10 villes (Marrakech, Agadir, Casablanca, Tanger, Fès, Essaouira, Rabat, Ouarzazate, Chefchaouen, Dakhla — ou villes françaises/internationales selon votre préférence !) :
     - **500 hôtels** avec de vraies descriptions riches par profils sémantiques (*bord de mer calme*, *riad traditionnel médina*, *resort familial piscine*, *business aéroport*, *montagne randonnée*, *luxe spa romantique*) pour que ChromaDB de la Personne 3 donne des résultats bluffants !
     - **3 000 chambres** (~6 par hôtel, types Simple, Double, Suite, Familiale).
     - **4 000 avis** réalistes cohérents avec la note moyenne de l'hôtel.
     - **1 000 réservations** existantes + création des **index MongoDB** (`ville`, `hotel_id`, `room_id + dates`) pour des performances optimales.
3. **Étape 1.3 — Service MongoDB complet (`mongo_service.py`) :**
   - Toutes les fonctions du contrat + les **2 requêtes obligatoires** avec affichage clair et temps d'exécution + un bloc `if __name__ == "__main__":` permettant de tester toute votre partie en une commande (`python mongo_service.py`).
4. **Étape 1.4 — Squelettes guidés pour Personne 2 & Personne 3 + Push sur `RedaELMOR/RESERVHOTEL` :**
   - Créer les fichiers squelettes bien commentés (avec instructions étape par étape) pour que vos coéquipiers n'aient plus qu'à cloner et remplir leurs fonctions, puis initialiser Git et pousser sur votre dépôt GitHub.
