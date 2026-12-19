# クイックスタート

対象読者：とりあえず Remorise を試してみたい人

配布パッケージを使って、最短で動かす手順です。

ソースコードから入れる方法や、設定・起動の詳細は [セットアップ](setup.md) を参照してください。

うまくいかないときは [トラブルシューティング](troubleshooting.md) を参照してください。

## 必要環境

llama.cpp に同梱の llama-server が必要です。
対応する LLM プロバイダは llama.cpp のみで、その他は動作保証・サポートの対象外です。

事前に用意するソフトウェアは llama-server だけです。
Python と依存関係は初回起動時に自動でダウンロードされます。

キャラクターの賢さ、人格、応答の質は、使用するモデルによって大きく左右されます。
モデルに起因する挙動は、Remorise の問題ではありません。

## ダウンロード

使っている OS に合った最新版のアーカイブをダウンロードして展開します。

[![release](https://img.shields.io/github/v/release/datenn-si/remorise?color=9125ba&label=release&style=for-the-badge)](https://github.com/datenn-si/remorise/releases/latest)

[![Windows](https://img.shields.io/badge/Windows-%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89-0078D4?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0iI2ZmZiIgZD0iTTMgMTJWNi43NWw2LTEuMzJ2Ni40OHptMTctOXY4Ljc1bC0xMCAuMTVWNS4yMXpNMyAxM2w2IC4wOXY2LjgxbC02LTEuMTV6bTE3IC4yNVYyMmwtMTAtMS45MVYxMy4xeiIvPjwvc3ZnPg%3D%3D)](https://github.com/datenn-si/remorise/releases/latest/download/remorise-windows-x64.zip)
[![macOS](<https://img.shields.io/badge/macOS%20(Apple%20Silicon)-%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89-000000?style=for-the-badge&logo=apple&logoColor=white>)](https://github.com/datenn-si/remorise/releases/latest/download/remorise-macos-arm64.tar.gz)
[![Linux](https://img.shields.io/badge/Linux-%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89-FCC624?style=for-the-badge&logo=linux&logoColor=white)](https://github.com/datenn-si/remorise/releases/latest/download/remorise-linux-x64.tar.gz)

過去の版は [GitHub Releases](https://github.com/datenn-si/remorise/releases) にあります。

## 起動

展開したフォルダの中の GUI ランチャーを実行します。

- **Windows**
  `launcher.bat` をダブルクリックします。
- **macOS**
  `Remorise.app` をダブルクリックします。
- **Linux**
  `./launcher.sh` を実行します。

初回起動時のみ、Python と依存関係が自動でダウンロードされます（数分かかります）。

> [!WARNING]
> macOS では署名がないため、Gatekeeper の警告でブロックされることがあります。
> その場合は、システム設定の「プライバシーとセキュリティ」を開き、「このまま開く」を選んでください。

ランチャーの「環境設定 (.env)」タブで、必須の設定を済ませてください。

- **`LLM_BASE_URL`**
  LLM API の接続先 URL です。llama-server のアドレスに `/v1` を付けた形で指定します（例：`http://127.0.0.1:8080/v1`）。
- **`LLM_MODEL`**
  接続先の LLM API で使うモデル名です。「接続テスト」で、使えるモデル名を候補から選ぶこともできます。

`LLM_API_KEY` は任意です。サーバー側に手動で API キーを設定した場合のみ必要で、設定していない場合は空のままでよいです。
その他の設定は [設定リファレンス](settings.md) を参照してください。

設定が済んだら、「起動」タブでキャラクターを選んで「開始」を押してください。

ブラウザーで `http://127.0.0.1:8000` を開くとチャットが始まります。

### ランチャーを使用しない場合

ランチャーを使わない場合は、`start.bat`（Windows）、`start.command`（macOS）、`./start.sh`（Linux）でも起動できます。
初回実行時は `backend/.env` が作成されて一度終了するので、必須の設定を済ませてから、もう一度実行してください。

## 更新

新しい版が出ると、ランチャーの起動時に通知が出ます。

ダウンロードを選ぶと、更新用アーカイブファイルが展開先の `Remorise` フォルダ（実行ファイル群が入っている方）に保存されます。ドキュメントフォルダのデータ用 `Remorise` フォルダではありません。

ダウンロードが終わったら、ランチャーを閉じて、展開先フォルダの `update.bat`（Windows）、`update.command`（macOS）、`./update.sh`（Linux）を実行してください。

展開と `backend/.env` の引き継ぎ、古いフォルダーの削除まで自動で行われます。データは展開先フォルダの外（既定ではドキュメントフォルダの `Remorise`）に保存されるため、会話や記憶はそのまま引き継がれます。

更新が終わったら、新しい版のフォルダーのランチャーから起動してください。

同じ内容をダウンロードしたアーカイブファイル内の `README.txt` にも記載しています。

## アンインストール

ダウンロードしたアーカイブファイル内の `README.txt` に記載しています。
