## 概要

<!-- 何を、なぜ変えたかを記載。Markdownをフルに活用してわかりやすく書く。
     ただし、太字などの装飾を多用しない。重要なことは文章を工夫して目立たせる。 -->

## 関連

<!-- 関連する Issue / Discussions へのリンク。ない場合は「なし」と記載。 -->

## 確認したこと

<!-- 各項目に当てはまらない場合は項目自体を消去してください -->

- [ ] バックエンドを変更した場合：`uv run pytest` と Ruff のチェック（`ruff check`、`ruff format --check`）が通る
- [ ] フロントエンドを変更した場合：`pnpm test`、`pnpm lint`、`pnpm fmt:check`、`pnpm typecheck` が通る
- [ ] ランチャーを変更した場合：`launcher/` で `uv run pytest` と Ruff のチェック（`ruff check`、`ruff format --check`）が通る
- [ ] ドキュメントを変更した場合：リポジトリ直下で `node scripts/fmt-docs.mjs --check` が通る
- [ ] API や SSE の契約を変えた場合：`backend/docs/api.md` と相手側（型・パーサ、またはルートとテスト）を同じ変更で更新した
- [ ] UI を変えた場合：スクリーンショットを添付した
- [ ] AI を使って書いた場合：内容を自分で精査した
