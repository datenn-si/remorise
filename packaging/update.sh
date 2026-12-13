#!/bin/sh
set -eu
cd "$(dirname "$0")"
archive=""
for f in remorise-*.tar.gz; do
  [ -f "$f" ] && archive="$f"
done
if [ -z "$archive" ]; then
  echo "更新用アーカイブが見つかりません。"
  echo "ランチャーからダウンロードして、このフォルダに置いてください。"
  exit 1
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
tar -xzf "$archive" -C "$tmp"
new_dir=""
for d in "$tmp"/Remorise/remorise-*/; do
  [ -d "$d" ] && new_dir="${d%/}"
done
if [ -z "$new_dir" ]; then
  echo "アーカイブの中身が想定と違います。"
  exit 1
fi
new_name="$(basename "$new_dir")"
if [ -d "$new_name" ]; then
  echo "$new_name は既にあります。"
  exit 1
fi
old_env=""
for d in remorise-*/; do
  [ -f "${d}backend/.env" ] && old_env="${d}backend/.env"
done
mv "$new_dir" "$new_name"
if [ -n "$old_env" ]; then
  cp "$old_env" "$new_name/backend/.env"
fi
for d in remorise-*/; do
  if [ "${d%/}" != "$new_name" ]; then
    rm -rf "$d"
  fi
done
cp "$tmp"/Remorise/update.* . 2>/dev/null || true
rm -f "$archive"
echo "更新が完了しました。$new_name のランチャーから起動してください。"
