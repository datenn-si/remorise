import json
import logging
from pathlib import Path

from pydantic import ValidationError

from app.config import (
    APP_VERSION,
    DATA_VERSION_FILE_NAME,
    DEFAULT_CHARACTER_ID,
    is_character_database_file,
)
from app.schemas.character import CharacterConfig

logger = logging.getLogger(__name__)


def load_character(path: str | Path) -> CharacterConfig:
    character_path = Path(path)
    data = json.loads(character_path.read_text(encoding="utf-8"))
    return CharacterConfig.model_validate(data)


def is_valid_character_id(character_id: str) -> bool:
    """Whether the id can name a character folder.

    The id is a single folder name: empty names, path separators
    and parent references are rejected, so a configured id can
    never resolve outside the characters folder.
    """
    return (
        bool(character_id)
        and character_id not in (".", "..")
        and "/" not in character_id
        and "\\" not in character_id
        and "\x00" not in character_id
    )


def _try_load(directory: Path) -> CharacterConfig | None:
    try:
        return load_character(directory / "character.json")
    except (OSError, ValueError, ValidationError):
        return None


def _bundled_default(
    bundled_characters_directory: Path,
) -> tuple[CharacterConfig, Path, str, bool]:
    directory = bundled_characters_directory / DEFAULT_CHARACTER_ID
    return (
        load_character(directory / "character.json"),
        directory,
        DEFAULT_CHARACTER_ID,
        True,
    )


def resolve_character(
    data_directory: Path,
    bundled_characters_directory: Path,
    *,
    user_character_id: str = "",
    official_character_id: str = "",
) -> tuple[CharacterConfig, Path, str, bool]:
    """Resolve the one character this server runs.

    User characters are read only from the data directory's
    ``characters/`` folder, and a folder without a loadable profile
    is not one. Official characters are read only from the bundled
    characters directory, so a same-named data folder cannot hide
    the bundled files. Returns the profile, the directory it was
    loaded from, the resolved id, and whether the character is
    official (its database then lives under ``official_characters/``).
    An unavailable selection is logged and the run falls back to the
    bundled default. Only the bundled default failing to load is fatal.
    """
    user_character_id = user_character_id.strip()
    official_character_id = official_character_id.strip()
    if user_character_id and official_character_id:
        raise ValueError(
            "REMORISE_CHARACTER_ID and REMORISE_OFFICIAL_CHARACTER_ID cannot both be set"
        )

    if user_character_id:
        directory = data_directory / "characters" / user_character_id
        if is_valid_character_id(user_character_id):
            loaded = _try_load(directory)
            if loaded is not None:
                return loaded, directory, user_character_id, False
        logger.error(
            "Character '%s' is not available at %s; falling back to '%s'",
            user_character_id,
            directory,
            DEFAULT_CHARACTER_ID,
        )
        return _bundled_default(bundled_characters_directory)

    if official_character_id and official_character_id != DEFAULT_CHARACTER_ID:
        directory = bundled_characters_directory / official_character_id
        if is_valid_character_id(official_character_id):
            loaded = _try_load(directory)
            if loaded is not None:
                return loaded, directory, official_character_id, True
        logger.error(
            "Character '%s' is not available at %s; falling back to '%s'",
            official_character_id,
            directory,
            DEFAULT_CHARACTER_ID,
        )
        return _bundled_default(bundled_characters_directory)

    return _bundled_default(bundled_characters_directory)


def data_version_file(data_directory: Path) -> Path:
    return data_directory / DATA_VERSION_FILE_NAME


def read_data_version(data_directory: Path) -> str | None:
    try:
        text = data_version_file(data_directory).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def write_data_version(data_directory: Path, version: str = APP_VERSION) -> None:
    data_directory.mkdir(parents=True, exist_ok=True)
    data_version_file(data_directory).write_text(version + "\n", encoding="utf-8")


def _character_database_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.iterdir()
        if path.is_file() and is_character_database_file(path.name)
    )


