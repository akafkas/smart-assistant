import redis.asyncio as redis
from functools import lru_cache
from vector_backend.config import settings

@lru_cache
def get_redis() -> redis.Redis:
    return redis.from_url(
        str(settings.redis_url),
        decode_responses=False,
        health_check_interval=30,
    )
