"""Launcher logic that does not need a GUI: .env editing, character
scanning, launcher settings, and server command construction.

Kept apart from the Qt code so it can be tested headlessly and so
the rules (what a character folder is, how .env is rewritten) live
in one place.
"""

import html
import ipaddress
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IS_WINDOWS = sys.platform == "win32"
DEFAULT_HOST = "127.0.0.1"
BACKEND_PORT = 8000
FRONTEND_PORT = 5173
SETTINGS_FILE_NAME = "launcher-settings.json"

_ENV_LINE = re.compile(r"^(?P<comment>#\s*)?(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=(?P<value>.*)$")
_PROFILE_NAME = re.compile(r"[A-Za-z0-9]+")
_DATABASE_FILE = re.compile(r"remorise(?:\.([A-Za-z0-9]+))?\.db\Z")
_ANSI_CSI = re.compile(r"\x1b\[([0-?]*)([ -/]*)([@-~])")
_ANSI_OSC = re.compile(r"\x1b\][^\x07]*(?:\x07|\x1b\\)")

_ANSI_COLORS = (
    "#000000",
    "#800000",
    "#008000",
    "#808000",
    "#000080",
    "#800080",
    "#008080",
    "#c0c0c0",
    "#808080",
    "#ff0000",
    "#00ff00",
    "#ffff00",
    "#0000ff",
    "#ff00ff",
    "#00ffff",
    "#ffffff",
)


