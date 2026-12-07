from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.config import Settings
from app.database.models import StateHistory
from app.main import create_app


@pytest.mark.asyncio
async def test_state_api_validates_and_records_manual_updates(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            database_url=f"sqlite+aiosqlite:///{tmp_path / 'state.db'}",
            remorise_data_dir=tmp_path / "data",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            initial = await client.get("/api/character/state")
            assert initial.json()["affinity"] == 50
            updated = await client.patch(
                "/api/character/state", json={"emotion": "happy", "intensity": 0.8}
            )
            assert updated.status_code == 200
            assert updated.json()["emotion"] == "happy"
            assert (
                await client.patch("/api/character/state", json={"intensity": 2})
            ).status_code == 422
            async with app.state.session_factory() as session:
                histories = (await session.scalars(select(StateHistory))).all()
                assert len(histories) == 1
                assert histories[0].reason == "manual update"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field",
    ["emotion", "intensity", "secondary_intensity", "mood", "affinity"],
)
async def test_state_update_rejects_explicit_null(tmp_path: Path, field: str) -> None:
    app = create_app(
        Settings(
            database_url=f"sqlite+aiosqlite:///{tmp_path / 'state-null.db'}",
            remorise_data_dir=tmp_path / "data",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            before = (await client.get("/api/character/state")).json()
            rejected = await client.patch("/api/character/state", json={field: None})
            assert rejected.status_code == 422
            after = (await client.get("/api/character/state")).json()
            assert after[field] == before[field]


@pytest.mark.asyncio
async def test_state_update_clears_secondary_emotion_with_null(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            database_url=f"sqlite+aiosqlite:///{tmp_path / 'state-secondary.db'}",
            remorise_data_dir=tmp_path / "data",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            seeded = await client.patch(
                "/api/character/state",
                json={"secondary_emotion": "surprised", "secondary_intensity": 0.4},
            )
            assert seeded.status_code == 200
            cleared = await client.patch("/api/character/state", json={"secondary_emotion": None})
            assert cleared.status_code == 200
            assert cleared.json()["secondary_emotion"] is None
            assert cleared.json()["secondary_intensity"] == 0.4


@pytest.mark.asyncio
async def test_state_update_leaves_omitted_fields_unchanged(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            database_url=f"sqlite+aiosqlite:///{tmp_path / 'state-omit.db'}",
            remorise_data_dir=tmp_path / "data",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            seeded = await client.patch(
                "/api/character/state",
                json={
                    "emotion": "sad",
                    "intensity": 0.3,
                    "secondary_emotion": "anxious",
                    "secondary_intensity": 0.2,
                    "mood": "low",
                    "affinity": 40,
                },
            )
            assert seeded.status_code == 200
            updated = await client.patch("/api/character/state", json={"intensity": 0.6})
            assert updated.status_code == 200
            body = updated.json()
            assert body["intensity"] == 0.6
            assert body["emotion"] == "sad"
            assert body["secondary_emotion"] == "anxious"
            assert body["secondary_intensity"] == 0.2
            assert body["mood"] == "low"
            assert body["affinity"] == 40


@pytest.mark.asyncio
async def test_state_update_clamps_affinity_to_the_configured_range(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            database_url=f"sqlite+aiosqlite:///{tmp_path / 'state-affinity.db'}",
            remorise_data_dir=tmp_path / "data",
            affinity_min=20,
            affinity_max=80,
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            low = await client.patch("/api/character/state", json={"affinity": 0})
            assert low.status_code == 200
            assert low.json()["affinity"] == 20
            high = await client.patch("/api/character/state", json={"affinity": 200})
            assert high.status_code == 200
            assert high.json()["affinity"] == 80


@pytest.mark.asyncio
async def test_empty_data_directory_uses_default_character_and_asset_fallback(
    tmp_path: Path,
) -> None:
    data_directory = tmp_path / "empty-data"
    app = create_app(Settings(remorise_data_dir=data_directory))
    async with app.router.lifespan_context(app):
        assert (data_directory / "official_characters" / "remora" / "remorise.db").is_file()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            profile = await client.get("/api/character")
            layers = await client.get("/api/character/layers")
            missing_asset = await client.get("/api/character/assets/missing.png")
            assert profile.json()["name"] == "レモラ"
            assert layers.json()["root"] == "/api/character/assets"
            assert layers.json()["emotions"]
            assert missing_asset.status_code == 404


@pytest.mark.asyncio
async def test_data_character_profile_and_assets_take_precedence(tmp_path: Path) -> None:
    data_directory = tmp_path / "data"
    character_directory = data_directory / "characters" / "sample"
    images = character_directory / "layers"
    images.mkdir(parents=True)
    (character_directory / "character.json").write_text(
        '{"name":"External Test","profile":"test"}', encoding="utf-8"
    )
    (character_directory / "layers.json").write_text(
        '{"image":{"width":1024,"height":1536},"emotions":{}}', encoding="utf-8"
    )
    (images / "sample.png").write_bytes(b"asset fixture")
    app = create_app(Settings(remorise_data_dir=data_directory, remorise_character_id="sample"))

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            profile = await client.get("/api/character")
            layers = await client.get("/api/character/layers")
            asset = await client.get("/api/character/assets/sample.png")
            assert profile.json()["name"] == "External Test"
            assert layers.json()["root"] == "/api/character/assets"
            assert asset.content == b"asset fixture"
            assert asset.headers["cache-control"] == "no-cache"
            revalidated = await client.get(
                "/api/character/assets/sample.png",
                headers={"If-None-Match": asset.headers["etag"]},
            )
            assert revalidated.status_code == 304
            assert revalidated.content == b""
