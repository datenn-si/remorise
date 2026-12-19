import json
from pathlib import Path

from remorise_launcher import core
from remorise_launcher.fields import ENV_FIELDS, FIELD_BY_KEY, validate_value


def test_env_round_trip_preserves_comments_and_unknown_keys():
    text = "# comment\nLLM_MODEL=old\nUNKNOWN_KEY=keep\n# LLM_BASE_URL=http://example\n"
    rendered = core.render_env_text(
        text, {"LLM_MODEL": "new", "LLM_BASE_URL": "http://127.0.0.1:9931/v1"}
    )
    assert "# comment" in rendered
    assert "UNKNOWN_KEY=keep" in rendered
    assert core.parse_env_text(rendered) == {
        "LLM_MODEL": "new",
        "UNKNOWN_KEY": "keep",
        "LLM_BASE_URL": "http://127.0.0.1:9931/v1",
    }


def test_env_empty_value_unsets_instead_of_writing_empty():
    rendered = core.render_env_text("LLM_TEMPERATURE=0.8\n", {"LLM_TEMPERATURE": ""})
    assert "LLM_TEMPERATURE" not in rendered
    assert core.parse_env_text(rendered) == {}


def test_ansi_to_html_styles_and_resets():
    html = core.ansi_to_html("\x1b[31mred\x1b[1;32m bold green\x1b[0m plain")
    assert 'style="color:#800000"' in html
    assert 'style="font-weight:bold;color:#008000"' in html
    assert html.endswith(" plain")
    assert "\x1b" not in html


def test_ansi_to_html_supports_extended_colors_and_escapes():
    html = core.ansi_to_html("\x1b[38;5;196m<error>\x1b[0m")
    assert "color:#ff0000" in html
    assert "&lt;error&gt;" in html


def test_ansi_to_html_preserves_quotes_and_closes_unterminated_style():
    html = core.ansi_to_html('\x1b[31m"red"')
    assert '"red"' in html
    assert "&quot;" not in html
    assert html.endswith("</span>")


def test_env_new_key_is_appended_and_quoted_when_needed():
    rendered = core.render_env_text("", {"REMORISE_DATA_DIR": "C:/My Documents/Remorise"})
    assert core.parse_env_text(rendered) == {"REMORISE_DATA_DIR": "C:/My Documents/Remorise"}


def test_write_env_creates_from_example(tmp_path: Path):
    backend = tmp_path / "backend"
    backend.mkdir()
    (backend / ".env.example").write_text("# LLM_MODEL=\n", encoding="utf-8")
    core.write_env({"LLM_MODEL": "model-a"}, tmp_path)
    assert core.read_env(tmp_path) == {"LLM_MODEL": "model-a"}


