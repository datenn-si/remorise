import asyncio
import gzip
import hashlib
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import CharacterState, StateHistory
from app.database.session import get_db
from app.schemas.character import CharacterConfig
from app.schemas.state import CharacterStateResponse, CharacterStateUpdate
from app.services.character_service import (
    MODEL_FILE_NAME,
    load_character_terms,
    load_vrm_config,
    sprite_available,
    vrm_available,
)
from app.services.emotion_service import get_state_with_decay
from app.services.vrm_model import strip_vrm_thumbnail

router = APIRouter(prefix="/api/character", tags=["character"])


@router.get("", response_model=CharacterConfig)
async def get_character(request: Request) -> CharacterConfig:
    return request.app.state.character


@router.get("/terms")
async def get_character_terms(request: Request) -> dict[str, object]:
    markdown = load_character_terms(Path(request.app.state.character_directory))
    return {"available": markdown is not None, "markdown": markdown or ""}


@router.get("/layers")
async def get_character_layers(request: Request) -> dict[str, object]:
    layers = dict(request.app.state.character_layers)
    layers["root"] = "/api/character/assets"
    # The backend is authoritative for whether a sprite exists at all:
    # the frontend hides the sprite area (and closes the sprite debug
    # page) when no referenced image file is present.
    layers["available"] = sprite_available(
        layers, Path(request.app.state.character_asset_directory)
    )
    # A model.vrm in the character folder replaces the sprite in the
    # chat; the frontend needs to know before it decides which figure
    # to render (and whether the sprite area exists at all).
    layers["vrm_available"] = vrm_available(Path(request.app.state.character_directory))
    # The emotion-to-expression table for the model is character
    # data (vrm.json), delivered with the figure definition the
    # frontend already fetches.
    layers["vrm"] = load_vrm_config(Path(request.app.state.character_directory))
    return layers


def _file_response(path: Path, request: Request, media_type: str | None = None) -> Response:
    # Character assets are large; on a slow link a repeat visit must
    # revalidate (a cheap 304) instead of re-downloading them, while
    # never serving a stale file after it changes on disk.
    # FileResponse sends an etag but never answers the conditional
    # request, so the 304 is produced here; the etag mirrors the one
    # FileResponse computes from the same stat.
    stat = path.stat()
    etag_base = str(stat.st_mtime) + "-" + str(stat.st_size)
    etag = f'"{hashlib.md5(etag_base.encode(), usedforsecurity=False).hexdigest()}"'
    headers = {"Cache-Control": "no-cache", "ETag": etag}
    if_none_match = request.headers.get("if-none-match")
    if if_none_match is not None and etag in if_none_match:
        return Response(status_code=304, headers=headers)
    return FileResponse(path, headers=headers, media_type=media_type)


# The prepared model (thumbnail stripped, plus its gzip form) is
# cached against the file identity: preparing it reads and
# compresses tens of megabytes, and the model changes only when
# the user replaces the file.
_model_cache: dict[tuple[str, int, int], tuple[bytes, bytes]] = {}


def _prepare_model(path: Path, key: tuple[str, int, int]) -> tuple[bytes, bytes]:
    cached = _model_cache.get(key)
    if cached is not None:
        return cached
    identity = strip_vrm_thumbnail(path.read_bytes())
    prepared = (identity, gzip.compress(identity, compresslevel=6, mtime=0))
    _model_cache.clear()
    _model_cache[key] = prepared
    return prepared


def _accepts_gzip(request: Request) -> bool:
    for part in request.headers.get("accept-encoding", "").split(","):
        token, _, parameters = part.strip().partition(";")
        if token.strip().lower() not in ("gzip", "*"):
            continue
        quality = parameters.strip().lower()
        if quality.startswith("q="):
            try:
                if float(quality[2:]) <= 0:
                    continue
            except ValueError:
                continue
        return True
    return False


@router.get("/model.vrm")
async def get_character_model(request: Request) -> Response:
    character_directory = Path(request.app.state.character_directory).resolve()
    path = (character_directory / MODEL_FILE_NAME).resolve()
    if not path.is_relative_to(character_directory) or not path.is_file():
        raise HTTPException(status_code=404, detail={"code": "character_model_not_found"})
    stat = path.stat()
    # The model is tens of megabytes on a phone link, so it is
    # served without its metadata thumbnail and gzip-compressed
    # when the client accepts it. Each encoding is its own
    # representation, so the etag names the variant; a conditional
    # request for the other variant re-downloads instead of
    # revalidating against the wrong bytes.
    use_gzip = _accepts_gzip(request)
    variant = "gzip" if use_gzip else "identity"
    etag_base = f"{stat.st_mtime_ns}-{stat.st_size}-{variant}"
    etag = f'"{hashlib.md5(etag_base.encode(), usedforsecurity=False).hexdigest()}"'
    headers = {"Cache-Control": "no-cache", "ETag": etag, "Vary": "Accept-Encoding"}
    if_none_match = request.headers.get("if-none-match")
    if if_none_match is not None and etag in if_none_match:
        return Response(status_code=304, headers=headers)
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    identity, compressed = await asyncio.to_thread(_prepare_model, path, key)
    if use_gzip:
        headers["Content-Encoding"] = "gzip"
        return Response(content=compressed, headers=headers, media_type="model/gltf-binary")
    return Response(content=identity, headers=headers, media_type="model/gltf-binary")


@router.get("/assets/{asset_path:path}")
async def get_character_asset(asset_path: str, request: Request) -> Response:
    character_directory = Path(request.app.state.character_directory).resolve()
    asset_directory = Path(request.app.state.character_asset_directory).resolve()
    path = (asset_directory / asset_path).resolve()
    if (
        not asset_directory.is_relative_to(character_directory)
        or not path.is_relative_to(asset_directory)
        or not path.is_file()
    ):
        raise HTTPException(status_code=404, detail={"code": "character_asset_not_found"})
    return _file_response(path, request)


@router.get("/state", response_model=CharacterStateResponse)
async def get_character_state(
    request: Request, session: AsyncSession = Depends(get_db)
) -> CharacterState:
    return await get_state_with_decay(session, request.app.state.settings)


@router.patch("/state", response_model=CharacterStateResponse)
async def update_character_state(
    payload: CharacterStateUpdate,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> CharacterState:
    state = await session.get(CharacterState, 1)
    if state is None:
        raise HTTPException(status_code=404, detail={"code": "character_state_not_found"})
    changes = payload.model_dump(exclude_unset=True)
    if "affinity" in changes:
        settings = request.app.state.settings
        changes["affinity"] = max(
            settings.affinity_min,
            min(settings.affinity_max, changes["affinity"]),
        )
    before_emotion, before_affinity = state.emotion, state.affinity
    for key, value in changes.items():
        setattr(state, key, value)
    state.updated_at = datetime.now(UTC)
    if {
        "emotion",
        "intensity",
        "secondary_emotion",
        "secondary_intensity",
    } & payload.model_fields_set:
        state.last_emotion_update = state.updated_at
    if changes:
        session.add(
            StateHistory(
                emotion_before=before_emotion,
                emotion_after=state.emotion,
                affinity_before=before_affinity,
                affinity_after=state.affinity,
                reason="manual update",
            )
        )
    await session.commit()
    await session.refresh(state)
    return state
