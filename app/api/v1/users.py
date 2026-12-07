"""Current user profile and planning preferences endpoints."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DBSession
from app.schemas.user import UserResponse, UserUpdateRequest

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Retrieve current user profile and preferences",
    description="Returns the authenticated user's profile, weekly time budget, and timezone.",
)
def get_me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update current user profile and preferences",
    description="Partially updates the authenticated user's display name, weekly time budget, or timezone.",
)
def update_me(
    payload: UserUpdateRequest,
    current_user: CurrentUser,
    db: DBSession,
) -> UserResponse:
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)
