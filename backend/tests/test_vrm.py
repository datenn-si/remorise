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


def make_glb(gltf: dict, binary: bytes) -> bytes:
    import json
    import struct

    def chunk(chunk_type: int, payload: bytes, pad: bytes) -> bytes:
        padding = -len(payload) % 4
        return struct.pack("<II", len(payload) + padding, chunk_type) + payload + pad * padding

    body = chunk(0x4E4F534A, json.dumps(gltf).encode(), b" ") + chunk(0x004E4942, binary, b"\x00")
    return struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body


def model_with_thumbnail(*, vrm1: bool = False, thumbnail_is_texture: bool = False) -> bytes:
    texture_bytes = b"T" * 2048
    thumbnail_bytes = b"N" * 8192
    binary = texture_bytes + thumbnail_bytes
    gltf: dict = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(texture_bytes)},
            {"buffer": 0, "byteOffset": len(texture_bytes), "byteLength": len(thumbnail_bytes)},
        ],
        "images": [
            {"bufferView": 0, "mimeType": "image/png"},
            {"bufferView": 1, "mimeType": "image/png"},
        ],
        "textures": [{"source": 0}, {"source": 1}],
        "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0, "texCoord": 0}}}],
    }
    if thumbnail_is_texture:
        gltf["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["index"] = 1
    if vrm1:
        gltf["extensions"] = {"VRMC_vrm": {"meta": {"thumbnailImage": 1}}}
    else:
        gltf["extensions"] = {"VRM": {"meta": {"texture": 1}}}
    return make_glb(gltf, binary)


def parse_glb(data: bytes) -> tuple[dict, bytes]:
    import json
    import struct

    assert struct.unpack_from("<I", data, 8)[0] == len(data)
    json_length, _ = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20 : 20 + json_length])
    bin_offset = 20 + json_length
    bin_length, _ = struct.unpack_from("<II", data, bin_offset)
    return gltf, data[bin_offset + 8 : bin_offset + 8 + bin_length]


def test_thumbnail_is_stripped_and_textures_kept() -> None:
    from app.services.vrm_model import strip_vrm_thumbnail

    for vrm1 in (False, True):
        original = model_with_thumbnail(vrm1=vrm1)
        stripped = strip_vrm_thumbnail(original)
        assert len(stripped) < len(original) - 8000
        assert b"N" * 100 not in stripped
        gltf, binary = parse_glb(stripped)
        view = gltf["bufferViews"][0]
        assert binary[view["byteOffset"] : view["byteOffset"] + view["byteLength"]] == b"T" * 2048
        assert gltf["buffers"][0]["byteLength"] <= len(binary)


def test_thumbnail_used_as_a_material_texture_is_kept() -> None:
    from app.services.vrm_model import strip_vrm_thumbnail

    original = model_with_thumbnail(thumbnail_is_texture=True)
    assert strip_vrm_thumbnail(original) == original


def test_unparseable_model_is_served_unchanged() -> None:
    from app.services.vrm_model import strip_vrm_thumbnail

    assert strip_vrm_thumbnail(b"glTF-fake-model") == b"glTF-fake-model"
    assert strip_vrm_thumbnail(b"") == b""


@pytest.mark.asyncio
async def test_model_is_served_stripped_and_gzipped(tmp_path: Path) -> None:
    write_character(tmp_path / "data", model=model_with_thumbnail())
    app = make_app(tmp_path)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            identity = await client.get(
                "/api/character/model.vrm", headers={"accept-encoding": "identity"}
            )
            assert identity.status_code == 200
            assert "content-encoding" not in identity.headers
            assert b"N" * 100 not in identity.content
            assert b"T" * 100 in identity.content

            gzipped = await client.get(
                "/api/character/model.vrm", headers={"accept-encoding": "gzip"}
            )
            assert gzipped.headers["content-encoding"] == "gzip"
            # httpx decodes the body; it must be the identity bytes.
            assert gzipped.content == identity.content
            assert gzipped.headers["etag"] != identity.headers["etag"]

            revalidated = await client.get(
                "/api/character/model.vrm",
                headers={
                    "accept-encoding": "gzip",
                    "if-none-match": gzipped.headers["etag"],
                },
            )
            assert revalidated.status_code == 304
            # The other variant's etag does not revalidate this one.
            crossed = await client.get(
                "/api/character/model.vrm",
                headers={
                    "accept-encoding": "gzip",
                    "if-none-match": identity.headers["etag"],
                },
            )
            assert crossed.status_code == 200


@pytest.mark.asyncio
async def test_model_symlink_outside_the_character_folder_is_not_served(tmp_path: Path) -> None:
    character_directory = write_character(tmp_path / "data")
    outside = tmp_path / "outside.vrm"
    outside.write_bytes(b"glTF-outside-model")
    try:
        (character_directory / "model.vrm").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks are not available")
    app = make_app(tmp_path)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            model = await client.get("/api/character/model.vrm")
            assert model.status_code == 404


@pytest.mark.asyncio
async def test_layers_symlink_outside_the_character_folder_is_not_served(tmp_path: Path) -> None:
    character_directory = write_character(tmp_path / "data")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.png").write_bytes(b"secret")
    try:
        (character_directory / "layers").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available")
    app = make_app(tmp_path)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            asset = await client.get("/api/character/assets/secret.png")
            assert asset.status_code == 404
