import json
import logging
import os
from typing import Dict, Any, Optional
import redis.asyncio as redis

logger = logging.getLogger(__name__)

# Initialize Redis client (typically configured centrally).
redis_client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"))


def build_revenue_cache_key(
    tenant_id: str,
    property_id: str,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> str:
    """Build a strictly tenant-isolated Redis cache key."""
    if year is not None and month is not None:
        return f"revenue:{tenant_id}:{property_id}:{year:04d}-{month:02d}"
    return f"revenue:{tenant_id}:{property_id}:all"


async def get_revenue_summary(
    property_id: str,
    tenant_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Fetches revenue summary, utilizing tenant-isolated caching to improve performance.
    """
    if not tenant_id:
        raise ValueError("tenant_id is required for cache isolation")

    cache_key = build_revenue_cache_key(tenant_id, property_id, year=year, month=month)

    # Try to get from cache (gracefully degrade if Redis is unavailable)
    try:
        cached = await redis_client.get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception as e:
        logger.warning(f"Redis cache read failed for key '{cache_key}': {e}")

    # Revenue calculation is delegated to the reservation service.
    from app.services.reservations import calculate_total_revenue

    # Calculate revenue from DB
    result = await calculate_total_revenue(property_id, tenant_id, month=month, year=year)

    # Cache the result for 5 minutes under the tenant-scoped key
    try:
        await redis_client.setex(cache_key, 300, json.dumps(result))
    except Exception as e:
        logger.warning(f"Redis cache write failed for key '{cache_key}': {e}")

    return result