def _ansi_256_color(index: int) -> str:
    if index < 16:
        return _ANSI_COLORS[index]
    if index < 232:
        index -= 16
        blue = index % 6
        green = (index // 6) % 6
        red = index // 36
        values = (0, 95, 135, 175, 215, 255)
        return f"#{values[red]:02x}{values[green]:02x}{values[blue]:02x}"
    value = 8 + (index - 232) * 10
    return f"#{value:02x}{value:02x}{value:02x}"


def ansi_to_html(text: str) -> str:
    """Convert ANSI SGR sequences to HTML for the launcher log pane."""
    state: dict[str, str | bool | None] = {
        "bold": False,
        "italic": False,
        "underline": False,
        "reverse": False,
        "foreground": None,
        "background": None,
    }

    def apply_sgr(parameters: str) -> None:
        values = [int(value) if value else 0 for value in parameters.split(";")]
        index = 0
        while index < len(values):
            code = values[index]
            if code == 0:
                state.update(
                    bold=False,
                    italic=False,
                    underline=False,
                    reverse=False,
                    foreground=None,
                    background=None,
                )
            elif code == 1:
                state["bold"] = True
            elif code == 22:
                state["bold"] = False
            elif code == 3:
                state["italic"] = True
            elif code == 23:
                state["italic"] = False
            elif code == 4:
                state["underline"] = True
            elif code == 24:
                state["underline"] = False
            elif code == 7:
                state["reverse"] = True
            elif code == 27:
                state["reverse"] = False
            elif 30 <= code <= 37:
                state["foreground"] = _ANSI_COLORS[code - 30]
            elif 40 <= code <= 47:
                state["background"] = _ANSI_COLORS[code - 40]
            elif 90 <= code <= 97:
                state["foreground"] = _ANSI_COLORS[code - 90 + 8]
            elif 100 <= code <= 107:
                state["background"] = _ANSI_COLORS[code - 100 + 8]
            elif code == 39:
                state["foreground"] = None
            elif code == 49:
                state["background"] = None
            elif code in (38, 48) and index + 1 < len(values):
                key = "foreground" if code == 38 else "background"
                mode = values[index + 1]
                if mode == 5 and index + 2 < len(values):
                    state[key] = _ansi_256_color(values[index + 2])
                    index += 2
                elif mode == 2 and index + 4 < len(values):
                    red, green, blue = values[index + 2 : index + 5]
                    state[key] = f"#{red:02x}{green:02x}{blue:02x}"
                    index += 4
            index += 1

    text = _ANSI_OSC.sub("", text)
    output: list[str] = []
    position = 0

    def append_text(value: str) -> None:
        if not value:
            return
        css: list[str] = []
        if state["bold"]:
            css.append("font-weight:bold")
        if state["italic"]:
            css.append("font-style:italic")
        if state["underline"]:
            css.append("text-decoration:underline")
        foreground = state["foreground"]
        background = state["background"]
        if state["reverse"]:
            foreground, background = background, foreground
        if foreground:
            css.append(f"color:{foreground}")
        if background:
            css.append(f"background-color:{background}")
        escaped = html.escape(value, quote=False)
        if css:
            output.append(f'<span style="{";".join(css)}">{escaped}</span>')
        else:
            output.append(escaped)

    for match in _ANSI_CSI.finditer(text):
        append_text(text[position : match.start()])
        parameters, intermediate, final = match.group(1), match.group(2), match.group(3)
        if final == "m" and not intermediate:
            apply_sgr(parameters)
        position = match.end()
    append_text(text[position:])
    return "".join(output)


def documents_directory() -> Path:
    """Mirror backend/app/config.py: on Windows the documents folder
    is a known folder that may be redirected, so ask the OS.
    """
    if os.name == "nt":
        try:
            import ctypes
            from uuid import UUID

            folder_id_documents = ctypes.create_string_buffer(
                UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7").bytes_le, 16
            )
            result = ctypes.c_wchar_p()
            status = ctypes.windll.shell32.SHGetKnownFolderPath(
                folder_id_documents, 0, None, ctypes.byref(result)
            )
            if status == 0 and result.value:
                documents = Path(result.value)
                ctypes.windll.ole32.CoTaskMemFree(result)
                return documents
        except Exception:
            pass
    return Path.home() / "Documents"


def default_data_directory() -> Path:
    return documents_directory() / "Remorise"


def is_distribution(root: Path = ROOT) -> bool:
    """The downloadable archive: prebuilt frontend, no sources.

    Development mode and the frontend build need the sources and
    Node, so the launcher disables them there.
    """
    return (root / "frontend" / "dist" / "index.html").is_file() and not (
        root / "frontend" / "package.json"
    ).is_file()


def env_file_path(root: Path = ROOT) -> Path:
    return root / "backend" / ".env"


def parse_env_text(text: str) -> dict[str, str]:
    """Active (uncommented) KEY=value pairs; the last one wins, as
    it does for the backend's settings loader.
    """
    values: dict[str, str] = {}
    for line in text.splitlines():
        match = _ENV_LINE.match(line.strip())
        if match and not match.group("comment"):
            values[match.group("key")] = _unquote(match.group("value").strip())
    return values


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _quote(value: str) -> str:
    if value and not any(char in value for char in " \t#'\""):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_env_text(text: str, updates: dict[str, str]) -> str:
    """Rewrite .env with the given values, preserving everything else.

    Comments, blank lines, and keys the launcher does not know stay
    as they are. A key whose only line is the commented example in
    .env.example gets that line activated in place, so the value
    lands next to its explanation. An empty value removes the
    active line (unset), rather than writing KEY=, which the
    backend would read as an explicitly empty string.
    """
    lines = text.splitlines()
    remaining = dict(updates)
    rendered: list[str] = []
    commented_at: dict[str, int] = {}
    for line in lines:
        match = _ENV_LINE.match(line.strip())
        if not match:
            rendered.append(line)
            continue
        key = match.group("key")
        if match.group("comment"):
            commented_at.setdefault(key, len(rendered))
            rendered.append(line)
            continue
        if key not in remaining:
            rendered.append(line)
            continue
        value = remaining.pop(key).strip()
        if value:
            rendered.append(f"{key}={_quote(value)}")
    for key, value in remaining.items():
        value = value.strip()
        if not value:
            continue
        if key in commented_at:
            rendered[commented_at[key]] = f"{key}={_quote(value)}"
        else:
            rendered.append(f"{key}={_quote(value)}")
    return "\n".join(rendered).rstrip("\n") + "\n"


def read_env(root: Path = ROOT) -> dict[str, str]:
    path = env_file_path(root)
    if not path.is_file():
        return {}
    return parse_env_text(path.read_text(encoding="utf-8"))


def write_env(updates: dict[str, str], root: Path = ROOT) -> Path:
    path = env_file_path(root)
    if path.is_file():
        text = path.read_text(encoding="utf-8")
    else:
        example = path.with_name(".env.example")
        text = example.read_text(encoding="utf-8") if example.is_file() else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_env_text(text, updates), encoding="utf-8")
    return path


