"""Middlewares ASGI puros: contexto de petición, cabeceras de seguridad y errores 500."""

import logging
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from srl_api.errors import error_response
from srl_api.logs import request_id_var

access_logger = logging.getLogger("srl_api.access")
error_logger = logging.getLogger("srl_api.error")

CSP = "default-src 'none'; frame-ancestors 'none'"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-site",
}
HSTS = "max-age=31536000; includeSubDomains"


class RequestContextMiddleware:
    """Capa exterior: request id, cabeceras en toda respuesta y log de acceso."""

    def __init__(self, app: ASGIApp, *, hsts: bool, csp_exempt_paths: frozenset[str]) -> None:
        self.app = app
        self.hsts = hsts
        self.csp_exempt_paths = csp_exempt_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Siempre se genera aquí: un id enviado por el cliente podría falsear los logs.
        request_id = uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        status = 500

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers.update(SECURITY_HEADERS)
                headers["X-Request-ID"] = request_id
                if scope["path"] not in self.csp_exempt_paths:
                    headers["Content-Security-Policy"] = CSP
                if self.hsts:
                    headers["Strict-Transport-Security"] = HSTS
                # Los endpoints de datos fijarán su propia caché; el resto no se guarda.
                headers.setdefault("Cache-Control", "no-store")
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            access_logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    # Plantilla (`/champions/{id}`), nunca la URL literal.
                    "route": getattr(scope.get("route"), "path", None),
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                },
            )
            request_id_var.reset(token)


class ErrorBoundaryMiddleware:
    """Capa interior: convierte excepciones no controladas en un 500 genérico.

    Va por dentro de CORS para que el navegador pueda leer el error.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            error_logger.error("unhandled_error", exc_info=exc)
            if started:
                raise  # Ya no se puede cambiar la respuesta: que el servidor corte.
            await error_response(500)(scope, receive, send)
