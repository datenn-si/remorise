"""Assemble the downloadable distribution archive for one platform.

The archive bundles the uv binary, the backend sources, the official
characters and the prebuilt frontend. Python itself and the backend
dependencies are downloaded on first run by the launcher script, so
nothing platform-specific is baked in beyond the uv binary.
"""

import argparse
import hashlib
import shutil
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PLATFORMS = {
    "windows-x64": {
        "uv_binary": "uv.exe",
        "launcher": "start.bat",
        "gui_launcher": "launcher.bat",
        "archive": "zip",
    },
    "linux-x64": {
        "uv_binary": "uv",
        "launcher": "start.sh",
        "gui_launcher": "launcher.sh",
        "archive": "tar.gz",
    },
    "macos-arm64": {
        "uv_binary": "uv",
        "launcher": "start.command",
        "gui_launcher": "Remorise.app",
        "archive": "tar.gz",
    },
}

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".venv", ".env")


def extract_uv(archive: Path, binary_name: str, dest: Path) -> None:
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as zf:
            member = next(name for name in zf.namelist() if Path(name).name == binary_name)
            dest.write_bytes(zf.read(member))
    else:
        with tarfile.open(archive) as tf:
            member = next(m for m in tf.getmembers() if Path(m.name).name == binary_name)
            extracted = tf.extractfile(member)
            if extracted is None:
                raise SystemExit(f"cannot extract {binary_name} from {archive}")
            dest.write_bytes(extracted.read())
    dest.chmod(0o755)


def _normalize_tarinfo(info: tarfile.TarInfo) -> tarfile.TarInfo:
    # The archive must not carry the build machine's owner ids;
    # extracting as another user would fail or warn otherwise.
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    return info


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="version label, e.g. 0.2.0 or dev")
    parser.add_argument("--platform", required=True, choices=sorted(PLATFORMS))
    parser.add_argument("--uv-archive", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="output directory")
    args = parser.parse_args()
    spec = PLATFORMS[args.platform]

    dist = ROOT / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("frontend/dist is missing; build the frontend first")

    top = args.out / "Remorise"
    if top.exists():
        shutil.rmtree(top)
    staging = top / f"remorise-{args.version}"
    staging.mkdir(parents=True)

    shutil.copytree(ROOT / "backend" / "app", staging / "backend" / "app", ignore=IGNORE)
    # README.md is referenced by pyproject.toml; uv sync builds the
    # project itself and fails without it.
    for name in ("pyproject.toml", "uv.lock", ".env.example", "README.md"):
        shutil.copy2(ROOT / "backend" / name, staging / "backend" / name)
    shutil.copytree(ROOT / "characters", staging / "characters", ignore=IGNORE)
    shutil.copytree(dist, staging / "frontend" / "dist", ignore=IGNORE)
    # The GUI launcher ships without its tests; it runs from the
    # bundled uv and shares the backend .env and data directory.
    launcher_dir = staging / "launcher"
    shutil.copytree(
        ROOT / "launcher" / "remorise_launcher",
        launcher_dir / "remorise_launcher",
        ignore=IGNORE,
    )
    shutil.copytree(ROOT / "launcher" / "assets", launcher_dir / "assets", ignore=IGNORE)
    for name in ("pyproject.toml", "uv.lock", "README.md"):
        shutil.copy2(ROOT / "launcher" / name, launcher_dir / name)
    for name in ("prod.py", "dev.py", "LICENSE", "CREDIT.md", "VERSION"):
        shutil.copy2(ROOT / name, staging / name)
    shutil.copy2(ROOT / "packaging" / "README.txt", staging / "README.txt")

    launcher_src = "start.bat" if spec["launcher"] == "start.bat" else "start.sh"
    launcher = staging / spec["launcher"]
    shutil.copy2(ROOT / "packaging" / launcher_src, launcher)
    launcher.chmod(0o755)

    gui_src = "launcher.bat" if spec["gui_launcher"] == "launcher.bat" else "launcher.sh"
    gui_launcher = staging / spec["gui_launcher"]
    if spec["gui_launcher"] == "Remorise.app":
        # A minimal app bundle so Finder launches the GUI without a
        # terminal window. The executable just hands off to the
        # launcher script shipped next to the bundle.
        shutil.copy2(ROOT / "launcher.sh", staging / "launcher.sh")
        (staging / "launcher.sh").chmod(0o755)
        macos_dir = gui_launcher / "Contents" / "MacOS"
        macos_dir.mkdir(parents=True)
        executable = macos_dir / "Remorise"
        executable.write_text(
            "#!/bin/sh\n"
            'cd "$(dirname "$0")/../../.."\n'
            "exec /bin/sh ./launcher.sh\n",
            encoding="utf-8",
        )
        executable.chmod(0o755)
        (gui_launcher / "Contents" / "Info.plist").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
            '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            '<plist version="1.0">\n<dict>\n'
            "<key>CFBundleName</key><string>Remorise</string>\n"
            "<key>CFBundleDisplayName</key><string>Remorise</string>\n"
            "<key>CFBundleIdentifier</key><string>si.datenn.remorise.launcher</string>\n"
            "<key>CFBundleExecutable</key><string>Remorise</string>\n"
            "<key>CFBundlePackageType</key><string>APPL</string>\n"
            "<key>CFBundleShortVersionString</key>"
            f"<string>{args.version}</string>\n"
            "<key>LSMinimumSystemVersion</key><string>11.0</string>\n"
            "</dict>\n</plist>\n",
            encoding="utf-8",
        )
    else:
        shutil.copy2(ROOT / gui_src, gui_launcher)
        gui_launcher.chmod(0o755)

    extract_uv(args.uv_archive, spec["uv_binary"], staging / spec["uv_binary"])

    update_src = "update.bat" if spec["launcher"] == "start.bat" else "update.sh"
    update_name = "update.bat" if update_src == "update.bat" else (
        "update.command" if spec["launcher"] == "start.command" else "update.sh"
    )
    update_script = top / update_name
    shutil.copy2(ROOT / "packaging" / update_src, update_script)
    update_script.chmod(0o755)

    # The archive name carries no version so that
    # releases/latest/download/<name> links stay stable.
    archive = args.out / f"remorise-{args.platform}.{spec['archive']}"
    if spec["archive"] == "zip":
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(top.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(args.out))
    else:
        with tarfile.open(archive, "w:gz") as tf:
            tf.add(top, arcname=top.name, filter=_normalize_tarinfo)

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    print(f"{archive}  {archive.stat().st_size} bytes  sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
