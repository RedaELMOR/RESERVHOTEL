# Réservation hôtelière

Un site de recherche et de réservation de chambres d'hôtel reposant sur une architecture de persistance polyglotte (MongoDB, Redis et ChromaDB) orchestrée avec Docker Compose.

## Architecture

| Base de données | Modèle & CAP | Module | Rôle |
| :--- | :--- | :--- | :--- |
| **MongoDB 7** | Orientée documents (**CP**) | `seed.py`, `mongo_service.py` | Catalogue (500 hôtels, 3 000 chambres, 4 000 avis, 1 000 réservations initiales), vérification durable du non-chevauchement des dates, recherche filtrée (`$lookup`) et agrégations par ville. |
| **Redis 7** | Clé-valeur en mémoire (**Éphémère / Atomique**) | `redis_service.py` | Cache des recherches par ville (`GET` / `SETEX` avec TTL de 60 s + invalidation), verrou distribué anti-double réservation (`SET ... NX EX 30` + script Lua) et test de 2 réservations simultanées. |
| **ChromaDB 1.0.15** | Base vectorielle (**HNSW Cosinus**) | `chroma_service.py` | Indexation vectorielle des 500 descriptions d'hôtels, recherche sémantique en langage naturel et recherche hybride (sens + filtres ville/budget). |

## Structure du projet

```text
RESERVHOTEL/
├── docker-compose.yml   # MongoDB 7, Redis 7 et ChromaDB 1.0.15
├── requirements.txt     # Dépendances Python
├── config.py            # Constantes de connexion et liste des 10 villes
├── seed.py              # Génération déterministe de 8 500 documents et 7 index
├── mongo_service.py     # Catalogue, réservations durables et 2 requêtes MongoDB
├── redis_service.py     # Cache TTL, verrou atomique et démo de concurrence
├── chroma_service.py    # Indexation vectorielle, recherche sémantique et hybride
├── app.py               # Interface Web Streamlit
└── main.py              # Menu interactif en ligne de commande
```

## Démarrage rapide

### 1. Lancer les bases de données

```bash
docker compose up -d
docker compose ps
```

- MongoDB : `localhost:27017` (`reservhotel_db`)
- Redis : `localhost:6379`
- ChromaDB : `http://localhost:8000`

### 2. Installer les dépendances Python

```bash
python -m venv .venv
# Windows PowerShell :
.\.venv\Scripts\Activate.ps1
# macOS / Linux :
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Initialiser les données (8 500 documents)

```bash
python seed.py
```

### 4. Exécuter les démonstrations ou lancer l'application

```bash
# Démonstrations par base
python mongo_service.py
python redis_service.py
python chroma_service.py

# Interface Web
streamlit run app.py

# Menu terminal
python main.py
```

## Flux entre les bases

1. **Recherche par ville (`Redis <-> MongoDB`) :** lecture de `cache:city:{ville}:{dates}` dans Redis ; en cas de MISS, requête MongoDB puis mise en cache JSON (`SETEX`, TTL 60 s).
2. **Recherche par description (`ChromaDB -> MongoDB`) :** recherche vectorielle cosinus dans ChromaDB retournant les 5 meilleurs `hotel_id`, puis enrichissement complet (fiches, tarifs, derniers avis) depuis MongoDB.
3. **Réservation sans double réservation (`Redis -> MongoDB`) :** acquisition atomique du verrou `lock:room:{room_id}` (`NX EX 30`), vérification du non-chevauchement des dates et écriture dans MongoDB, invalidation du cache de la ville, puis libération atomique du verrou via script Lua.
