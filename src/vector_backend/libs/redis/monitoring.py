import asyncio, structlog, redis.asyncio as redis
from vector_backend.config import settings

logger = structlog.get_logger()

async def redis_monitor_task() -> None:
    """
    Stream Redis commands to structlog, but skip automatic PINGs so logs stay clean.
    Reconnects with exponential back-off if Redis goes away.
    """
    url = str(settings.redis_url)
    backoff = 1

    while True:
        try:
            logger.info("redis_monitor_connecting")
            r = redis.from_url(url)                     # single connection
            async with r.monitor() as mon:
                logger.info("redis_monitor_connected")
                backoff = 1                            # reset back-off

                async for cmd in mon.listen():
                    # cmd['command'] is like "PING", "LPUSH chat:..."
                    if cmd["command"].lower().startswith("ping"):
                        continue                       # ignore health checks

                    # Only the verb and key: the remaining arguments hold
                    # conversation content and feedback.
                    parts = cmd["command"].split(" ", 2)
                    logger.info("redis_command", command=" ".join(parts[:2]),
                                db=cmd.get("db"))

        except Exception as exc:
            logger.warning("redis_monitor_disconnected",
                           error=str(exc), retry_in=backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)             # 1 → 2 → 4 … 30 s
