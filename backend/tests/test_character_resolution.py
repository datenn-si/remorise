import logging
import sqlite3
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.config import APP_VERSION, DEFAULT_CHARACTER_ID, Settings, is_character_database_file
from app.main import create_app
from app.services.character_service import (
    is_valid_character_id,
    load_character_layers,
    prepare_character_data,
    resolve_character,
)

BUNDLED_CHARACTERS = Path(__file__).resolve().parents[2] / "characters"
BUNDLED_REMORA = BUNDLED_CHARACTERS / DEFAULT_CHARACTER_ID


def write_profile(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "character.json").write_text(
        f'{{"name":"{name}","profile":"test"}}', encoding="utf-8"
    )
    return directory


def test_character_selection_defaults_to_unset(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("REMORISE_CHARACTER_ID", raising=False)
    monkeypatch.delenv("REMORISE_OFFICIAL_CHARACTER_ID", raising=False)
    settings = Settings(remorise_data_dir=tmp_path)
    assert DEFAULT_CHARACTER_ID == "remora"
    assert settings.remorise_character_id == ""
    assert settings.remorise_official_character_id == ""


def test_user_character_id_env_override(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("REMORISE_CHARACTER_ID", "sample")
    monkeypatch.delenv("REMORISE_OFFICIAL_CHARACTER_ID", raising=False)
    assert Settings(remorise_data_dir=tmp_path).remorise_character_id == "sample"


def test_official_character_id_env_override(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("REMORISE_CHARACTER_ID", raising=False)
    monkeypatch.setenv("REMORISE_OFFICIAL_CHARACTER_ID", "remora")
    settings = Settings(remorise_data_dir=tmp_path)
    assert settings.remorise_official_character_id == "remora"
    assert settings.remorise_character_id == ""


def test_both_character_selections_are_a_startup_error(tmp_path) -> None:
    with pytest.raises(ValidationError, match="cannot both be set"):
        Settings(
            remorise_data_dir=tmp_path,
            remorise_character_id="sample",
            remorise_official_character_id="remora",
        )


def test_both_character_env_vars_are_a_startup_error(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("REMORISE_CHARACTER_ID", "sample")
    monkeypatch.setenv("REMORISE_OFFICIAL_CHARACTER_ID", "remora")
    with pytest.raises(ValidationError, match="cannot both be set"):
        Settings(remorise_data_dir=tmp_path)


def test_is_valid_character_id() -> None:
    assert is_valid_character_id("remora")
    assert is_valid_character_id("my-char_2")
    assert not is_valid_character_id("")
    assert not is_valid_character_id(".")
    assert not is_valid_character_id("..")
    assert not is_valid_character_id("../remora")
    assert not is_valid_character_id("a/b")
    assert not is_valid_character_id("a\\b")


def test_resolve_character_loads_the_requested_user_id(tmp_path) -> None:
    data_directory = tmp_path / "data"
    sample = write_profile(data_directory / "characters" / "sample", "Sample")
    bundled = tmp_path / "bundled"
    write_profile(bundled / "sample", "Bundled Sample")
    character, directory, resolved, official = resolve_character(
        data_directory, bundled, user_character_id="sample"
    )
    assert character.name == "Sample"
    assert directory == sample
    assert resolved == "sample"
    assert official is False


def test_official_character_ignores_a_same_named_user_folder(tmp_path) -> None:
    data_directory = tmp_path / "data"
    write_profile(data_directory / "characters" / "remora", "Data Remora")
    character, directory, resolved, official = resolve_character(
        data_directory, BUNDLED_CHARACTERS, official_character_id="remora"
    )
    assert character.name == "レモラ"
    assert directory == BUNDLED_REMORA
    assert resolved == "remora"
    assert official is True


def test_user_character_ignores_a_same_named_bundled_folder(tmp_path) -> None:
    data_directory = tmp_path / "data"
    user = write_profile(data_directory / "characters" / "remora", "User Remora")
    character, directory, resolved, official = resolve_character(
        data_directory, BUNDLED_CHARACTERS, user_character_id="remora"
    )
    assert character.name == "User Remora"
    assert directory == user
    assert resolved == "remora"
    assert official is False


def test_no_selection_uses_the_bundled_remora(tmp_path) -> None:
    data_directory = tmp_path / "data"
    write_profile(data_directory / "characters" / "remora", "Data Remora")
    character, directory, resolved, official = resolve_character(data_directory, BUNDLED_CHARACTERS)
    assert character.name == "レモラ"
    assert directory == BUNDLED_REMORA
    assert resolved == "remora"
    assert official is True


def test_resolve_character_reads_theme_hue(tmp_path) -> None:
    data_directory = tmp_path / "data"
    sample = data_directory / "characters" / "sample"
    sample.mkdir(parents=True)
    (sample / "character.json").write_text('{"name":"Sample","theme_hue":200}', encoding="utf-8")
    character, _, _, official = resolve_character(
        data_directory, BUNDLED_CHARACTERS, user_character_id="sample"
    )
    assert character.theme_hue == 200
    assert official is False


def test_resolve_character_with_out_of_range_theme_hue_falls_back(tmp_path) -> None:
    data_directory = tmp_path / "data"
    sample = data_directory / "characters" / "sample"
    sample.mkdir(parents=True)
    (sample / "character.json").write_text('{"name":"Sample","theme_hue":400}', encoding="utf-8")
    write_profile(data_directory / "characters" / "remora", "Data Remora")
    character, directory, resolved, official = resolve_character(
        data_directory, BUNDLED_CHARACTERS, user_character_id="sample"
    )
    assert character.name == "レモラ"
    assert directory == BUNDLED_REMORA
    assert resolved == "remora"
    assert official is True


def test_unresolvable_user_character_falls_back_to_bundled_remora(tmp_path, caplog) -> None:
    data_directory = tmp_path / "data"
    write_profile(data_directory / "characters" / "remora", "Data Remora")
    with caplog.at_level(logging.ERROR, logger="app.services.character_service"):
        character, directory, resolved, official = resolve_character(
            data_directory, BUNDLED_CHARACTERS, user_character_id="missing"
        )
    assert character.name == "レモラ"
    assert directory == BUNDLED_REMORA
    assert resolved == "remora"
    assert official is True
    assert any("falling back" in record.message for record in caplog.records)


def test_unresolvable_official_character_falls_back_to_bundled_remora(tmp_path, caplog) -> None:
    data_directory = tmp_path / "data"
    write_profile(data_directory / "characters" / "remora", "Data Remora")
    with caplog.at_level(logging.ERROR, logger="app.services.character_service"):
        character, directory, resolved, official = resolve_character(
            data_directory, BUNDLED_CHARACTERS, official_character_id="missing"
        )
    assert character.name == "レモラ"
    assert directory == BUNDLED_REMORA
    assert resolved == "remora"
    assert official is True
    assert any("falling back" in record.message for record in caplog.records)


def test_database_only_folder_is_not_a_user_character(tmp_path) -> None:
    data_directory = tmp_path / "data"
    folder = data_directory / "characters" / "sample"
    folder.mkdir(parents=True)
    (folder / "remorise.db").write_bytes(b"db")
    character, directory, resolved, official = resolve_character(
        data_directory, BUNDLED_CHARACTERS, user_character_id="sample"
    )
    assert character.name == "レモラ"
    assert directory == BUNDLED_REMORA
    assert resolved == "remora"
    assert official is True


def test_resolve_character_path_like_id_falls_back(tmp_path) -> None:
    data_directory = tmp_path / "data"
    write_profile(data_directory / "characters" / "remora", "Data Remora")
    _character, directory, resolved, official = resolve_character(
        data_directory, BUNDLED_CHARACTERS, user_character_id="../remora"
    )
    assert directory == BUNDLED_REMORA
    assert resolved == "remora"
    assert official is True


def test_resolve_character_invalid_requested_profile_falls_back(tmp_path) -> None:
    data_directory = tmp_path / "data"
    broken = data_directory / "characters" / "sample"
    broken.mkdir(parents=True)
    (broken / "character.json").write_text("{not json", encoding="utf-8")
    write_profile(data_directory / "characters" / "remora", "Data Remora")
    character, directory, resolved, official = resolve_character(
        data_directory, BUNDLED_CHARACTERS, user_character_id="sample"
    )
    assert character.name == "レモラ"
    assert directory == BUNDLED_REMORA
    assert resolved == "remora"
    assert official is True


def test_resolve_character_rejects_both_selections(tmp_path) -> None:
    with pytest.raises(ValueError, match="cannot both be set"):
        resolve_character(
            tmp_path / "data",
            BUNDLED_CHARACTERS,
            user_character_id="sample",
            official_character_id="remora",
        )


def test_database_path_follows_the_character_namespace(tmp_path) -> None:
    settings = Settings(remorise_data_dir=tmp_path)
    assert settings.database_path("mika") == tmp_path / "characters" / "mika" / "remorise.db"
    assert (
        settings.database_path("mika", "Shot")
        == tmp_path / "characters" / "mika" / "remorise.shot.db"
    )
    assert (
        settings.database_path("remora", official=True)
        == tmp_path / "official_characters" / "remora" / "remorise.db"
    )
    assert (
        settings.database_path("remora", "Dev", official=True)
        == tmp_path / "official_characters" / "remora" / "remorise.dev.db"
    )


def test_effective_database_url_is_per_character(tmp_path) -> None:
    settings = Settings(remorise_data_dir=tmp_path)
    user_url = settings.effective_database_url("sample")
    official_url = settings.effective_database_url("remora", official=True)
    assert Path(make_url(user_url).database) == tmp_path / "characters" / "sample" / "remorise.db"
    assert (
        Path(make_url(official_url).database)
        == tmp_path / "official_characters" / "remora" / "remorise.db"
    )


def test_effective_database_url_explicit_value_wins(tmp_path) -> None:
    settings = Settings(
        remorise_data_dir=tmp_path, database_url="sqlite+aiosqlite:////elsewhere.db"
    )
    assert settings.effective_database_url("sample") == "sqlite+aiosqlite:////elsewhere.db"


@pytest.mark.asyncio
async def test_app_runs_the_selected_character_with_its_own_database(
    tmp_path: Path,
) -> None:
    data_directory = tmp_path / "data"
    write_profile(data_directory / "characters" / "sample", "Sample")
    (data_directory / "characters" / "sample" / "layers.json").write_text(
        '{"image":{"width":1024,"height":1536},"emotions":{}}', encoding="utf-8"
    )
    app = create_app(Settings(remorise_data_dir=data_directory, remorise_character_id="sample"))
    async with app.router.lifespan_context(app):
        assert (data_directory / "characters" / "sample" / "remorise.db").is_file()
        assert not (data_directory / "official_characters" / "sample" / "remorise.db").exists()
        assert not (data_directory / "characters" / "remora" / "remorise.db").exists()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            profile = await client.get("/api/character")
            assert profile.json()["name"] == "Sample"
            terms = await client.get("/api/character/terms")
            assert terms.json() == {"available": False, "markdown": ""}


@pytest.mark.asyncio
async def test_app_serves_the_character_terms_from_its_folder(
    tmp_path: Path,
) -> None:
    data_directory = tmp_path / "data"
    write_profile(data_directory / "characters" / "sample", "Sample")
    (data_directory / "characters" / "sample" / "terms.md").write_text(
        "# Sample 利用規約\n\nサンプルの規約です。\n", encoding="utf-8"
    )
    app = create_app(Settings(remorise_data_dir=data_directory, remorise_character_id="sample"))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            terms = await client.get("/api/character/terms")
            assert terms.json()["available"] is True
            assert "サンプルの規約です" in terms.json()["markdown"]


@pytest.mark.asyncio
async def test_app_with_an_unknown_character_falls_back_to_remora(
    tmp_path: Path,
) -> None:
    data_directory = tmp_path / "data"
    app = create_app(Settings(remorise_data_dir=data_directory, remorise_character_id="missing"))
    async with app.router.lifespan_context(app):
        assert (data_directory / "official_characters" / "remora" / "remorise.db").is_file()
        assert not (data_directory / "characters" / "remora" / "remorise.db").exists()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            profile = await client.get("/api/character")
            assert profile.json()["name"] == "レモラ"
            terms = await client.get("/api/character/terms")
            assert terms.json()["available"] is True
            assert "レモラ利用規約" in terms.json()["markdown"]


def test_load_character_layers_reads_the_resolved_folder(tmp_path) -> None:
    directory = tmp_path / "sample"
    directory.mkdir()
    (directory / "layers.json").write_text('{"image": {"width": 1}}', encoding="utf-8")
    assert load_character_layers(directory) == {"image": {"width": 1}}


def test_load_character_layers_without_a_file_has_no_sprite(tmp_path) -> None:
    directory = tmp_path / "sample"
    directory.mkdir()
    assert load_character_layers(directory) == {}


def test_load_character_layers_with_invalid_json_has_no_sprite(tmp_path) -> None:
    directory = tmp_path / "sample"
    directory.mkdir()
    (directory / "layers.json").write_text("not json", encoding="utf-8")
    assert load_character_layers(directory) == {}


def test_character_database_file_names() -> None:
    assert is_character_database_file("remorise.db")
    assert is_character_database_file("remorise.dev.db")
    assert is_character_database_file("remorise.Shot.db")
    assert not is_character_database_file("character.json")
    assert not is_character_database_file("layers.json")
    assert not is_character_database_file("remorise.db-journal")
    assert not is_character_database_file("remorise.db-wal")
    assert not is_character_database_file("notes.txt")


def test_unstamped_data_moves_only_official_database_files(tmp_path) -> None:
    bundled = tmp_path / "bundled"
    write_profile(bundled / "remora", "Remora")
    write_profile(bundled / "mika", "Mika")
    (bundled / "notes").mkdir(parents=True)
    (bundled / "notes" / "readme.txt").write_text("not a character", encoding="utf-8")
    data = tmp_path / "data"
    remora = data / "characters" / "remora"
    remora.mkdir(parents=True)
    (remora / "layers.json").write_text("{}", encoding="utf-8")
    (remora / "remorise.db").write_bytes(b"remora-db")
    (remora / "remorise.dev.db").write_bytes(b"remora-profile")
    (remora / "remorise.db-journal").write_bytes(b"journal")
    (remora / "notes.txt").write_text("stay", encoding="utf-8")
    mika = data / "characters" / "mika"
    mika.mkdir(parents=True)
    (mika / "remorise.db").write_bytes(b"mika-db")
    (mika / "terms.md").write_text("terms", encoding="utf-8")
    sample = data / "characters" / "sample"
    sample.mkdir(parents=True)
    (sample / "character.json").write_text('{"name":"Sample"}', encoding="utf-8")
    (sample / "remorise.db").write_bytes(b"sample-db")
    notes = data / "characters" / "notes"
    notes.mkdir(parents=True)
    (notes / "remorise.db").write_bytes(b"notes-db")

    prepare_character_data(data, bundled)

    assert (data / "official_characters" / "remora" / "remorise.db").read_bytes() == b"remora-db"
    assert (
        data / "official_characters" / "remora" / "remorise.dev.db"
    ).read_bytes() == b"remora-profile"
    assert (data / "official_characters" / "mika" / "remorise.db").read_bytes() == b"mika-db"
    assert not (remora / "remorise.db").exists()
    assert not (remora / "remorise.dev.db").exists()
    assert not (mika / "remorise.db").exists()
    assert (remora / "layers.json").read_text(encoding="utf-8") == "{}"
    assert (remora / "remorise.db-journal").read_bytes() == b"journal"
    assert (remora / "notes.txt").read_text(encoding="utf-8") == "stay"
    assert (mika / "terms.md").read_text(encoding="utf-8") == "terms"
    assert (sample / "remorise.db").read_bytes() == b"sample-db"
    assert (notes / "remorise.db").read_bytes() == b"notes-db"
    assert (data / "version").read_text(encoding="utf-8").strip() == APP_VERSION


def test_user_character_with_official_id_does_not_move(tmp_path) -> None:
    bundled = tmp_path / "bundled"
    write_profile(bundled / "remora", "Remora")
    data = tmp_path / "data"
    old = data / "characters" / "remora"
    old.mkdir(parents=True)
    (old / "character.json").write_text("{}", encoding="utf-8")
    (old / "remorise.db").write_bytes(b"user-db")

    prepare_character_data(data, bundled)

    assert (old / "remorise.db").read_bytes() == b"user-db"
    assert not (data / "official_characters").exists()
    assert (data / "version").read_text(encoding="utf-8").strip() == APP_VERSION


def test_stamped_data_does_not_move_databases(tmp_path) -> None:
    bundled = tmp_path / "bundled"
    write_profile(bundled / "remora", "Remora")
    data = tmp_path / "data"
    data.mkdir()
    (data / "version").write_text("0.0.9\n", encoding="utf-8")
    old = data / "characters" / "remora"
    old.mkdir(parents=True)
    (old / "remorise.db").write_bytes(b"stay")
    (old / "character.json").write_text("{}", encoding="utf-8")

    prepare_character_data(data, bundled)

    assert (old / "remorise.db").read_bytes() == b"stay"
    assert not (data / "official_characters").exists()
    assert (data / "version").read_text(encoding="utf-8").strip() == APP_VERSION


def test_existing_official_database_blocks_the_move(tmp_path) -> None:
    bundled = tmp_path / "bundled"
    write_profile(bundled / "remora", "Remora")
    data = tmp_path / "data"
    old = data / "characters" / "remora"
    new = data / "official_characters" / "remora"
    old.mkdir(parents=True)
    new.mkdir(parents=True)
    (old / "remorise.db").write_bytes(b"old")
    (old / "remorise.dev.db").write_bytes(b"old-profile")
    (old / "character.json").write_text("{}", encoding="utf-8")
    (new / "remorise.db").write_bytes(b"new")

    prepare_character_data(data, bundled)

    assert (old / "remorise.db").read_bytes() == b"old"
    assert (old / "remorise.dev.db").read_bytes() == b"old-profile"
    assert (new / "remorise.db").read_bytes() == b"new"
    assert not (new / "remorise.dev.db").exists()
    assert (old / "character.json").is_file()
    assert (data / "version").read_text(encoding="utf-8").strip() == APP_VERSION


@pytest.mark.asyncio
async def test_startup_moves_an_unstamped_official_database(tmp_path: Path) -> None:
    data_directory = tmp_path / "data"
    old = data_directory / "characters" / "remora"
    old.mkdir(parents=True)
    (old / "layers.json").write_text("{}", encoding="utf-8")
    default_db = old / "remorise.db"
    sqlite3.connect(default_db).close()
    profile_db = old / "remorise.dev.db"
    connection = sqlite3.connect(profile_db)
    connection.execute("CREATE TABLE marker (id INTEGER)")
    connection.commit()
    connection.close()
    profile_bytes = profile_db.read_bytes()
    kept = data_directory / "characters" / "sample"
    kept.mkdir(parents=True)
    (kept / "remorise.db").write_bytes(b"user-db")

    app = create_app(Settings(remorise_data_dir=data_directory))
    async with app.router.lifespan_context(app):
        moved = data_directory / "official_characters" / "remora" / "remorise.db"
        moved_profile = data_directory / "official_characters" / "remora" / "remorise.dev.db"
        assert moved.is_file()
        assert not default_db.exists()
        assert moved_profile.read_bytes() == profile_bytes
        assert (old / "layers.json").read_text(encoding="utf-8") == "{}"
        assert (kept / "remorise.db").read_bytes() == b"user-db"
        assert (data_directory / "version").read_text(encoding="utf-8").strip() == APP_VERSION
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            profile = await client.get("/api/character")
            assert profile.json()["name"] == "レモラ"

    planted = old / "remorise.db"
    planted.write_bytes(b"leave-me")
    again = create_app(Settings(remorise_data_dir=data_directory))
    async with again.router.lifespan_context(again):
        assert planted.read_bytes() == b"leave-me"
