# 🟣 Guide Complet — Personne 3 (ChromaDB : Recherche Vectorielle & Intégration Finale)

Ce guide explique exactement quoi faire après avoir cloné `RESERVHOTEL` pour réussir toute la partie **ChromaDB + Intégration** et préparer votre soutenance orale.

---

## 1. Mise en route sur votre machine

```bash
git clone https://github.com/RedaELMOR/RESERVHOTEL.git
cd RESERVHOTEL
git checkout -b feat/chromadb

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

## 2. Vos fichiers : `chroma_service.py` (+ `app.py` / `main.py` déjà pré-câblés !)

Les interfaces `app.py` (Streamlit) et `main.py` (Menu Terminal) sont déjà prêtes et appellent directement vos fonctions de `chroma_service.py` ! Vous pouvez bien sûr améliorer leur design si vous le souhaitez.

Dans `chroma_service.py`, complétez les 3 blocs marqués `TODO (Personne 3)` :

### A. `get_chroma_collection()`
Connectez-vous au conteneur Docker ChromaDB (`localhost:8000`) :
```python
client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
collection = client.get_or_create_collection(
    name=CHROMA_COLLECTION_NAME,
    metadata={"hnsw:space": "cosine"},
)
return collection
```
> **Astuce qualité sémantique en français :** L'embedding par défaut de ChromaDB (`ONNXMiniLM_L6_V2`) fonctionne immédiatement sans GPU ni clé API (téléchargé automatiquement au 1er lancement). Si vous voulez des résultats encore plus fins sur les synonymes français, vous pouvez installer `sentence-transformers` et passer `SentenceTransformerEmbeddingFunction(model_name="paraphrase-multilingual-MiniLM-L12-v2")`.

### B. `sync_hotels_to_chroma(force_reindex=False)`
1. Vérifiez si la collection contient déjà les 500 hôtels (`if collection.count() >= 500 and not force_reindex: return collection.count()`).
2. Récupérez les 500 hôtels depuis MongoDB grâce à la fonction de la Personne 1 :
   ```python
   hotels = get_all_hotels_for_indexing()
   ```
3. Insérez par lots (*batches*) de 100 documents avec `collection.upsert(ids=..., documents=..., metadatas=...)` en incluant dans `metadatas` : `ville`, `prix_min` (float), `etoiles` (int), `note_moyenne` (float), `nom` (str).

### C. `search_by_description(query_text, n_results=5, ville=None, prix_max=None)`
1. Construisez le dictionnaire `where` optionnel pour filtrer les métadonnées dans ChromaDB :
   - Si `ville` et `prix_max` : `{"$and": [{"ville": ville}, {"prix_min": {"$lte": float(prix_max)}}]}`
   - Si seulement `ville` : `{"ville": ville}`
   - Si seulement `prix_max` : `{"prix_min": {"$lte": float(prix_max)}}`
2. Exécutez `res = collection.query(query_texts=[query_text], n_results=n_results, where=where)`.
3. Récupérez `hotel_ids = res["ids"][0]` et `distances = res["distances"][0]`.
4. **Flux ChromaDB → MongoDB :** Appelez `fiches = get_hotels_by_ids(hotel_ids)` (de `mongo_service.py`) et ajoutez à chaque fiche `"score_similarite": round(1.0 - dist, 3)` !

---

## 3. Ce que vous devez montrer et expliquer à la soutenance (2 min)

1. **Requête obligatoire 1 — Recherche sémantique pure :**
   - Chercher `« hôtel calme près de la mer »` (ou `« endroit paisible face à l'océan »` sans même prononcer le mot *mer* !) et montrer les 5 meilleurs hôtels avec leurs scores de similarité cosinus.
2. **Requête obligatoire 2 — Recherche hybride (Vecteurs + Métadonnées) :**
   - Chercher `« idéal pour famille avec piscine »` combiné à `where={"ville": "Marrakech"}` et un budget max.
3. **Justification Base Vectorielle & Synthèse Polyglotte :**
   - Expliquer pourquoi une recherche par mots-clés (`LIKE` / `$regex`) échoue sur des synonymes (*paisible / calme*, *océan / plage / littoral*), alors que l'index **HNSW Cosinus** de ChromaDB capture la proximité de sens dans l'espace vectoriel, puis délègue à **MongoDB** la récupération des données transactionnelles à jour.
