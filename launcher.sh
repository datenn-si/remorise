#!/bin/sh
# On macOS the distribution wraps this in Remorise.app so it can
# be double-clicked in Finder without opening a terminal.
set -eu
cd "$(dirname "$0")"

if [ -x ./uv ]; then
  UV="$PWD/uv"
  # Bundled uv (the downloadable distribution): keep the downloaded
  # Python and the uv cache inside this folder, so deleting the
  # folder removes everything fetched for it.
  UV_CACHE_DIR="$PWD/.uv/cache"
  UV_PYTHON_INSTALL_DIR="$PWD/.uv/python"
  export UV_CACHE_DIR UV_PYTHON_INSTALL_DIR
elif [ -x ./tools/uv ]; then
  UV="$PWD/tools/uv"
elif command -v uv >/dev/null 2>&1; then
  UV=uv
else
  echo "[launcher] uv が見つかりません。https://docs.astral.sh/uv/ からインストールしてください。" >&2
  exit 1
fi

# The server runs from the backend venv; prepare it on first run so
# the launcher can start the server right away.
if [ ! -x backend/.venv/bin/python ]; then
  echo "[launcher] 初回起動のため、Python と依存関係をダウンロードしています..."
  if ! (cd backend && "$UV" sync --frozen --no-dev); then
    echo "[launcher] Python と依存関係のインストールに失敗しました。ネットワーク接続を確認して、もう一度実行してください。" >&2
    exit 1
  fi
fi

cd launcher
# Detach so the terminal that launched us can close right away.
nohup "$UV" run python -m remorise_launcher "$@" >/dev/null 2>&1 &
