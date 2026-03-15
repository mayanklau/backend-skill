# Caching & Session Reference

## When to Cache
```
Cache READS that are: expensive to compute, frequently accessed, acceptable to be stale
NEVER cache: writes, auth tokens (use short-lived JWTs instead), unique per-request data
```

## Redis Setup (FastAPI + redis-py async)
```python
# src/cache/redis.py
import redis.asyncio as redis
import json
from typing import Any
from ..config import settings

pool = redis.ConnectionPool.from_url(
    settings.REDIS_URL,
    max_connections=50,
    decode_responses=True,
)

async def get_redis() -> redis.Redis:
    return redis.Redis(connection_pool=pool)

class CacheService:
    def __init__(self, client: redis.Redis):
        self.client = client

    async def get(self, key: str) -> Any | None:
        val = await self.client.get(key)
        return json.loads(val) if val else None

    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        await self.client.setex(key, ttl, json.dumps(value, default=str))

    async def delete(self, key: str) -> None:
        await self.client.delete(key)

    async def invalidate_pattern(self, pattern: str) -> int:
        keys = await self.client.keys(pattern)
        if keys:
            return await self.client.delete(*keys)
        return 0
```

## Cache Decorator Pattern
```python
# src/cache/decorators.py
from functools import wraps
import hashlib, json

def cached(ttl: int = 300, key_prefix: str = ""):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, cache: CacheService = None, **kwargs):
            if not cache:
                return await func(*args, **kwargs)
            key_data = f"{key_prefix}:{func.__name__}:{json.dumps(kwargs, sort_keys=True, default=str)}"
            cache_key = hashlib.md5(key_data.encode()).hexdigest()
            
            cached_val = await cache.get(cache_key)
            if cached_val is not None:
                return cached_val
            
            result = await func(*args, **kwargs)
            await cache.set(cache_key, result, ttl=ttl)
            return result
        return wrapper
    return decorator

# Usage:
@cached(ttl=600, key_prefix="resource")
async def get_resource_by_id(resource_id: str, cache: CacheService = None):
    return await repo.get_by_id(resource_id)
```

## Cache Key Conventions
```
resource:{id}                     → single entity
resources:list:{user_id}:{page}   → paginated lists
user:{id}:permissions             → permissions cache
rate_limit:{ip}:{endpoint}        → rate limiting
session:{session_id}              → user session
```

## Cache Invalidation Strategies

### 1. TTL-based (simplest)
```python
await cache.set("resource:123", data, ttl=300)  # expire after 5 min
```

### 2. Write-through (invalidate on write)
```python
async def update_resource(id, data):
    result = await repo.update(id, data)
    await cache.delete(f"resource:{id}")          # invalidate
    await cache.invalidate_pattern(f"resources:list:*")  # invalidate lists
    return result
```

### 3. Cache-aside (read-through)
```python
async def get_resource(id: str) -> Resource:
    cached = await cache.get(f"resource:{id}")
    if cached:
        return Resource(**cached)
    resource = await repo.get_by_id(id)
    if resource:
        await cache.set(f"resource:{id}", resource.model_dump(), ttl=300)
    return resource
```

## Redis Distributed Lock (for concurrency)
```python
async def acquire_lock(client: redis.Redis, key: str, ttl: int = 30) -> bool:
    return await client.set(f"lock:{key}", "1", nx=True, ex=ttl)

async def release_lock(client: redis.Redis, key: str) -> None:
    await client.delete(f"lock:{key}")

# Usage for one-at-a-time critical sections:
async def process_payment(payment_id: str):
    if not await acquire_lock(redis_client, f"payment:{payment_id}"):
        raise ConflictError("Payment already being processed")
    try:
        return await _do_process(payment_id)
    finally:
        await release_lock(redis_client, f"payment:{payment_id}")
```

## Session Storage (server-side sessions)
```python
# Use Redis for session store (prefer stateless JWT, but sessions for admin/web)
SESSION_PREFIX = "session:"
SESSION_TTL = 86400  # 24 hours

async def create_session(user_id: str, metadata: dict) -> str:
    session_id = secrets.token_urlsafe(32)
    data = {"user_id": user_id, "created_at": datetime.utcnow().isoformat(), **metadata}
    await cache.set(f"{SESSION_PREFIX}{session_id}", data, ttl=SESSION_TTL)
    return session_id

async def get_session(session_id: str) -> dict | None:
    return await cache.get(f"{SESSION_PREFIX}{session_id}")

async def delete_session(session_id: str) -> None:
    await cache.delete(f"{SESSION_PREFIX}{session_id}")
```

## In-Memory Cache (single process, no Redis needed)
```python
from cachetools import TTLCache
from functools import lru_cache

# Thread-safe TTL cache (for sync code or startup data)
_cache: TTLCache = TTLCache(maxsize=1000, ttl=300)

# For immutable config / rarely-changing data
@lru_cache(maxsize=128)
def get_config_value(key: str) -> str:
    return db.sync_get_config(key)
```

## Cache Stampede Prevention (using locks)
```python
async def get_with_lock(key: str, factory, ttl: int = 300):
    """Prevents multiple concurrent cache misses hitting DB simultaneously."""
    val = await cache.get(key)
    if val: return val
    
    lock_key = f"rebuilding:{key}"
    if await redis.set(lock_key, "1", nx=True, ex=30):
        try:
            val = await factory()
            await cache.set(key, val, ttl=ttl)
        finally:
            await redis.delete(lock_key)
        return val
    else:
        # Another process is rebuilding, wait and retry
        await asyncio.sleep(0.1)
        return await cache.get(key)  # May still be None, handle gracefully
```
