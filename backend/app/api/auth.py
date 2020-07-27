from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import Settings, get_settings
from app.db import get_db
from app.errors import AuthenticationError
from app.models.user import User
from app.permissions import permissions_for
from app.schemas.user import LoginRequest, MeResponse, TokenResponse, UserOut
from app.security import create_access_token, verify_password
from app.services import audit, login_throttle

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse, summary="Exchange credentials for a JWT")
def login(
    body: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    email = body.email.lower()
    login_throttle.check(db, email, settings)
    user = db.scalar(select(User).where(User.email == email))
    valid = verify_password(body.password, user.hashed_password if user else None)
    if not valid or user is None or not user.is_active:
        audit.record(
            db,
            actor_id=user.id if user else None,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id if user else None,
            details={
                "reason": "inactive" if (valid and user) else "bad_credentials",
                "email_fp": login_throttle.email_fingerprint(email),
            },
        )
        db.commit()
        raise AuthenticationError("Invalid email or password")

    token, expires_in = create_access_token(user.id, user.role.value, settings)
    audit.record(db, actor_id=user.id, action="auth.login", entity_type="user", entity_id=user.id)
    db.commit()
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
        permissions=permissions_for(user.role),
    )


@router.get("/me", response_model=MeResponse, summary="Current user and permissions")
def me(user: User = Depends(get_current_user)) -> MeResponse:
    return MeResponse(user=UserOut.model_validate(user), permissions=permissions_for(user.role))
