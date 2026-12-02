# AGENTS.md — Instructions pour les assistants IA de l'équipe RESERVHOTEL

Ce fichier sert de briefing automatique pour tout assistant IA travaillant sur ce dépôt avec un membre de l'équipe (Personne 2 ou Personne 3). Lis-le intégralement avant de modifier le moindre fichier.

---

## 1. Contexte du projet

- **Sujet (en français) :** Réservation hôtelière — *Un site de recherche et de réservation de chambres d'hôtel.*
- **Architecture Persistance Polyglotte (Docker Compose) :**
  - **MongoDB 7** (`localhost:27017`, base `reservhotel_db`) : catalogue (500 hôtels, 3 000 chambres, 4 000 avis, 1 000 réservations initiales) + vérification durable du non-chevauchement des dates.
  - **Redis 7** (`localhost:6379`) : cache des recherches par ville (`TTL 60 s`) + verrou atomique anti-double réservation (`SET NX EX 30` + unlock Lua) + bonus 2 réservations simultanées.
  - **ChromaDB 1.0.15** (`localhost:8000`) : recherche sémantique par description (*« hôtel calme près de la mer »*) et hybride (sens + filtres métadonnées).
- **Documentation de référence dans le dépôt :**
  - `docs/PLAN_DETAILLE_EQUIPE.md` (architecture, schémas JSON, contrats Python, justifications CAP)
  - `docs/GUIDE_PERSONNE_2_REDIS.md`
  - `docs/GUIDE_PERSONNE_3_CHROMADB.md`

---

## 2. Ce qui est DÉJÀ FAIT et VERROUILLÉ (ne pas casser)

Les fichiers suivants constituent le socle déjà terminé, testé en direct et poussé sur `main` :

