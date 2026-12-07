"""Authentication request and JWT token response schemas."""

from pydantic import BaseModel, EmailStr, Field

from app.schemas.user import UserResponse


class RegisterRequest(BaseModel):
    """Payload to register a new Done user account."""

    email: EmailStr = Field(examples=["ada@university.edu"])
    full_name: str = Field(min_length=1, max_length=120, examples=["Ada Lovelace"])
    password: str = Field(
        min_length=8,
        max_length=128,
        description="Account password (minimum 8 characters).",
        examples=["StrongPass123!"],
    )
    weekly_time_budget_minutes: int = Field(
        default=300,
        ge=30,
        le=4200,
        description="Initial weekly time budget in minutes (default 300 = 5 hours).",
        examples=[300],
    )
    timezone: str = Field(
        default="UTC",
        min_length=1,
        max_length=64,
        examples=["UTC"],
    )


class LoginRequest(BaseModel):
    """Payload to authenticate an existing user."""

    email: EmailStr = Field(examples=["ada@university.edu"])
    password: str = Field(min_length=1, examples=["StrongPass123!"])


class RefreshRequest(BaseModel):
    """Payload to exchange a refresh token for a fresh token pair."""

    refresh_token: str = Field(description="Valid JWT refresh token.")


class TokenResponse(BaseModel):
    """JWT access and refresh token pair."""

    access_token: str = Field(description="Short-lived JWT bearer access token.")
    refresh_token: str = Field(description="Long-lived JWT refresh token.")
    token_type: str = Field(default="bearer", examples=["bearer"])
    expires_in: int = Field(
        description="Access token lifetime in seconds.",
        examples=[1800],
    )


class AuthResponse(TokenResponse):
    """Authentication response returning both tokens and the authenticated user profile."""

    user: UserResponse