def move_legacy_official_databases(
    data_directory: Path, bundled_characters_directory: Path
) -> None:
    """Move v0.1.0 official-character databases into official_characters/.

    Callers gate this on a missing version stamp. For each bundled
    official character, database files move from ``characters/<id>/``
    only when ``official_characters/<id>/`` has none yet and the data
    side carries no ``character.json``; a definition file there means
    the user made their own character with that ID. Definition files
    stay behind.
    """
    if not bundled_characters_directory.is_dir():
        return
    for child in sorted(bundled_characters_directory.iterdir()):
        if not child.is_dir() or not is_valid_character_id(child.name):
            continue
        if not (child / "character.json").is_file():
            continue
        old = data_directory / "characters" / child.name
        if (old / "character.json").is_file():
            continue
        new = data_directory / "official_characters" / child.name
        old_files = _character_database_files(old)
        if not old_files or _character_database_files(new):
            continue
        new.mkdir(parents=True, exist_ok=True)
        for path in old_files:
            path.replace(new / path.name)
        logger.info("Moved official character databases for '%s' to %s", child.name, new)


def prepare_character_data(data_directory: Path, bundled_characters_directory: Path) -> None:
    """Rewrite the data-directory version stamp, moving databases once.

    A missing stamp means v0.1.0 layout. The move runs only then;
    writing the stamp is what stops every later startup from moving
    again, whatever version the stamp is then updated to.
    """
    if read_data_version(data_directory) is None:
        move_legacy_official_databases(data_directory, bundled_characters_directory)
    write_data_version(data_directory)


def resolve_character_asset_directory(character_directory: Path) -> Path:
    return character_directory / "layers"


TERMS_FILE_NAME = "terms.md"


def load_character_terms(character_directory: Path) -> str | None:
    """The character's terms of use, when its folder carries one.

    The file is the character author's own document, distributed
    with the character; the app only displays it. Characters
    without the file have no terms.
    """
    try:
        return (character_directory / TERMS_FILE_NAME).read_text(encoding="utf-8")
    except OSError:
        return None


def load_character_layers(character_directory: Path) -> dict[str, object]:
    """The resolved character folder's layers definition.

    Only the resolved folder is read: there is no per-file fallback
    to the bundled character, so a folder without a usable
    layers.json simply has no sprite (an empty definition).
    """
    path = character_directory / "layers.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("Ignoring unusable layers.json at %s", path)
        return {}
    if isinstance(data, dict):
        return data
    logger.warning("Ignoring unusable layers.json at %s", path)
    return {}


def referenced_image_paths(layers: dict[str, object]) -> set[str]:
    """Every image path a layers definition points at.

    Mirrors the frontend's collection rule: any string value ending in
    ``.png`` anywhere in the definition, including the ``path`` member
    of a parts-format offset entry (``{"path": ..., "x": ..., "y": ...}``).
    """
    paths: set[str] = set()

    def collect(value: object) -> None:
        if isinstance(value, str):
            if value.endswith(".png"):
                paths.add(value)
            return
        if isinstance(value, list):
            for item in value:
                collect(item)
            return
        if isinstance(value, dict):
            for item in value.values():
                collect(item)

    collect(layers)
    return paths


MODEL_FILE_NAME = "model.vrm"

VRM_CONFIG_FILE_NAME = "vrm.json"


def load_vrm_config(character_directory: Path) -> dict[str, object]:
    """The character folder's VRM definition (``vrm.json``).

    Which model expression each emotion uses is the character
    author's call, like the sprite's ``emotions`` table in
    layers.json, so it lives with the character instead of in the
    client. A folder without a usable file simply has no
    definition (an empty dict) and the client falls back to the
    expression named after the emotion, then to the standard VRM
    presets.
    """
    path = character_directory / VRM_CONFIG_FILE_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("Ignoring unusable vrm.json at %s", path)
        return {}
    if isinstance(data, dict):
        return data
    logger.warning("Ignoring unusable vrm.json at %s", path)
    return {}


def vrm_available(character_directory: Path) -> bool:
    """Whether the character folder carries a VRM model.

    A ``model.vrm`` in the character folder is shown instead of the
    standing sprite, so a character with only a model still has a
    figure in the chat. The model file itself is user data, like
    the sprite images: it is never part of the repository.
    """
    return (character_directory / MODEL_FILE_NAME).is_file()


def sprite_available(layers: dict[str, object], asset_directory: Path) -> bool:
    """Whether the character actually has a standing sprite.

    A character whose layers definition references no images at all
    (the bundled default) or whose referenced images are all absent
    has no sprite: the chat shows no sprite area and the sprite debug
    page is closed for it. A single existing image is enough; missing
    siblings are simply not drawn.
    """
    return any(
        (asset_directory / relative).is_file() for relative in referenced_image_paths(layers)
    )
