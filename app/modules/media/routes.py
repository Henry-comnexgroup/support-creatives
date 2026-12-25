"""/media: the store's files (thumbnail, original, download), uploads and the store page."""

from fastapi import APIRouter

router = APIRouter(prefix="/media", include_in_schema=False)
