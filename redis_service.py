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
from mongo_service import create_reservation_in_mongo, get_db, search_hotels_by_city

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
    t0 = time.perf_counter()
    r = get_redis_client()
    cache_key = _build_city_cache_key(ville, date_debut, date_fin)
    cached = r.get(cache_key)
    if cached is not None:
        data = json.loads(cached)
        ttl = r.ttl(cache_key)
        return {
            "source": "REDIS_CACHE",
            "ttl": max(0, ttl),
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "data": data,
        }

    hotels = search_hotels_by_city(ville=ville, date_debut=date_debut, date_fin=date_fin)
    r.setex(cache_key, CACHE_TTL_SECONDS, json.dumps(hotels, ensure_ascii=False))
    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "source": "MONGODB",
        "ttl": CACHE_TTL_SECONDS,
        "duration_ms": duration_ms,
        "data": hotels,
    }


def invalidate_city_cache(ville: str) -> int:
    r = get_redis_client()
    keys = list(r.scan_iter(match=f"cache:city:{ville.strip().lower()}:*"))
    return int(r.delete(*keys)) if keys else 0


def acquire_room_lock(room_id: str, ttl_seconds: int = LOCK_TTL_SECONDS) -> str | None:
    token = str(uuid.uuid4())
    acquired = get_redis_client().set(
        f"lock:room:{room_id}", token, nx=True, ex=ttl_seconds
    )
    return token if acquired else None


def release_room_lock(room_id: str, token: str) -> bool:
    released = get_redis_client().eval(
        UNLOCK_LUA_SCRIPT, 1, f"lock:room:{room_id}", token
    )
    return bool(released)


def book_room_safely(
    client_nom: str,
    hotel_id: str,
    room_id: str,
    date_debut: str,
    date_fin: str,
    simulate_delay: float = 0.0,
) -> dict:
    token = acquire_room_lock(room_id)
    if token is None:
        return {
            "success": False,
            "locked_by_redis": True,
            "error": "Chambre en cours de réservation.",
        }

    try:
        if simulate_delay > 0:
            time.sleep(simulate_delay)
        result = create_reservation_in_mongo(
            client_nom=client_nom,
            hotel_id=hotel_id,
            room_id=room_id,
            date_debut=date_debut,
            date_fin=date_fin,
        )
        if result.get("success"):
            invalidate_city_cache(result["reservation"]["ville"])
        return {**result, "locked_by_redis": False}
    finally:
        release_room_lock(room_id, token)


def demo_concurrent_reservations(
    hotel_id: str = "H0001",
    room_id: str = "R0001_01",
    date_debut: str = "2026-12-20",
    date_fin: str = "2026-12-25",
) -> list[dict]:
    barrier = threading.Barrier(2)
    results: dict[str, dict] = {}

    def reserve(client_nom: str) -> None:
        barrier.wait()
        results[client_nom] = book_room_safely(
            client_nom=client_nom,
            hotel_id=hotel_id,
            room_id=room_id,
            date_debut=date_debut,
            date_fin=date_fin,
            simulate_delay=0.4,
        )

    threads = [
        threading.Thread(target=reserve, args=(client_nom,))
        for client_nom in ("Alice", "Bob")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    # Remove only the successful demo booking so repeated demonstrations stay isolated.
    reservation_ids = [
        result["reservation"]["_id"]
        for result in results.values()
        if result.get("success")
    ]
    if reservation_ids:
        get_db().reservations.delete_many({"_id": {"$in": reservation_ids}})
    return [results[name] for name in ("Alice", "Bob")]


def query_1_inspect_city_cache(ville: str = "Agadir", limit: int = 20) -> dict:
    """Inspect the city cache entry; limit is retained for the mission-sheet interface."""
    r = get_redis_client()
    key = _build_city_cache_key(ville)
    value = r.get(key)
    return {
        "key": key,
        "exists": bool(r.exists(key)),
        "ttl": int(r.ttl(key)),
        "size_bytes": len(value.encode("utf-8")) if value is not None else 0,
    }


def query_2_inspect_active_locks() -> list[dict]:
    r = get_redis_client()
    active_locks = []
    for key in r.scan_iter(match="lock:room:*"):
        active_locks.append(
            {
                "key": key,
                "holder": r.get(key),
                "ttl": int(r.ttl(key)),
            }
        )
    return active_locks


if __name__ == "__main__":
    r = get_redis_client()
    print("Redis ping:", r.ping())
    miss = get_hotels_by_city_cached("Agadir")
    hit = get_hotels_by_city_cached("Agadir")
    print(f"Cache {miss['source']} : {miss['duration_ms']} ms, TTL {miss['ttl']} s")
    print(f"Cache {hit['source']} : {hit['duration_ms']} ms, TTL {hit['ttl']} s")
    print("Inspection cache:", query_1_inspect_city_cache())

    lock_room_id = "redis-demo-inspection"
    lock_token = acquire_room_lock(lock_room_id)
    try:
        print("Verrou actif:", r.get(f"lock:room:{lock_room_id}"))
        print("Inspection verrous:", query_2_inspect_active_locks())
    finally:
        if lock_token:
            release_room_lock(lock_room_id, lock_token)

    print("Réservations simultanées:", demo_concurrent_reservations())
