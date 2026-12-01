# 🏨 RESERVHOTEL — Réservation Hôtelière en Persistance Polyglotte

Projet de **Bases de Données Avancées (Sujet 5)** mettant en œuvre une architecture **NoSQL Polyglotte** avec **MongoDB**, **Redis** et **ChromaDB**, orchestrée sous **Docker Compose**.

---

## 🏗️ Architecture & Répartition de l'Équipe (3 Membres)

| Membre | Base de Données | Modèle & CAP | Fichiers Principaux | Responsabilités |
| :--- | :--- | :--- | :--- | :--- |
| **Personne 1** | **MongoDB 7** | Orientée Documents (**CP**) | `docker-compose.yml`, `seed.py`, `mongo_service.py` | Infrastructure Docker, génération de 8 500 documents réalistes, catalogue hôtels/chambres/avis, réservations durables sans chevauchement, 2 requêtes MongoDB (filtre + agrégation). |
| **Personne 2** | **Redis 7** | Clé-Valeur en RAM (**Éphémère / Atomique**) | `redis_service.py` | Cache des recherches par ville avec TTL (`SETEX` / `GET` / `TTL`), verrou distribué anti-double réservation (`SET ... NX EX 30` + Lua), **Bonus : test multi-thread de 2 réservations simultanées**. |
| **Personne 3** | **ChromaDB** | Base Vectorielle (**HNSW Cosinus**) | `chroma_service.py`, `app.py`, `main.py` | Indexation vectorielle des 500 descriptions d'hôtels, recherche sémantique pure (*« hôtel calme près de la mer »*) et hybride (*sens + filtre ville/prix*), intégration finale CLI & Web Streamlit. |

---

## 🚀 Démarrage Rapide (Pour les 3 membres)

### 1. Lancer les 3 bases de données avec Docker Compose
```bash
docker compose up -d
docker compose ps
```
- **MongoDB** : `localhost:27017` (`reservhotel_db`)
- **Redis** : `localhost:6379`
- **ChromaDB** : `http://localhost:8000`

### 2. Installer les dépendances Python
```bash
python -m venv .venv
# Sur Windows PowerShell :
.\.venv\Scripts\Activate.ps1
# Sur macOS / Linux :
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Peupler la base de données (8 500 documents reproductibles)
```bash
python seed.py
```
> Grâce à `RANDOM_SEED = 42`, les 3 membres de l'équipe obtiennent **exactement les mêmes identifiants** (`H0001`..`H0500`, `R0001_01`..`R0500_06`) sur leurs machines respectives.

### 4. Tester chaque module ou lancer l'application
```bash
# Tester la partie Personne 1 (MongoDB + 2 requêtes obligatoires) :
python mongo_service.py

# Tester la partie Personne 2 (Redis cache + verrou + concurrence) :
python redis_service.py

# Tester la partie Personne 3 (ChromaDB recherche vectorielle) :
python chroma_service.py

# Lancer le site Web Streamlit :
streamlit run app.py

# Ou lancer le menu interactif dans le terminal :
python main.py
```

---

## 🔄 Flux de communication entre les 3 bases

1. **Recherche par ville (`Redis ↔ MongoDB`) :**
   - L'application interroge `GET cache:city:{ville}:{dates}` dans **Redis**.
   - En cas de **MISS**, elle lit **MongoDB**, puis enregistre le résultat JSON dans **Redis** avec un `TTL` de `60 s` (`SETEX`). En cas de **HIT**, la réponse est servie en `< 1 ms` depuis la RAM.
2. **Recherche par description (`ChromaDB → MongoDB`) :**
   - La requête en langage naturel (*« hôtel calme près de la mer »*) est vectorisée et comparée par similarité cosinus dans **ChromaDB**, qui renvoie les 5 meilleurs `hotel_id` + scores.
   - **MongoDB** enrichit ces identifiants avec les fiches complètes, tarifs et derniers avis (`get_hotels_by_ids`).
3. **Réservation sans double réservation (`Redis → MongoDB`) :**
   - **Redis** pose un verrou exclusif temporaire `SET lock:room:{room_id} {token} NX EX 30`. Si un second client clique au même instant, Redis renvoie `None` et bloque immédiatement l'accès concurrent.
   - Le détenteur du verrou vérifie la disponibilité des dates dans **MongoDB**, insère la réservation confirmée, invalide le cache de la ville, puis libère atomiquement le verrou.

---

## 🌿 Workflow Git en Équipe (Zéro Conflit)

Chaque membre travaille sur sa propre branche et son propre fichier de service :

```bash
# Personne 2 (Redis) :
git checkout -b feat/redis
# Compléter les blocs TODO (Personne 2) dans redis_service.py
git add redis_service.py
git commit -m "feat(redis): add city search cache, atomic room lock and concurrency demo"
git push -u origin feat/redis

# Personne 3 (ChromaDB + UI) :
git checkout -b feat/chromadb
# Compléter les blocs TODO (Personne 3) dans chroma_service.py (et personnaliser app.py / main.py)
git add chroma_service.py app.py main.py
git commit -m "feat(chroma): add hotel description indexing and semantic/hybrid search"
git push -u origin feat/chromadb
```
