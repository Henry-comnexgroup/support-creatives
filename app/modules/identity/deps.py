"""FastAPI dependencies: who is calling."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.modules.identity.models import User


def current_user(request: Request) -> User:
    user: User | None = getattr(request.state, "user", None)
    if user is None:  # the middleware normally stops anonymous requests first
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


FORBIDDEN = "Bạn không có quyền vào trang này."


def require(permission: str) -> Callable[[Request], User]:
    """Dependency: the caller must be logged in and hold `permission` (admins hold all)."""

    def dependency(request: Request) -> User:
        user = current_user(request)
        if permission not in getattr(request.state, "permissions", frozenset()):
            raise HTTPException(status_code=403, detail=FORBIDDEN)
        return user

    return dependency
