"""Common shared response schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Service health and readiness check payload."""

    status: Literal["ok", "degraded"] = Field(examples=["ok"])
    app_name: str = Field(examples=["Done API"])
    version: str = Field(examples=["1.0.0"])
    database: Literal["connected", "error"] = Field(examples=["connected"])
    ai_provider: Literal["gemini", "fallback"] = Field(examples=["fallback"])


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str = Field(examples=["Operation completed successfully."])


class ErrorResponse(BaseModel):
    """Standard error response returned by API exception handlers."""

    detail: str = Field(examples=["Resource not found."])
