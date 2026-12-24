"""FastAPI dependencies: who is calling."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.modules.identity.models import User


def current_user(request: Request) -> User:
    user: User | None = getattr(request.state, "user", None)
    if user is None:  # the middleware normally stops anonymous requests first
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
