import json
import redis
from flask import current_app


def _get_client():
    url = current_app.config.get("REDIS_URL", "redis://localhost:6379/0")
    return redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=1)


def cache_get(key):
    try:
        raw = _get_client().get(key)
        return json.loads(raw) if raw is not None else None
    except (redis.RedisError, json.JSONDecodeError):
        return None


def cache_set(key, value, ttl=120):
    try:
        _get_client().setex(key, ttl, json.dumps(value))
    except redis.RedisError:
        pass


def cache_invalidate_prefix(prefix):
    try:
        client = _get_client()
        keys = list(client.scan_iter(match=f"{prefix}*"))
        if keys:
            client.delete(*keys)
    except redis.RedisError:
        pass
