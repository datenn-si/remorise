#!/bin/sh
# Launcher for the downloadable distribution. The same file ships as
# start.command on macOS so it can be double-clicked in Finder.
set -eu
cd "$(dirname "$0")"

# Keep the downloaded Python and the uv cache inside this folder,
# so deleting the folder removes everything this launcher fetched.
UV_CACHE_DIR="$PWD/.uv/cache"
UV_PYTHON_INSTALL_DIR="$PWD/.uv/python"
export UV_CACHE_DIR UV_PYTHON_INSTALL_DIR

if [ ! -x ./uv ]; then
  echo "[start] E101: uv が見つかりません。アーカイブを展開し直してください。" >&2
  exit 1
fi

if [ ! -f backend/.env ]; then
  if ! cp backend/.env.example backend/.env; then
    echo "[start] E103: backend/.env の作成に失敗しました。" >&2
    exit 1
  fi
  echo "[start] backend/.env を作成しました。LLM_BASE_URL と LLM_MODEL を設定してから、もう一度実行してください。"
  exit 0
fi

if [ ! -x backend/.venv/bin/python ]; then
  echo "[start] 初回起動のため、Python と依存関係をダウンロードしています..."
  if ! (cd backend && ../uv sync --frozen --no-dev); then
    echo "[start] E102: Python と依存関係のインストールに失敗しました。ネットワーク接続を確認して、もう一度実行してください。" >&2
    exit 1
  fi
fi

exec backend/.venv/bin/python prod.py "$@"
