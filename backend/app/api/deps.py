"""Shared FastAPI dependencies: authentication and authorization."""

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.errors import AuthenticationError, PermissionDeniedError
from app.models.user import User
from app.permissions import Permission, has_permission
from app.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise AuthenticationError("Not authenticated")
    claims = decode_access_token(creds.credentials, settings)
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User is inactive or no longer exists")
    return user


def require(permission: Permission) -> Callable[..., User]:
    """Dependency factory: authenticated user holding ``permission``."""

    def _checker(user: User = Depends(get_current_user)) -> User:
        if not has_permission(user.role, permission):
            raise PermissionDeniedError(
                f"Role '{user.role.value}' lacks permission '{permission.value}'"
            )
        return user

    _checker.__name__ = f"require_{permission.name.lower()}"
    return _checker