- `docker-compose.yml` — lance `mongo:7`, `redis:7-alpine`, `chromadb/chroma:1.0.15` (version alignée avec `chromadb>=1.0.0`).
- `config.py` — constantes centralisées (`MONGO_*`, `REDIS_*`, `CHROMA_*`, `VILLES`).
- `requirements.txt` — toutes les dépendances Python nécessaires.
- `seed.py` — génère 8 500 documents déterministes (`RANDOM_SEED = 42` pour que toute l'équipe ait exactement les mêmes IDs `H0001`..`H0500`, `R0001_01`..`R0500_06`) et 7 index MongoDB.
- `mongo_service.py` — 100 % fonctionnel et sérialisable en JSON (IDs string, aucun `ObjectId`). Exporte déjà :
  - `search_hotels_by_city(ville, date_debut=None, date_fin=None) -> list[dict]`
  - `get_available_rooms(hotel_id, date_debut, date_fin) -> list[dict]`
  - `get_hotels_by_ids(hotel_ids) -> list[dict]` (préserve l'ordre + ajoute `avis_recents`)
  - `get_all_hotels_for_indexing() -> list[dict]`
  - `create_reservation_in_mongo(client_nom, hotel_id, room_id, date_debut, date_fin) -> dict`
  - `get_database_stats() -> dict`
  - `query_1_filtered_hotels(...)` et `query_2_city_stats_aggregation()`

**Règle stricte anti-conflit Git :**
- Ne modifie **pas** `mongo_service.py`, `seed.py`, `docker-compose.yml` ni `config.py` (sauf bug avéré explicitement signalé par l'utilisateur).
- Ne pousse **jamais** directement sur `main` : travaille toujours sur une branche dédiée (`feat/redis` ou `feat/chromadb`).

---

## 3. Première étape obligatoire : identifier le rôle du membre

Si le membre ne précise pas son rôle, demande-lui d'abord : **« Travailles-tu sur la partie Redis (Personne 2) ou ChromaDB + intégration (Personne 3) ? »**

### Si le membre est sur la partie Redis (branche `feat/redis`)
- **Fichier unique à modifier :** `redis_service.py` (squelette déjà prêt avec les signatures exactes attendues par `app.py` et `main.py`).
- **Conserver exactement les signatures existantes :**
  1. `get_hotels_by_city_cached(ville, date_debut=None, date_fin=None) -> dict`  
     Implémenter le pattern *Cache-Aside* (`GET` puis `SETEX` avec `CACHE_TTL_SECONDS` en appelant `search_hotels_by_city`). Retourner exactement :  
     `{"source": "REDIS_CACHE" | "MONGODB", "ttl": int, "duration_ms": float, "data": list[dict]}`
  2. `invalidate_city_cache(ville) -> int`  
     Supprimer les clés `cache:city:{ville_lower}:*` via `scan_iter` + `delete`.
  3. `acquire_room_lock(room_id, ttl_seconds=LOCK_TTL_SECONDS) -> str | None`  
     Verrou atomique `r.set(f"lock:room:{room_id}", token, nx=True, ex=ttl_seconds)` avec `token = str(uuid.uuid4())`.
  4. `release_room_lock(room_id, token) -> bool`  
     Utiliser `UNLOCK_LUA_SCRIPT` déjà présent dans le fichier via `r.eval(...)`.
  5. `book_room_safely(client_nom, hotel_id, room_id, date_debut, date_fin, simulate_delay=0.0) -> dict`  
     Acquérir le verrou -> si `None`, refuser immédiatement (`"locked_by_redis": True`) -> dans `try/finally`, attendre `simulate_delay` si > 0, appeler `create_reservation_in_mongo(...)`, invalider le cache de la ville si succès, et toujours libérer le verrou dans `finally`.
  6. `demo_concurrent_reservations(hotel_id="H0001", room_id="R0001_01", date_debut="2026-12-20", date_fin="2026-12-25") -> list[dict]`  
     **Bonus du sujet :** lancer 2 threads (`Alice` et `Bob`) synchronisés avec `threading.Barrier(2)` et `simulate_delay=0.4` sur la même chambre, nettoyer la réservation de test après si besoin ou utiliser une date dédiée, et démontrer qu'un seul thread obtient le verrou et réserve tandis que l'autre est bloqué par Redis.
  7. Bloc `if __name__ == "__main__":` démontrant les 2 usages obligatoires :
     - Cache MISS -> Cache HIT + compte à rebours `TTL` sur `"Agadir"`
     - Verrou actif (`SET ... NX EX` + `GET`) + test de 2 réservations simultanées.

### Si le membre est sur la partie ChromaDB + Intégration (branche `feat/chromadb`)
- **Fichier principal :** `chroma_service.py` (et personnalisation éventuelle de `app.py` / `main.py` qui appellent déjà ces fonctions).
- **Conserver exactement les signatures existantes :**
  1. `get_chroma_collection()`  
     Connexion via `chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)` et `get_or_create_collection(name=CHROMA_COLLECTION_NAME, metadata={"hnsw:space": "cosine"})`.
  2. `sync_hotels_to_chroma(force_reindex=False) -> int`  
     Si `collection.count() >= 500` et `not force_reindex`, retourner le compteur. Sinon lire `get_all_hotels_for_indexing()` (de `mongo_service.py`) et indexer par lots de 100 avec `collection.upsert(ids=..., documents=..., metadatas=...)` (`ville`, `prix_min`, `etoiles`, `note_moyenne`, `nom`).
  3. `search_by_description(query_text, n_results=5, ville=None, prix_max=None) -> list[dict]`  
     Construire le filtre `where` optionnel (`ville`, `prix_min <= prix_max`, ou `$and` des deux), exécuter `collection.query(...)`, enrichir les `hotel_ids` via `get_hotels_by_ids(hotel_ids)` (de `mongo_service.py`), attacher `"score_similarite": round(1.0 - dist, 3)` à chaque fiche et retourner la liste.
  4. Bloc `if __name__ == "__main__":` démontrant les 2 requêtes obligatoires :
     - Recherche sémantique pure : `« hôtel calme près de la mer »` (`n_results=5`) avec scores de similarité.
     - Recherche hybride : `« idéal pour famille avec piscine »` avec filtre `ville="Marrakech"`.

---

## 4. Style de code, UI et comportement imposés à l'agent

Applique ces règles strictement sur tout le code produit :

### Style de commentaires & propreté du code
- **Aucun commentaire inutile ou « style IA »** : pas de gros docstrings de début de fichier qui répètent l'évidence, pas de commentaires redondants sur des lignes triviales.
- **Ton direct et humain** : commente uniquement une logique non évidente ou un vrai `TODO`.
- **Interdit dans les fichiers de code :**
  - Aucune bannière décorative (`---`, `===`, `***`, `###`).
  - Aucun emoji dans les commentaires ou logs terminal.
  - Aucun label artificiel de rôle (`Personne 1`, `Personne 2`, `Personne 3`, `Responsabilité : ...`) dans le code source ou les chaînes affichées à l'utilisateur.

### Règles Interface Streamlit (`app.py`)
- Le site doit ressembler à un vrai site en français intitulé **Réservation hôtelière** (*Un site de recherche et de réservation de chambres d'hôtel.*).
- **Éviter le jargon technique sur l'interface utilisateur** : ne pas afficher de bannières du type `MongoDB · Redis · ChromaDB` dans les titres ou onglets.
- Ne jamais utiliser `use_container_width` (déprécié dans Streamlit >= 1.57) : utiliser `width="stretch"` ou `width="content"`.
- Préférer les icônes Material Symbols (`:material/icon_name:`) aux emojis, `border=True` pour les cartes, et toujours passer un `alt=` descriptif sur `st.dataframe` / graphiques.

### Méthode de travail & pédagogie (important pour les études !)
- **Vérifier en direct avant de dire « terminé »** : après chaque implémentation, exécute réellement le module (`python redis_service.py` ou `python chroma_service.py`) contre les conteneurs Docker démarrés (`docker compose up -d`) et vérifie qu'il n'y a aucune erreur dans `app.py` et `main.py`.
- **Expliquer simplement pour que l'étudiant maîtrise sa soutenance** : ne te contente pas de générer du code en silence. Explique clairement au membre *ce qui a été exécuté*, *comment le visualiser concrètement* (ex. `redis-cli MONITOR` / `TTL` / `GET` pour Redis, inspection des distances cosinus pour ChromaDB), et les points clés à dire au prof (flux inter-bases + théorème CAP).
- **Rester concis, structuré et pratique** : guide l'utilisateur étape par étape sans l'inonder de théorie inutile.
