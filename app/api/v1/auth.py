"""Authentication endpoints: register, login, and JWT refresh."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import DBSession
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import AuthResponse, LoginRequest, RefreshRequest, RegisterRequest
from app.schemas.user import UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _build_auth_response(user: User) -> AuthResponse:
    settings = get_settings()
    return AuthResponse(
        access_token=create_access_token(subject=user.id),
        refresh_token=create_refresh_token(subject=user.id),
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user account",
    description=(
        "Registers a new user account with Argon2 password hashing and immediately "
        "returns JWT access & refresh tokens alongside the created user profile."
    ),
    responses={
        409: {"description": "An account with this email already exists."},
    },
)
def register(payload: RegisterRequest, db: DBSession) -> AuthResponse:
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        weekly_time_budget_minutes=payload.weekly_time_budget_minutes,
        timezone=payload.timezone.strip(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _build_auth_response(user)


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Authenticate and issue JWT tokens",
    description="Validates email and password and returns a JWT access + refresh token pair.",
    responses={
        401: {"description": "Invalid email or password."},
    },
)
def login(payload: LoginRequest, db: DBSession) -> AuthResponse:
    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )
    return _build_auth_response(user)


@router.post(
    "/refresh",
    response_model=AuthResponse,
    summary="Refresh JWT access and refresh tokens",
    description="Exchanges a valid refresh token for a fresh access and refresh token pair.",
    responses={
        401: {"description": "Invalid or expired refresh token."},
    },
)
def refresh_tokens(payload: RefreshRequest, db: DBSession) -> AuthResponse:
    try:
        claims = decode_token(payload.refresh_token, expected_type="refresh")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    user = db.get(User, claims["sub"])
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return _build_auth_response(user)
