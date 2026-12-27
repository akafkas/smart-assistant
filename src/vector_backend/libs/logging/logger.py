import os, logging, structlog, logfire

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(message)s",
)

logfire.configure(
    token=os.getenv("LOGFIRE_TOKEN") or None,
    send_to_logfire="if-token-present",   # without a token, only log locally
    service_name="vector_backend",
    environment=os.getenv("ENVIRONMENT", "development"),
)

# ── the magic line is the StructlogProcessor
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.add_log_level,
        structlog.contextvars.merge_contextvars,
        structlog.processors.format_exc_info,

        logfire.StructlogProcessor(),          #  ← ADD THIS
        structlog.dev.ConsoleRenderer(),       #  pretty in dev
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
)
logger = structlog.get_logger()
