from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.main import create_app


def make_app(tmp_path: Path):
    return create_app(
        Settings(
            remorise_data_dir=tmp_path / "data",
            remorise_character_id="sample",
        )
    )


def write_character(
    data_directory: Path, model: bytes | None = None, vrm_config: str | None = None
) -> Path:
    character_directory = data_directory / "characters" / "sample"
    character_directory.mkdir(parents=True)
    (character_directory / "character.json").write_text(
        '{"name":"VRM Test","profile":"test"}', encoding="utf-8"
    )
    if model is not None:
        (character_directory / "model.vrm").write_bytes(model)
    if vrm_config is not None:
        (character_directory / "vrm.json").write_text(vrm_config, encoding="utf-8")
    return character_directory


@pytest.mark.asyncio
async def test_layers_report_no_vrm_without_a_model_file(tmp_path: Path) -> None:
    write_character(tmp_path / "data")
    app = make_app(tmp_path)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            layers = await client.get("/api/character/layers")
            assert layers.status_code == 200
            assert layers.json()["vrm_available"] is False
            assert layers.json()["available"] is False
            model = await client.get("/api/character/model.vrm")
            assert model.status_code == 404


@pytest.mark.asyncio
async def test_model_file_is_reported_and_served(tmp_path: Path) -> None:
    write_character(tmp_path / "data", model=b"glTF-fake-model")
    app = make_app(tmp_path)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            layers = await client.get("/api/character/layers")
            assert layers.json()["vrm_available"] is True
            # The sprite judgement is unchanged: no layers, no sprite.
            assert layers.json()["available"] is False
            model = await client.get("/api/character/model.vrm")
            assert model.status_code == 200
            assert model.content == b"glTF-fake-model"
            assert model.headers["content-type"] == "model/gltf-binary"
            etag = model.headers["etag"]
            revalidated = await client.get(
                "/api/character/model.vrm", headers={"if-none-match": etag}
            )
            assert revalidated.status_code == 304


@pytest.mark.asyncio
async def test_vrm_config_is_reported_with_the_layers(tmp_path: Path) -> None:
    write_character(
        tmp_path / "data",
        model=b"glTF-fake-model",
        vrm_config='{"emotions":{"embarrassed":"relaxed"}}',
    )
    app = make_app(tmp_path)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            layers = await client.get("/api/character/layers")
            assert layers.json()["vrm"] == {"emotions": {"embarrassed": "relaxed"}}


@pytest.mark.asyncio
async def test_missing_or_unusable_vrm_config_reports_an_empty_definition(
    tmp_path: Path,
) -> None:
    write_character(tmp_path / "data", model=b"glTF-fake-model", vrm_config="not json")
    app = make_app(tmp_path)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            layers = await client.get("/api/character/layers")
            assert layers.json()["vrm"] == {}
