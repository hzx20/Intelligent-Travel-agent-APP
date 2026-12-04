"""HTTP boundaries and correlation for planning requests."""

import hashlib
import logging
import re
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

logger = logging.getLogger("uvicorn.error")

# JSON may represent one decoded UTF-8 byte with several escaped wire bytes.
MAX_PLAN_BODY_BYTES = 1024 * 1024
BODY_LIMIT_DETAIL = "规划请求体过大，请缩短对话后再试。"
PLAN_SUBMISSION_PATHS = {
    "/api/clarify",
    "/api/itinerary",
    "/api/plan/stream",
    "/api/plan/jobs",
    "/api/plan/jobs/create",
    "/api/plan/jobs/create/cancel",
}
JOB_ACCESS_PATH = re.compile(r"(/api/plan/jobs/)[0-9a-f]{32}(?=/|$)", re.IGNORECASE)


def plan_job_ref(job_id):
    # Guest job IDs are bearer credentials. Join logs using a one-way reference.
    return hashlib.sha256(job_id.encode("utf-8")).hexdigest()[:24]


class _PlanJobAccessFilter(logging.Filter):
    def filter(self, record):
        # Uvicorn's access formatter receives client, method, URL, protocol and status.
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            path = args[2].partition("?")[0]
            match = JOB_ACCESS_PATH.search(path)
            if match:
                record.args = (*args[:2], path[:match.end(1)] + "{job_id}", *args[3:])
        return True


_ACCESS_FILTER = _PlanJobAccessFilter()


class PlanningRequestMiddleware:
    """Bound raw input before JSON decoding without buffering SSE responses."""

    def __init__(self, app):
        self.app = app
        logging.getLogger("uvicorn.access").addFilter(_ACCESS_FILTER)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path = scope["path"].rstrip("/")
        root = scope.get("root_path", "").rstrip("/")
        if root and path.startswith(f"{root}/"):
            path = path[len(root):]
        method = scope["method"]
        accepts_body = method == "POST" and path in PLAN_SUBMISSION_PATHS
        cancels_job = method == "DELETE" and path.startswith("/api/plan/jobs/")
        if not (accepts_body or cancels_job):
            return await self.app(scope, receive, send)

        request_id = uuid4().hex
        state = scope.setdefault("state", {})
        state["plan_request_id"] = request_id
        started = perf_counter()

        async def send_with_request_id(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
                route = getattr(scope.get("route"), "path", None)
                logger.info(
                    "plan_http request_id=%s method=%s route=%s status=%s job_ref=%s headers_ms=%.1f",
                    request_id, method, route or (path if accepts_body else "unmatched"),
                    message["status"], state.get("plan_job_ref", "-"),
                    (perf_counter() - started) * 1000,
                )
            await send(message)

        if not accepts_body:
            return await self.app(scope, receive, send_with_request_id)

        try:
            declared_size = int(Headers(scope=scope).get("content-length", "0"))
        except ValueError:
            declared_size = 0
        if declared_size > MAX_PLAN_BODY_BYTES:
            response = JSONResponse({"detail": BODY_LIMIT_DETAIL}, status_code=413)
            return await response(scope, receive, send_with_request_id)

        size = 0

        async def limited_receive():
            nonlocal size
            message = await receive()
            if message["type"] == "http.request":
                size += len(message.get("body", b""))
                if size > MAX_PLAN_BODY_BYTES:
                    raise HTTPException(413, BODY_LIMIT_DETAIL)
            return message

        await self.app(scope, limited_receive, send_with_request_id)
