import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from app.schemas.errors import ErrorDetail, ErrorResponse, ValidationIssue

logger = logging.getLogger(__name__)


async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(
        code="validation_error",
        message="Request validation failed.",
        issues=[
            ValidationIssue(location=issue["loc"], code=issue["type"])
            for issue in exc.errors()
        ],
    ))
    return JSONResponse(status_code=422, content=body.model_dump(mode="json"))


async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    try:
        message = HTTPStatus(exc.status_code).phrase
    except ValueError:
        message = "Request failed."
    body = ErrorResponse(error=ErrorDetail(code=f"http_{exc.status_code}", message=message))
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content=body.model_dump(mode="json", exclude_none=True),
    )


async def unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
    route = request.scope.get("route")
    logger.error("Unhandled API error on %s %s", request.method, getattr(route, "path", "<unknown>"))
    body = ErrorResponse(error=ErrorDetail(
        code="internal_error",
        message="An unexpected error occurred.",
    ))
    return JSONResponse(status_code=500, content=body.model_dump(mode="json", exclude_none=True))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(Exception, unexpected_error)
