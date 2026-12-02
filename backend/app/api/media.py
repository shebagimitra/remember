"""
Purpose: Serve revealed audio and images from one directory and nothing else. The name must match an
    allow-list pattern and extension list, and the file must be a regular, non-symlink file whose
    resolved parent is the media directory.
Input: A single URL path segment and the resolved media directory.
Output: A file response, or one identical 404 error envelope for every kind of refusal.
Called by: backend.app.main (router registration), backend.app.api.routes (MEDIA_URL_PREFIX).
Calls: backend.app.api.errors, fastapi, pathlib. No environment read, no default path.
If it breaks check: .kiro/specs/c12-api-layer/design.md (Media path resolution, Property 5). The
    refusal reason must never show in the response.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from fastapi import APIRouter
from fastapi.responses import FileResponse

from backend.app.contracts.vocab import ErrorCode

from .errors import api_error

__all__ = [
    "COMPONENT",
    "MEDIA_NAME",
    "MEDIA_TYPES",
    "MEDIA_URL_PREFIX",
    "build_media_router",
    "resolve_media_path",
]

COMPONENT: Final[str] = "C12"
MEDIA_URL_PREFIX: Final[str] = "/media/"
MEDIA_NAME: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
MEDIA_TYPES: Final[dict[str, str]] = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
_CACHE_CONTROL: Final[str] = "private, max-age=300"


def resolve_media_path(file: str, media_dir: Path) -> Path | None:
    """Return the path of a servable media file, or None for any refusal.

    IN: file (any str from the URL), media_dir (an existing, resolved directory).
    OUT: the resolved Path of a regular, non-symlink file directly inside media_dir, else None.
    FAILS-WITH: nothing. The caller maps None to one 404 whatever the reason.
    """
    if MEDIA_NAME.fullmatch(file) is None:
        return None
    suffix = Path(file).suffix.lower()
    if suffix not in MEDIA_TYPES:
        return None
    candidate = media_dir / file
    if candidate.is_symlink():
        return None
    resolved = candidate.resolve()
    if resolved.parent != media_dir or not resolved.is_file():
        return None
    return resolved


def build_media_router(media_dir: Path) -> APIRouter:
    """Build the router for GET and HEAD /media/{file}.

    IN: media_dir (an existing directory). OUT: APIRouter. The route needs no session header and
        is not rate limited. FAILS-WITH: AppError(C12, step media_not_found, 404) from the route
        for every refused name; the body is identical for every reason.
    """
    root = media_dir.resolve()
    router = APIRouter()

    @router.api_route("/media/{file}", methods=["GET", "HEAD"], include_in_schema=False)
    async def get_media(file: str) -> FileResponse:
        path = resolve_media_path(file, root)
        if path is None:
            raise api_error(
                "media_not_found",
                ErrorCode.VALIDATION_ERROR,
                "the media file is not available",
                http_status=404,
            )
        return FileResponse(
            path,
            media_type=MEDIA_TYPES[path.suffix.lower()],
            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": _CACHE_CONTROL},
        )

    return router
