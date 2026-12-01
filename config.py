import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "reservhotel_db")

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "60"))
LOCK_TTL_SECONDS = int(os.getenv("LOCK_TTL_SECONDS", "30"))

CHROMA_HOST = os.getenv("CHROMA_HOST", "localhost")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
CHROMA_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "hotels_descriptions")

VILLES = [
    "Agadir",
    "Marrakech",
    "Tanger",
    "Essaouira",
    "Casablanca",
    "Fès",
    "Rabat",
    "Chefchaouen",
    "Ouarzazate",
    "Dakhla",
]
