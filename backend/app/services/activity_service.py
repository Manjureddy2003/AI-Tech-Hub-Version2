import logging

from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)


async def record_user_activity(request, call_next):
    response = await call_next(request)
    user = getattr(request.state, "current_user", None)
    auth = getattr(request.state, "auth_service", None)
    route = request.scope.get("route")
    if user and auth and route and not route.path.endswith("/auth/me"):
        # Record operation metadata only; never credentials, chat text, or request bodies.
        try:
            await run_in_threadpool(auth.record_activity,
                user.id, route.name, request.method, request.url.path, response.status_code)
        except Exception:
            logger.exception("Could not record user activity")
    return response
