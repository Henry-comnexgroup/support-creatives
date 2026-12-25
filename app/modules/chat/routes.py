"""/chat: the chat screen (SPEC-chat)."""

from fastapi import APIRouter

router = APIRouter(prefix="/chat", include_in_schema=False)