def resolve_data_directory(env_values: dict[str, str]) -> Path:
    configured = env_values.get("REMORISE_DATA_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    return default_data_directory()


@dataclass
class CharacterInfo:
    character_id: str
    official: bool
    directory: Path
    name: str = ""
    profile: str = ""
    personality: list[str] = field(default_factory=list)
    theme_hue: float | None = None
    has_sprite: bool = False
    sprite_png_count: int = 0
    has_vrm: bool = False
    vrm_size: int = 0
    has_terms: bool = False
    databases: list[tuple[str, int]] = field(default_factory=list)
    error: str = ""

    @property
    def kind_label(self) -> str:
        return "公式" if self.official else "ユーザー"

    @property
    def display_name(self) -> str:
        return self.name or self.character_id

    def figure_label(self) -> str:
        parts = []
        if self.has_vrm:
            parts.append(f"VRM ({format_size(self.vrm_size)})")
        if self.has_sprite:
            parts.append(f"立ち絵 {self.sprite_png_count} 枚")
        return " / ".join(parts) if parts else "姿なし"

    def database_label(self) -> str:
        if not self.databases:
            return "DB なし（初回起動で作成）"
        return "、".join(
            f"{profile or 'デフォルト'} {format_size(size)}" for profile, size in self.databases
        )


def format_size(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size} B"


def _scan_character(directory: Path, *, official: bool, database_directory: Path) -> CharacterInfo:
    info = CharacterInfo(character_id=directory.name, official=official, directory=directory)
    definition = directory / "character.json"
    try:
        data = json.loads(definition.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("character.json がオブジェクトではありません")
    except (OSError, ValueError) as error:
        info.error = f"character.json を読めません: {error}"
        return info
    info.name = str(data.get("name") or "")
    info.profile = str(data.get("profile") or "")
    personality = data.get("personality")
    if isinstance(personality, list):
        info.personality = [str(item) for item in personality]
    hue = data.get("theme_hue")
    if isinstance(hue, (int, float)):
        info.theme_hue = float(hue)
    layers = directory / "layers"
    if (directory / "layers.json").is_file() and layers.is_dir():
        info.sprite_png_count = sum(1 for _ in layers.rglob("*.png"))
        info.has_sprite = info.sprite_png_count > 0
    model = directory / "model.vrm"
    if model.is_file():
        info.has_vrm = True
        info.vrm_size = model.stat().st_size
    info.has_terms = (directory / "terms.md").is_file()
    if database_directory.is_dir():
        for entry in sorted(database_directory.iterdir()):
            match = _DATABASE_FILE.match(entry.name)
            if match and entry.is_file():
                info.databases.append((match.group(1) or "", entry.stat().st_size))
    return info


def scan_characters(root: Path, data_directory: Path) -> list[CharacterInfo]:
    """Official characters from the bundled folder, then user
    characters from the data directory. A folder without a
    readable character.json is listed with its error instead of
    being hidden, because the backend would silently fall back to
    remora for it and the user deserves to see why.
    """
    characters: list[CharacterInfo] = []
    official_root = root / "characters"
    if official_root.is_dir():
        for directory in sorted(p for p in official_root.iterdir() if p.is_dir()):
            if (directory / "character.json").is_file():
                characters.append(
                    _scan_character(
                        directory,
                        official=True,
                        database_directory=data_directory / "official_characters" / directory.name,
                    )
                )
    user_root = data_directory / "characters"
    if user_root.is_dir():
        for directory in sorted(p for p in user_root.iterdir() if p.is_dir()):
            if (directory / "character.json").is_file():
                characters.append(
                    _scan_character(directory, official=False, database_directory=directory)
                )
    return characters


@dataclass
class LauncherSettings:
    mode: str = "prod"
    host: str = DEFAULT_HOST
    profile: str = ""
    build_before_start: bool = False
    character_id: str = ""
    official: bool = True

    @classmethod
    def load(cls, data_directory: Path) -> "LauncherSettings":
        path = data_directory / SETTINGS_FILE_NAME
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        settings = cls()
        if data.get("mode") in ("dev", "prod"):
            settings.mode = data["mode"]
        for key in ("host", "profile", "character_id"):
            if isinstance(data.get(key), str):
                setattr(settings, key, data[key])
        settings.build_before_start = bool(data.get("build_before_start"))
        settings.official = bool(data.get("official", True))
        return settings

    def save(self, data_directory: Path) -> None:
        data_directory.mkdir(parents=True, exist_ok=True)
        payload = {
            "mode": self.mode,
            "host": self.host,
            "profile": self.profile,
            "build_before_start": self.build_before_start,
            "character_id": self.character_id,
            "official": self.official,
        }
        (data_directory / SETTINGS_FILE_NAME).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


def validate_host(host: str) -> str | None:
    host = host.strip()
    if not host or host == "localhost":
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return "ホストは localhost か、このマシンに割り当てられた IP アドレスにしてください"
    return None


def is_loopback_host(host: str) -> bool:
    host = host.strip() or DEFAULT_HOST
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_profile(profile: str) -> str | None:
    profile = profile.strip()
    if profile and not _PROFILE_NAME.fullmatch(profile):
        return "プロファイル名は半角英数字のみです"
    return None


def server_command(
    root: Path,
    *,
    mode: str,
    host: str,
    character: CharacterInfo | None,
    profile: str,
    build_before_start: bool,
    python: str | None = None,
) -> list[str]:
    """The dev.py / prod.py invocation for the chosen settings.

    Only non-default values become arguments, so the command the
    launcher shows in its log is the shortest one that means the
    same thing typed by hand.
    """
    script = "dev.py" if mode == "dev" else "prod.py"
    command = [python or sys.executable, str(root / script)]
    host = host.strip()
    if host and host != DEFAULT_HOST:
        command += ["--host", host]
    if mode == "prod" and build_before_start:
        command.append("--build")
    if character is not None:
        flag = "--official-character" if character.official else "--character"
        command += [flag, character.character_id]
    profile = profile.strip()
    if profile:
        command += ["--profile", profile]
    return command


def server_url(mode: str, host: str) -> str:
    shown = host.strip() or DEFAULT_HOST
    if shown in ("localhost", "0.0.0.0", "::"):
        shown = DEFAULT_HOST
    port = FRONTEND_PORT if mode == "dev" else BACKEND_PORT
    return f"http://{shown}:{port}"


def normalize_llm_base_url(value: str) -> str | None:
    """The base URL to query, or None when it cannot be one.

    People type the llama-server address in several shapes
    (with or without the scheme, the /v1 suffix, a trailing
    slash); all of them mean the same OpenAI-compatible root.
    """
    text = value.strip()
    if not text:
        return None
    if "://" not in text:
        text = "http://" + text
    parts = urllib.parse.urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.netloc or " " in parts.netloc:
        return None
    path = parts.path.rstrip("/")
    if not path:
        path = "/v1"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def parse_model_ids(payload: object) -> list[str]:
    """Model ids from an OpenAI-compatible /models response."""
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if not isinstance(data, list):
        return []
    ids: list[str] = []
    for entry in data:
        if isinstance(entry, dict):
            model_id = entry.get("id")
            if isinstance(model_id, str) and model_id and model_id not in ids:
                ids.append(model_id)
    return ids


def fetch_model_ids(
    base_url: str,
    key: str = "",
    *,
    timeout: float = 5.0,
    opener=None,
) -> tuple[list[str], str | None]:
    """Ask the server which models it serves.

    Returns the model ids, or an empty list and a plain-language
    reason. The launcher shows the reason as-is, so it says what
    to check next instead of quoting the raw exception.
    """
    normalized = normalize_llm_base_url(base_url)
    if normalized is None:
        return [], (
            "接続先 URL の形が正しくありません。http://127.0.0.1:8080/v1 のように入力してください。"
        )
    request = urllib.request.Request(normalized + "/models")
    if key.strip():
        request.add_header("Authorization", "Bearer " + key.strip())
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            return [], (
                f"サーバーが認証を拒否しました（HTTP {error.code}）。API キーを確認してください。"
            )
        return [], (
            f"サーバーがエラーを返しました（HTTP {error.code}）。接続先 URL を確認してください。"
        )
    except TimeoutError:
        return [], "接続がタイムアウトしました。llama-server が起動しているか確認してください。"
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError):
            return [], "接続がタイムアウトしました。llama-server が起動しているか確認してください。"
        return [], (
            "接続できませんでした。"
            "llama-server が起動しているか、接続先 URL のポートを確認してください。"
        )
    except (OSError, ValueError):
        return [], "応答を読み取れませんでした。接続先が llama-server か確認してください。"
    return parse_model_ids(payload), None


RELEASE_API_URL = "https://api.github.com/repos/datenn-si/remorise/releases/latest"
_ASSET_BY_PLATFORM = {
    "win32": "remorise-windows-x64.zip",
    "darwin": "remorise-macos-arm64.tar.gz",
    "linux": "remorise-linux-x64.tar.gz",
}


def current_version(root: Path = ROOT) -> str | None:
    match = re.fullmatch(r"remorise-(\d+\.\d+\.\d+)", root.name)
    if match:
        return match.group(1)
    try:
        return (root / "VERSION").read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.lstrip("v").split(".") if part.isdigit())


