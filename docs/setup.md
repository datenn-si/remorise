# セットアップ

対象読者：Remorise を使ってみたい人

入手からセットアップ、必須の設定、起動までの手順です。

配布パッケージを使う場合は [クイックスタート](quick-start.md) を参照してください。

## 必要環境

どちらの方法でも、llama.cpp に同梱の llama-server が必要です。
対応する LLM プロバイダは llama.cpp のみで、その他は動作保証・サポートの対象外です。

配布パッケージを使う場合、事前に用意するソフトウェアは llama-server だけです。
Python と依存関係は初回起動時に自動でダウンロードされます。

ソースコードから入れる場合は、次のソフトウェアも必要です。

- Node.js 22+
- pnpm 12
- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

キャラクターの賢さ、人格、応答の質は、使用するモデルによって大きく左右されます。モデルに起因する挙動は、Remorise の問題ではありません。

## ソースコードから入れる

Git でクローンして取得します。

```powershell
git clone https://github.com/datenn-si/remorise.git
cd remorise
```

セットアップスクリプトを実行します。

```powershell
# Windows
.\setup.bat

# macOS / Linux
./setup.sh
```

`.bat` の方には英語でしかエラーメッセージが出力されません。うまくいかないときは [トラブルシューティング](troubleshooting.md) を参照することで日本語でのエラーメッセージを確認できます。

<!-- markdownlint-disable MD033 -->
<details>
  <summary><h3>手動セットアップ</h3></summary>

セットアップスクリプトを使わず、手動でセットアップすることもできます。
スクリプトを実行済みの場合は不要です。

- **バックエンド**
  `backend/` で `uv sync` を実行し、`.env.example` を `.env` にコピーします。
- **フロントエンド**
  `frontend/` で `pnpm install` を実行し、`.env.example` を `.env` にコピーします。

</details>
<!-- markdownlint-enable MD033 -->

開発環境の構築は [CONTRIBUTING.md](../CONTRIBUTING.md) を参照してください。

## 設定

### 必須の設定

起動する前に、以下の必須項目を設定してください。
配布パッケージではランチャーの「環境設定 (.env)」タブで、ソースコードから入れた場合は `backend/.env` で設定します。

- **`LLM_BASE_URL`**
  LLM API の接続先 URL です。
- **`LLM_MODEL`**
  接続先の LLM API で使うモデル名です。

`LLM_BASE_URL` と `LLM_MODEL` に既定値はないため、未設定のままだと起動時にエラーになります。
ランチャーの「接続テスト」で、使えるモデル名を候補から選ぶこともできます。

`LLM_API_KEY` は任意です。サーバー側に手動で API キーを設定した場合のみ必要です。
設定していない場合は空のままでよいです。

### 任意の設定

キャラクターとプロファイルは、任意で指定できます。
ランチャーでは「起動」タブで選びます。
コマンドで起動する場合は、起動引数か環境変数で指定します。

サーバーは1プロセスにつき1キャラクターで動きます。

ユーザーキャラクターは起動引数 `--character` か環境変数 `REMORISE_CHARACTER_ID` で、公式キャラクターは起動引数 `--official-character` か環境変数 `REMORISE_OFFICIAL_CHARACTER_ID` で選びます。同じ種類の指定では起動引数が環境変数より優先されます。

両方を指定すると起動時エラーになります。

どちらの指定も無ければ `remora`（同梱の公式キャラクター）で起動します。

データベースはキャラクターごとに分かれます。

同じキャラクターでデータベースを分けたいときは、起動引数 `--profile` か環境変数 `REMORISE_PROFILE` でプロファイルを指定できます。

詳細は [キャラクター設定フォーマット](characters.md) と [設定リファレンス](settings.md) を参照してください。

## 起動

起動方法は、GUI ランチャーとコマンドの2つです。

### GUI ランチャーから起動する（推奨）

- **配布パッケージ**
  Windows は `launcher.bat`、macOS は `launcher.command`、Linux は `./launcher.sh` を実行します。
- **ソースコードから入れた場合**
  Windows は `launcher.bat`、macOS / Linux は `./launcher.sh` を実行します。

キャラクターの選択と `backend/.env` の編集ができます。
接続先 URL の接続テストと、取得したモデル名の候補選択もできます。

開発／本番の切り替えは、ソースコードから入れた場合のみです。
配布パッケージは本番のみで、フロントエンドのビルドも行いません。

詳細は [ランチャーの説明](../launcher/README.md) を参照してください。

### コマンドで起動する

ビルド済みのフロントエンドをバックエンドが配信する、単一プロセス構成で起動します。
Vite の開発サーバーは使いません。

#### 配布パッケージ

配布パッケージでは `start.bat`（Windows）、`start.command`（macOS）、`./start.sh`（Linux）を実行します。

#### ソースコードから入れた場合

ソースコードから入れた場合は、接続先の LLM サーバーを起動したうえで、フォルダの直下で実行します。

`[]` で囲まれた部分は任意の引数です。
指定しない場合は `[]` ごと削除し、指定する場合は `[]` を除けて指定します。
`--character` と `--official-character` は、同時には指定できません。

初回は、フロントエンドのビルドも一緒に行う `--build` 付きで起動します。

```bash
python prod.py --build [--character <character_id>] [--official-character <character_id>] [--profile <profile_id>]
```

次回以降は、更新を入れていない限り次のコマンドで起動します。

```bash
python prod.py [--character <character_id>] [--official-character <character_id>] [--profile <profile_id>]
```

`http://127.0.0.1:8000` で、画面と API の両方が同じオリジンで開けます。
フロントエンドだけをビルドする場合は、`frontend/` で `pnpm build` を実行します。

## 更新

更新を取り込んでから、セットアップスクリプトを実行し直してください。

```bash
git pull
```

データはリポジトリの外に保存されるため、更新しても会話や記憶は消えません。

## 他の端末から開く場合（任意）

既定では、この PC のローカルホスト（127.0.0.1）にだけ待ち受けるため、他の端末からは開けません。

スマートフォンなど他の端末から開く方法は2つあります。待ち受けアドレスを指定して直接開く方法（平文 HTTP）と、Tailscale Serve で HTTPS 化する方法です。

違いと手順は [他の端末から開く](remote-access.md) を参照してください。

待ち受けアドレスは `--host`（または環境変数 `REMORISE_PROD_HOST`）で変更でき、ローカルホスト以外を指定すると起動時に警告が表示されます。

> [!WARNING]
> このアプリには認証がありません。
> ローカルホスト以外で待ち受けると、そのアドレスに到達できる端末からは、会話や記憶を含む全機能が使えます。公開範囲は最小にしてください。

うまくいかないときは [トラブルシューティング](troubleshooting.md) を参照してください。
