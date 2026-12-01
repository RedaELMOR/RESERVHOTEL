# 🔴 Guide Complet — Personne 2 (Redis : Cache, Verrou Atomique & Bonus Concurrence)

Ce guide explique exactement quoi faire après avoir cloné `RESERVHOTEL` pour réussir toute la partie **Redis** et préparer votre soutenance orale.

---

## 1. Mise en route sur votre machine

```bash
git clone https://github.com/RedaELMOR/RESERVHOTEL.git
cd RESERVHOTEL
git checkout -b feat/redis

# 1. Démarrer MongoDB, Redis et ChromaDB
docker compose up -d

# 2. Créer votre environnement Python et installer les paquets
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # (ou source .venv/bin/activate sur Mac/Linux)
pip install -r requirements.txt

# 3. Charger les 8 500 documents dans MongoDB (créés par Personne 1)
python seed.py
```

---

## 2. Votre fichier unique à compléter : `redis_service.py`

Vous n'avez besoin de modifier **que `redis_service.py`** (zéro conflit Git avec Personne 1 et Personne 3 !).  
Ouvrez `redis_service.py` et complétez les 4 blocs marqués `TODO (Personne 2)` :

### A. `get_hotels_by_city_cached(ville, date_debut, date_fin)` — Pattern *Cache-Aside*
1. Construisez la clé via `_build_city_cache_key(ville, date_debut, date_fin)`.
2. Appelez `cached = r.get(cache_key)` :
   - **Si `cached is not None` (CACHE HIT) :**
     - `hotels = json.loads(cached)`
     - `ttl = r.ttl(cache_key)`
     - Retournez `{"source": "REDIS_CACHE", "ttl": ttl, "duration_ms": ..., "data": hotels}`.
   - **Si `cached is None` (CACHE MISS) :**
     - Interrogez MongoDB via `hotels = search_hotels_by_city(ville, date_debut, date_fin)` (déjà importé depuis `mongo_service.py` !).
     - Enregistrez en RAM avec expiration automatique : `r.setex(cache_key, CACHE_TTL_SECONDS, json.dumps(hotels))`.
     - Retournez `{"source": "MONGODB", "ttl": CACHE_TTL_SECONDS, "duration_ms": ..., "data": hotels}`.

### B. `acquire_room_lock(room_id, ttl_seconds)` & `release_room_lock(room_id, token)` — Verrou Atomique
- **Acquisition :**
  ```python
  token = str(uuid.uuid4())
  acquired = r.set(f"lock:room:{room_id}", token, nx=True, ex=ttl_seconds)
  return token if acquired else None
  ```
  - Pourquoi `nx=True` ? *Not Exists* : Redis garantit de manière **atomique** (exécuteur mono-threadé) qu'un seul client obtient `True` si deux requêtes arrivent à la même microseconde.
  - Pourquoi `ex=30` ? *Expiration automatique* : évite un blocage infini (*deadlock*) si le processus Python plante avant de libérer le verrou !
- **Libération sécurisée :**
  ```python
  res = r.eval(UNLOCK_LUA_SCRIPT, 1, f"lock:room:{room_id}", token)
  return bool(res)
  ```
  - Le script Lua vérifie que le verrou appartient toujours à `token` avant de le supprimer (`DEL`).

### C. `book_room_safely(...)`
1. Acquérir le verrou sur `room_id`. Si `token is None`, renvoyer immédiatement un refus (`"Chambre en cours de réservation (Verrou Redis actif)"`).
2. Dans un bloc `try ... finally` :
   - Si `simulate_delay > 0` : `time.sleep(simulate_delay)` (permet de bien visualiser le verrou actif pendant la démo !).
   - Appeler `res = create_reservation_in_mongo(client_nom, hotel_id, room_id, date_debut, date_fin)`.
   - Si `res["success"]` est vrai : appeler `invalidate_city_cache(res["reservation"]["ville"])`.
   - Dans `finally` : appeler `release_room_lock(room_id, token)`.

### D. `demo_concurrent_reservations(...)` — Le Bonus du Sujet !
Utilisez `threading.Barrier(2)` pour lancer **Alice** et **Bob** au même instant exact sur la chambre `R0001_01` avec `simulate_delay=0.4` :
- Le Thread gagnant acquiert `lock:room:R0001_01`, réserve dans MongoDB et obtient `CONFIRMEE`.
- Le Thread perdant reçoit `None` sur `SET ... NX` en `< 1 ms` et affiche proprement le refus sans aucune double réservation !

---

## 3. Ce que vous devez montrer et expliquer à la soutenance (2 min)

1. **Commande / Démonstration 1 — Cache & TTL :**
   - 1re recherche sur `"Agadir"` → `MISS` (~15-30 ms depuis MongoDB), clé créée avec `TTL = 60s`.
   - 2e recherche sur `"Agadir"` → `HIT` (`< 1 ms` depuis la RAM Redis), `TTL` qui décrémente (`57s`, `56s`...).
2. **Commande / Démonstration 2 — Verrou `SET NX EX` & Bonus Concurrence :**
   - Lancer `demo_concurrent_reservations()` et montrer en direct les 2 threads simultanés : 1 seul passe, l'autre est bloqué par Redis.
3. **Justification Théorème CAP :**
   - Redis travaille **en mémoire vive (RAM)** pour une latence sub-milliseconde et une exécution **atomique** des commandes (`SET NX EX`). Les données qu'il stocke ici (cache 60s et verrou 30s) sont **éphémères par nature**, tandis que la vérité durable (CP) reste dans MongoDB.
