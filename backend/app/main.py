"""FastAPI application factory."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm.exc import StaleDataError

from app import __version__
from app.api import (
    appointments,
    audit,
    auth,
    dashboard,
    fhir,
    health,
    notifications,
    patients,
    referrals,
    tasks,
    users,
)
from app.config import get_settings
from app.errors import DomainError
from app.logging_config import configure_logging
from app.middleware import RequestContextMiddleware

log = logging.getLogger("careflow")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="CareFlow API",
        version=__version__,
        description=(
            "Specialist referral and care-coordination API. "
            "All data in demo environments is synthetic."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "If-Match"],
        expose_headers=["X-Request-ID", "ETag"],
    )
    app.add_middleware(RequestContextMiddleware)

    @app.exception_handler(DomainError)
    async def _domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
            headers=exc.headers or None,
        )

    @app.exception_handler(StaleDataError)
    async def _stale(_: Request, exc: StaleDataError) -> JSONResponse:
        # Raised by SQLAlchemy's version_id_col check when a concurrent
        # transaction updated the row between our read and our write.
        log.info("optimistic lock conflict", extra={"fields": {"detail": str(exc)[:200]}})
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": "conflict",
                    "message": "The record was modified concurrently; reload and try again",
                    "details": {},
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")}
            for e in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_failed",
                    "message": "Request validation failed",
                    "details": {"errors": errors},
                }
            },
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(patients.router)
    app.include_router(referrals.router)
    app.include_router(appointments.router)
    app.include_router(tasks.router)
    app.include_router(notifications.router)
    app.include_router(dashboard.router)
    app.include_router(fhir.router)
    app.include_router(audit.router)
    return app


app = create_app()
