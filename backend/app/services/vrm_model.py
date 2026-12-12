import base64
import json
import logging
import struct

logger = logging.getLogger(__name__)

_GLB_MAGIC = 0x46546C67
_JSON_CHUNK = 0x4E4F534A
_BIN_CHUNK = 0x004E4942

# A 1x1 transparent PNG. The thumbnail slot keeps a decodable image
# so loaders that fetch every texture still succeed, while the
# original thumbnail bytes (megabytes on some models) never leave
# the server.
_PLACEHOLDER_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def _thumbnail_image_indexes(gltf: dict) -> list[int]:
    """Image indexes the VRM metadata names as its thumbnail."""
    extensions = gltf.get("extensions")
    if not isinstance(extensions, dict):
        return []
    indexes: list[int] = []
    vrm1 = extensions.get("VRMC_vrm")
    if isinstance(vrm1, dict) and isinstance(vrm1.get("meta"), dict):
        thumbnail = vrm1["meta"].get("thumbnailImage")
        if isinstance(thumbnail, int):
            indexes.append(thumbnail)
    vrm0 = extensions.get("VRM")
    if isinstance(vrm0, dict) and isinstance(vrm0.get("meta"), dict):
        texture = vrm0["meta"].get("texture")
        textures = gltf.get("textures")
        if isinstance(texture, int) and isinstance(textures, list) and 0 <= texture < len(textures):
            entry = textures[texture]
            if isinstance(entry, dict) and isinstance(entry.get("source"), int):
                if entry["source"] not in indexes:
                    indexes.append(entry["source"])
    return indexes


def _texture_referenced_by_material(gltf: dict, texture_index: int) -> bool:
    def walk(value: object) -> bool:
        if isinstance(value, dict):
            if value.get("index") == texture_index and "texCoord" in value:
                return True
            return any(walk(item) for item in value.values())
        if isinstance(value, list):
            return any(walk(item) for item in value)
        return False

    materials = gltf.get("materials")
    return isinstance(materials, list) and walk(materials)


def _strip_one(gltf: dict, binary: bytearray, image_index: int) -> bool:
    images = gltf.get("images")
    buffer_views = gltf.get("bufferViews")
    buffers = gltf.get("buffers")
    if not (
        isinstance(images, list)
        and isinstance(buffer_views, list)
        and isinstance(buffers, list)
        and buffers
        and isinstance(buffers[0], dict)
        and 0 <= image_index < len(images)
    ):
        return False
    image = images[image_index]
    if not isinstance(image, dict) or "uri" in image:
        return False
    view_index = image.get("bufferView")
    if not isinstance(view_index, int) or not 0 <= view_index < len(buffer_views):
        return False
    # A thumbnail that a material texture also uses is a real
    # texture, not a thumbnail; leave the model untouched. A
    # texture entry no material references (the metadata's own,
    # in either VRM version) does not block stripping.
    textures = gltf.get("textures")
    if isinstance(textures, list):
        for texture_index, texture in enumerate(textures):
            if not isinstance(texture, dict) or texture.get("source") != image_index:
                continue
            if _texture_referenced_by_material(gltf, texture_index):
                return False
    if any(
        isinstance(other, dict) and other.get("bufferView") == view_index
        for position, other in enumerate(images)
        if position != image_index
    ):
        return False
    view = buffer_views[view_index]
    if not isinstance(view, dict) or view.get("buffer", 0) != 0:
        return False
    offset = view.get("byteOffset", 0)
    length = view.get("byteLength")
    if not isinstance(offset, int) or not isinstance(length, int):
        return False
    if length <= len(_PLACEHOLDER_PNG) or offset < 0 or offset + length > len(binary):
        return False
    for position, other in enumerate(buffer_views):
        if position == view_index or not isinstance(other, dict) or other.get("buffer", 0) != 0:
            continue
        other_offset = other.get("byteOffset", 0)
        other_length = other.get("byteLength")
        if not isinstance(other_offset, int) or not isinstance(other_length, int):
            return False
        if other_offset < offset + length and offset < other_offset + other_length:
            return False
    delta = len(_PLACEHOLDER_PNG) - length
    binary[offset : offset + length] = _PLACEHOLDER_PNG
    view["byteLength"] = len(_PLACEHOLDER_PNG)
    for other in buffer_views:
        if not isinstance(other, dict) or other.get("buffer", 0) != 0:
            continue
        other_offset = other.get("byteOffset", 0)
        if isinstance(other_offset, int) and other_offset >= offset + length:
            other["byteOffset"] = other_offset + delta
    declared = buffers[0].get("byteLength")
    if isinstance(declared, int):
        buffers[0]["byteLength"] = declared + delta
    image["mimeType"] = "image/png"
    return True


def _chunk(chunk_type: int, payload: bytes, pad_byte: bytes) -> bytes:
    padding = -len(payload) % 4
    return struct.pack("<II", len(payload) + padding, chunk_type) + payload + pad_byte * padding


def strip_vrm_thumbnail(data: bytes) -> bytes:
    """The model with its metadata thumbnail replaced by a 1x1 PNG.

    The thumbnail is display metadata for model browsers; the chat
    never shows it, and on some models it is megabytes of the
    download. Textures are never touched: an image a material
    references, or anything this cannot parse with certainty,
    returns the original bytes unchanged.
    """
    try:
        if len(data) < 20:
            return data
        magic, version, total = struct.unpack_from("<III", data)
        if magic != _GLB_MAGIC or version != 2 or total != len(data):
            return data
        chunks: list[tuple[int, bytes]] = []
        position = 12
        while position + 8 <= len(data):
            length, chunk_type = struct.unpack_from("<II", data, position)
            start = position + 8
            if length % 4 or start + length > len(data):
                return data
            chunks.append((chunk_type, data[start : start + length]))
            position = start + length
        if position != len(data) or not chunks or chunks[0][0] != _JSON_CHUNK:
            return data
        gltf = json.loads(chunks[0][1])
        if not isinstance(gltf, dict):
            return data
        binary_index = next(
            (index for index, (chunk_type, _) in enumerate(chunks) if chunk_type == _BIN_CHUNK),
            None,
        )
        if binary_index is None:
            return data
        indexes = _thumbnail_image_indexes(gltf)
        if not indexes:
            return data
        binary = bytearray(chunks[binary_index][1])
        stripped = False
        for image_index in indexes:
            stripped = _strip_one(gltf, binary, image_index) or stripped
        if not stripped:
            return data
        json_payload = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode()
        rebuilt = bytearray()
        for index, (chunk_type, payload) in enumerate(chunks):
            if index == 0:
                rebuilt += _chunk(_JSON_CHUNK, json_payload, b" ")
            elif index == binary_index:
                rebuilt += _chunk(_BIN_CHUNK, bytes(binary), b"\x00")
            else:
                rebuilt += _chunk(chunk_type, payload, b"\x00")
        return struct.pack("<III", _GLB_MAGIC, 2, 12 + len(rebuilt)) + bytes(rebuilt)
    except Exception:
        logger.warning("Serving the VRM model unstripped; thumbnail removal failed", exc_info=True)
        return data