def _make_character(directory: Path, name: str, **extra) -> None:
    directory.mkdir(parents=True)
    payload = {"name": name, "profile": f"{name}の説明", "personality": ["穏やか"]}
    payload.update(extra)
    (directory / "character.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )


def test_scan_characters_reports_figure_and_databases(tmp_path: Path):
    root = tmp_path / "repo"
    data = tmp_path / "data"
    official = root / "characters" / "remora"
    _make_character(official, "レモラ", theme_hue=314)
    (official / "layers.json").write_text("{}", encoding="utf-8")
    layers = official / "layers"
    layers.mkdir()
    (layers / "body.png").write_bytes(b"png")
    official_db = data / "official_characters" / "remora"
    official_db.mkdir(parents=True)
    (official_db / "remorise.db").write_bytes(b"db")
    (official_db / "remorise.test.db").write_bytes(b"db2")

    user = data / "characters" / "tsurara"
    _make_character(user, "つらら")
    (user / "model.vrm").write_bytes(b"vrm")
    (user / "remorise.db").write_bytes(b"db")

    broken = data / "characters" / "broken"
    broken.mkdir(parents=True)
    (broken / "character.json").write_text("{not json", encoding="utf-8")

    characters = core.scan_characters(root, data)
    assert [c.character_id for c in characters] == ["remora", "broken", "tsurara"]
    remora, broken_info, tsurara = characters
    assert remora.official and remora.has_sprite and remora.sprite_png_count == 1
    assert remora.databases == [("", 2), ("test", 3)]
    assert broken_info.error
    assert not tsurara.official and tsurara.has_vrm and tsurara.databases == [("", 2)]


def test_settings_round_trip(tmp_path: Path):
    settings = core.LauncherSettings(
        mode="dev", host="100.64.0.1", profile="test", character_id="tsurara", official=False
    )
    settings.save(tmp_path)
    assert core.LauncherSettings.load(tmp_path) == settings
    assert core.LauncherSettings.load(tmp_path / "missing") == core.LauncherSettings()


def test_server_command_only_includes_non_defaults(tmp_path: Path):
    character = core.CharacterInfo("tsurara", official=False, directory=tmp_path)
    command = core.server_command(
        tmp_path,
        mode="prod",
        host="127.0.0.1",
        character=character,
        profile="",
        build_before_start=False,
        python="python",
    )
    assert command == ["python", str(tmp_path / "prod.py"), "--character", "tsurara"]

    command = core.server_command(
        tmp_path,
        mode="dev",
        host="100.64.0.1",
        character=core.CharacterInfo("remora", official=True, directory=tmp_path),
        profile="test",
        build_before_start=True,
        python="python",
    )
    assert command == [
        "python",
        str(tmp_path / "dev.py"),
        "--host",
        "100.64.0.1",
        "--official-character",
        "remora",
        "--profile",
        "test",
    ]


def test_host_and_profile_validation():
    assert core.validate_host("") is None
    assert core.validate_host("localhost") is None
    assert core.validate_host("100.64.0.1") is None
    assert core.validate_host("example.com") is not None
    assert core.is_loopback_host("127.0.0.1")
    assert not core.is_loopback_host("0.0.0.0")
    assert core.validate_profile("test1") is None
    assert core.validate_profile("a b") is not None


def test_field_validation_matches_backend_ranges():
    assert validate_value(FIELD_BY_KEY["LLM_MODEL"], "") is not None
    assert validate_value(FIELD_BY_KEY["LLM_TEMPERATURE"], "") is None
    assert validate_value(FIELD_BY_KEY["LLM_TEMPERATURE"], "2.5") is not None
    assert validate_value(FIELD_BY_KEY["LLM_MAX_TOKENS"], "0") is not None
    assert validate_value(FIELD_BY_KEY["LLM_MAX_TOKENS"], "1.5") is not None
    assert validate_value(FIELD_BY_KEY["SPRITE_MOTION_SPEED"], "0") is not None
    assert validate_value(FIELD_BY_KEY["MEMORY_DECAY_ENABLED"], "maybe") is not None


def test_every_backend_env_key_is_editable():
    # The keys backend/app/config.py reads, plus the dev/prod host
    # variables dev.py and prod.py read. A new backend setting
    # belongs in fields.py too.
    expected = {
        "LLM_BASE_URL",
        "LLM_API_KEY",
        "LLM_MODEL",
        "LLM_MAX_TOKENS",
        "LLM_TIMEOUT_SECONDS",
        "LLM_TEMPERATURE",
        "LLM_FREQUENCY_PENALTY",
        "LLM_PRESENCE_PENALTY",
        "LLM_REPEAT_PENALTY",
        "REMORISE_DATA_DIR",
        "REMORISE_CHARACTER_ID",
        "REMORISE_OFFICIAL_CHARACTER_ID",
        "REMORISE_PROFILE",
        "DATABASE_URL",
        "LLM_CONTEXT_SIZE",
        "CONTEXT_SUMMARY_RATIO",
        "CONTEXT_TARGET_RATIO",
        "SUMMARY_PROTECTED_MESSAGES",
        "RAW_LOG_RETENTION_DAYS",
        "JOB_MAX_ATTEMPTS",
        "JOB_POLL_INTERVAL_SECONDS",
        "ARCHIVE_RETENTION_DAYS",
        "MEMORY_DECAY_ENABLED",
        "MEMORY_DECAY_THRESHOLD",
        "MEMORY_HALF_LIFE_EVENT_DAYS",
        "MEMORY_HALF_LIFE_STATE_DAYS",
        "MEMORY_REACTIVATION_FACTOR",
        "MEMORY_REACTIVATION_MAX_MULTIPLIER",
        "MEMORY_AGENT_MAX_CALLS",
        "MEMORY_AGENT_TIMEOUT_SECONDS",
        "MEMORY_HANDOVER_LIMIT",
        "MEMORY_HANDOVER_TOKEN_BUDGET",
        "MEMORY_RESIDENT_MAX_ITEMS",
        "MEMORY_SIMILARITY_THRESHOLD",
        "EMOTION_HALF_LIFE_MINUTES",
        "AFFINITY_MIN",
        "AFFINITY_MAX",
        "AFFINITY_DELTA_LIMIT",
        "SPRITE_MOTION_ENABLED",
        "SPRITE_MOTION_AMPLITUDE",
        "SPRITE_MOTION_SPEED",
        "SPRITE_MOTION_OVERSCAN",
        "REMORISE_DEV_HOST",
        "REMORISE_PROD_HOST",
    }
    assert {field.key for field in ENV_FIELDS} == expected


def test_normalize_llm_base_url_accepts_typed_shapes():
    assert core.normalize_llm_base_url("http://127.0.0.1:8080/v1") == "http://127.0.0.1:8080/v1"
    assert core.normalize_llm_base_url("http://127.0.0.1:8080/v1/") == "http://127.0.0.1:8080/v1"
    assert core.normalize_llm_base_url("http://127.0.0.1:8080") == "http://127.0.0.1:8080/v1"
    assert core.normalize_llm_base_url("127.0.0.1:8080") == "http://127.0.0.1:8080/v1"
    assert core.normalize_llm_base_url("https://example.com/api/") == "https://example.com/api"
    assert core.normalize_llm_base_url("") is None
    assert core.normalize_llm_base_url("ftp://127.0.0.1") is None


def test_parse_model_ids_reads_openai_shape():
    payload = {"data": [{"id": "model-a"}, {"id": "model-b"}, {"id": "model-a"}, {"x": 1}]}
    assert core.parse_model_ids(payload) == ["model-a", "model-b"]
    assert core.parse_model_ids({"data": "nope"}) == []
    assert core.parse_model_ids(None) == []


class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None

    def read(self) -> bytes:
        return self._body


def test_fetch_model_ids_queries_models_with_key():
    seen = {}

    def opener(request, timeout):
        seen["url"] = request.full_url
        seen["auth"] = request.get_header("Authorization")
        seen["timeout"] = timeout
        return _FakeResponse(b'{"data": [{"id": "model-a"}]}')

    models, error = core.fetch_model_ids("127.0.0.1:8080", "secret", opener=opener)
    assert models == ["model-a"]
    assert error is None
    assert seen == {
        "url": "http://127.0.0.1:8080/v1/models",
        "auth": "Bearer secret",
        "timeout": 5.0,
    }


def test_fetch_model_ids_reports_plain_reasons():
    import urllib.error

    def refused(request, timeout):
        raise urllib.error.URLError(ConnectionRefusedError())

    models, error = core.fetch_model_ids("http://127.0.0.1:8080/v1", opener=refused)
    assert models == []
    assert error is not None and "接続できませんでした" in error

    def unauthorized(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", None, None)

    models, error = core.fetch_model_ids("http://127.0.0.1:8080/v1", opener=unauthorized)
    assert models == []
    assert error is not None and "API キー" in error

    models, error = core.fetch_model_ids("not a url with spaces", opener=refused)
    assert models == []
    assert error is not None and "URL" in error


def test_api_key_field_is_optional():
    assert validate_value(FIELD_BY_KEY["LLM_API_KEY"], "") is None
    assert not FIELD_BY_KEY["LLM_API_KEY"].required


def test_is_distribution(tmp_path):
    assert not core.is_distribution(tmp_path)
    dist = tmp_path / "frontend" / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    assert core.is_distribution(tmp_path)
    (tmp_path / "frontend" / "package.json").write_text("{}", encoding="utf-8")
    assert not core.is_distribution(tmp_path)
