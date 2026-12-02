import random
import time
from typing import Dict, Tuple
from app.core.redis import get_redis_client

# Fallback ephemeral OTP store when Redis is unavailable in local dev
_EPHEMERAL_OTP_STORE: Dict[str, Tuple[str, float]] = {}


async def send_sms_otp(phone: str) -> str:
    """Generates a 6-digit OTP and stores in Redis with a 5-minute TTL."""
    otp = f"{random.randint(100000, 999999)}"
    key = f"vicare:otp:{phone.strip()}"
    try:
        redis = await get_redis_client()
        await redis.set(key, otp, ex=300)
    except Exception:
        _EPHEMERAL_OTP_STORE[key] = (otp, time.time() + 300)
    return otp


async def verify_sms_otp(phone: str, user_otp: str) -> bool:
    """Verifies user-provided OTP against Redis (or ephemeral fallback store)."""
    key = f"vicare:otp:{phone.strip()}"
    try:
        redis = await get_redis_client()
        stored = await redis.get(key)
        if stored and stored == user_otp:
            await redis.delete(key)
            return True
    except Exception:
        entry = _EPHEMERAL_OTP_STORE.get(key)
        if entry:
            stored_otp, expires_at = entry
            if time.time() <= expires_at and stored_otp == user_otp:
                _EPHEMERAL_OTP_STORE.pop(key, None)
                return True
    return False
