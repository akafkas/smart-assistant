import uuid, structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = structlog.get_logger()

class RequestContextMiddleware(BaseHTTPMiddleware):
    """Adds request_id + client_ip (+ user_id if present) to every log line."""

    async def dispatch(self, request: Request, call_next):
        """Handle one request, logging its start, its end, and any unhandled error."""
        # --- bind context ---------------------------------------------
        structlog.contextvars.bind_contextvars(
            request_id=str(uuid.uuid4()),
            client_ip=request.client.host if request.client else "unknown",
            user_id=getattr(getattr(request.state, "user", None), "id", None),
        )

        # --- OPTIONAL: quick start log
        logger.info("http_request_started", method=request.method, path=request.url.path)

        try:
            response = await call_next(request)
        except Exception:
            logger.exception("http_request_failed")
            raise
        finally:
            # --- OPTIONAL: quick finish log
            logger.info(
                "http_request_finished",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code if "response" in locals() else 500,
            )
            # clean-up so the ID doesn’t leak to the next request
            structlog.contextvars.clear_contextvars()

        return response
