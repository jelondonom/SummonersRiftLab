"""Errores con forma única que no filtran detalles internos ni devuelven la entrada."""

from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from srl_api.logs import request_id_var


class FieldError(BaseModel):
    """Qué parámetro falló y por qué tipo de regla. Nunca el valor recibido."""

    loc: str
    type: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    fields: list[FieldError] | None = None


class ErrorResponse(BaseModel):
    """Cuerpo de cualquier error de la API."""

    error: ErrorDetail


def error_response(
    status: int,
    *,
    code: str | None = None,
    fields: list[FieldError] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Respuesta de error con mensaje genérico según el estado HTTP."""
    http_status = HTTPStatus(status)
    body = ErrorResponse(
        error=ErrorDetail(
            code=code or http_status.name.lower(),
            message=http_status.phrase,
            request_id=request_id_var.get(),
            fields=fields,
        )
    )
    return JSONResponse(body.model_dump(exclude_none=True), status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    """Sustituye los manejadores por defecto de FastAPI."""

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        # `exc.detail` se ignora a propósito: podría llevar información interna.
        return error_response(exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            FieldError(loc=".".join(str(part) for part in err["loc"]), type=err["type"])
            for err in exc.errors()
        ]
        return error_response(422, code="validation_error", fields=fields)
