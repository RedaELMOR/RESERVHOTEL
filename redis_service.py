from __future__ import annotations

import json
import threading
import time
import uuid
import redis

from config import (
    CACHE_TTL_SECONDS,
    LOCK_TTL_SECONDS,
    REDIS_DB,
    REDIS_HOST,
    REDIS_PORT,
)
from mongo_service import create_reservation_in_mongo, search_hotels_by_city

_redis_client: redis.Redis | None = None

# Libère le verrou uniquement si le token correspond au propriétaire actuel
UNLOCK_LUA_SCRIPT = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            db=REDIS_DB,
            decode_responses=True,
            socket_connect_timeout=5,
        )
    return _redis_client


def _build_city_cache_key(ville: str, date_debut: str | None = None, date_fin: str | None = None) -> str:
    v = ville.strip().lower()
    d1 = date_debut or "all"
    d2 = date_fin or "all"
    return f"cache:city:{v}:{d1}:{d2}"


def get_hotels_by_city_cached(
    ville: str,
    date_debut: str | None = None,
    date_fin: str | None = None,
) -> dict:
    # TODO: lire cache_key dans Redis (GET).
    # HIT -> retourner {"source": "REDIS_CACHE", "ttl": r.ttl(key), "duration_ms": ..., "data": json.loads(cached)}
    # MISS -> appeler search_hotels_by_city(...), stocker avec r.setex(key, CACHE_TTL_SECONDS, json.dumps(hotels)),
    #         puis retourner {"source": "MONGODB", "ttl": CACHE_TTL_SECONDS, "duration_ms": ..., "data": hotels}
    t0 = time.perf_counter()
    hotels = search_hotels_by_city(ville=ville, date_debut=date_debut, date_fin=date_fin)
    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "source": "MONGODB",
        "ttl": None,
        "duration_ms": duration_ms,
        "data": hotels,
    }


def invalidate_city_cache(ville: str) -> int:
    # TODO: supprimer les clés correspondant à f"cache:city:{ville.strip().lower()}:*" via scan_iter + delete
    return 0


def acquire_room_lock(room_id: str, ttl_seconds: int = LOCK_TTL_SECONDS) -> str | None:
    # TODO: poser un verrou atomique avec r.set(f"lock:room:{room_id}", token, nx=True, ex=ttl_seconds)
    # Retourner le token (str(uuid.uuid4())) si acquis, sinon None
    raise NotImplementedError("acquire_room_lock non implémenté")


def release_room_lock(room_id: str, token: str) -> bool:
    # TODO: exécuter r.eval(UNLOCK_LUA_SCRIPT, 1, f"lock:room:{room_id}", token)
    raise NotImplementedError("release_room_lock non implémenté")


def book_room_safely(
    client_nom: str,
    hotel_id: str,
    room_id: str,
    date_debut: str,
    date_fin: str,
    simulate_delay: float = 0.0,
) -> dict:
    # TODO: acquérir le verrou via acquire_room_lock(room_id).
    # Si None -> retourner {"success": False, "locked_by_redis": True, "error": "Chambre en cours de réservation."}
    # Sinon dans try/finally : time.sleep(simulate_delay), create_reservation_in_mongo(...),
    # invalidate_city_cache(...) si succès, et release_room_lock(room_id, token) dans finally.
    return create_reservation_in_mongo(
        client_nom=client_nom,
        hotel_id=hotel_id,
        room_id=room_id,
        date_debut=date_debut,
        date_fin=date_fin,
    )


def demo_concurrent_reservations(
    hotel_id: str = "H0001",
    room_id: str = "R0001_01",
    date_debut: str = "2026-12-20",
    date_fin: str = "2026-12-25",
) -> list[dict]:
    # TODO: lancer 2 threads synchronisés avec threading.Barrier(2) appelant book_room_safely(..., simulate_delay=0.5)
    # sur la même chambre et retourner les résultats des deux threads
    raise NotImplementedError("demo_concurrent_reservations non implémenté")


if __name__ == "__main__":
    r = get_redis_client()
    print("Redis ping:", r.ping())
