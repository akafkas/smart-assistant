from functools import lru_cache

from vector_backend.config import settings
from vector_backend.libs.logging.logger import logger

from .history_repository import AbstractHistoryRepository
from .redis_history_repository import RedisHistoryRepository


@lru_cache
def get_history_repo() -> AbstractHistoryRepository:
    """FastAPI dependency hook. Builds the configured repository once per process."""
    logger.info("history_repository_selected", dual_write=settings.dual_write_pg,
                read_source=settings.read_source)
    if not settings.uses_postgres:
        return RedisHistoryRepository()

    from .postgres_history_repository import PostgresHistoryRepository
    postgres_repo = PostgresHistoryRepository()
    if not settings.dual_write_pg:
        return postgres_repo

    from .tee_repository import TeeRepository
    redis_repo = RedisHistoryRepository()
    if settings.read_source == "pg":
        return TeeRepository(primary=postgres_repo, secondary=redis_repo)
    return TeeRepository(primary=redis_repo, secondary=postgres_repo)
