#!/bin/sh
set -eu
cd "$(dirname "$0")"

if [ -x ./uv ]; then
  UV=./uv
elif [ -x ./tools/uv ]; then
  UV=./tools/uv
elif command -v uv >/dev/null 2>&1; then
  UV=uv
else
  echo "[launcher] uv が見つかりません。https://docs.astral.sh/uv/ からインストールしてください。" >&2
  exit 1
fi

cd launcher
exec "$UV" run python -m remorise_launcher "$@"
