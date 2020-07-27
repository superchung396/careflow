"""Domain-level errors mapped to HTTP responses by the API layer."""


class DomainError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}
        self.headers: dict[str, str] = {}


class NotFoundError(DomainError):
    status_code = 404
    code = "not_found"


class ConflictError(DomainError):
    status_code = 409
    code = "conflict"


class InvalidTransitionError(DomainError):
    status_code = 409
    code = "invalid_transition"


class PermissionDeniedError(DomainError):
    status_code = 403
    code = "forbidden"


class ValidationFailedError(DomainError):
    status_code = 422
    code = "validation_failed"


class AuthenticationError(DomainError):
    status_code = 401
    code = "unauthorized"


class RateLimitedError(DomainError):
    status_code = 429
    code = "rate_limited"