def check_for_update(root: Path = ROOT) -> tuple[str, str] | None:
    """(latest version, asset download URL) when a newer release exists."""
    current = current_version(root)
    asset = _ASSET_BY_PLATFORM.get(sys.platform)
    if current is None or asset is None:
        return None
    request = urllib.request.Request(
        RELEASE_API_URL, headers={"Accept": "application/vnd.github+json"}
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        data = json.load(response)
    latest = str(data.get("tag_name", "")).lstrip("v")
    if not latest or _version_tuple(latest) <= _version_tuple(current):
        return None
    for item in data.get("assets", []):
        if item.get("name") == asset:
            return latest, str(item["browser_download_url"])
    return None


def download_update(url: str, root: Path = ROOT, on_progress=None) -> Path:
    """Save the update archive next to the update script (the parent
    of the version folder). on_progress(done, total) is called as
    chunks arrive; total is None when the server does not say."""
    asset = _ASSET_BY_PLATFORM[sys.platform]
    dest = root.parent / asset
    request = urllib.request.Request(url)
    with urllib.request.urlopen(request, timeout=60) as response:
        total = response.headers.get("Content-Length")
        total = int(total) if total and total.isdigit() else None
        done = 0
        with dest.open("wb") as out:
            while chunk := response.read(1024 * 256):
                out.write(chunk)
                done += len(chunk)
                if on_progress is not None:
                    on_progress(done, total)
    return dest
