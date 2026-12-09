# クイックスタート

対象読者：とりあえず Remorise を試してみたい人

最短で動かす手順です。

## 必要環境

ソフトウェア面での必要環境です。

- Node.js 22+
- pnpm 12
- Python 3.11+
- [uv](https://docs.astral.sh/uv/)
- llama.cpp に同梱の llama-server

対応する LLM プロバイダは llama.cpp のみで、その他は動作保証・サポートの対象外です。

キャラクターの賢さ、人格、応答の質は、使用するモデルによって大きく左右されます。モデルに起因する挙動は、Remorise の問題ではありません。

## ダウンロード

> [!NOTE]
> Remorise は非常に初期段階のため、現在配布形式に関しては改善を検討中です。

### 最新版の zip を入れる（推奨）

[リリースページ](https://github.com/datenn-si/remorise/releases/latest)にある、`Assets` > `Source code (zip)` をダウンロードして展開します。

### 開発途中でもなんでもいいから最新版がいい人

[`main.zip`](https://github.com/datenn-si/remorise/archive/refs/heads/main.zip) をダウンロードして展開することで、最新の状態のものを入手することができます。

最新の機能追加やバグ修正を受けることができますが、次のバージョンまでの間の中途半端な状態のものが入る可能性があります。

### Git をお持ちの方

Gitをお持ちの方はGitを利用してクローンする方法が最も簡単です。

```powershell
git clone https://github.com/datenn-si/remorise.git
cd remorise
```

## セットアップ

ソースコードと必要環境に記載されているソフトウェア等を用意してください。

Windowsの場合は、以下のコマンドを実行してセットアップを行えます。

```powershell
.\setup.bat
```

`.bat` の方には英語でしかエラーメッセージが出力されません。うまくいかないときは [トラブルシューティング](troubleshooting.md) を参照することで日本語でのエラーメッセージを確認できます。

`[setup] Setup complete.` と出力され実行が終わればセットアップが正常にできたことになります。

### macOS / Linux

```bash
./setup.sh
```

`.sh` の方は日本語でのエラーメッセージが出力されます。

`[setup] セットアップが完了しました。`と出力され実行が終わればセットアップが正常にできたことになります。

## 必須の設定を済ませる

起動する前に、`backend/.env` で以下の必須項目を設定してください。

- `LLM_BASE_URL`：LLM API の接続先 URL
- `LLM_MODEL`：接続先の LLM API で使うモデル名

`LLM_BASE_URL` と `LLM_MODEL` に既定値はないため、未設定のままだと起動時にエラーになります。

`LLM_API_KEY` は任意です。サーバー側に手動で API キーを設定した場合のみ必要です。  
設定していない場合は空のままでよいです。

## 任意の設定

キャラクターとプロファイルは、任意で指定できます。

サーバーは1プロセスにつき1キャラクターで動きます。

ユーザーキャラクターは起動引数 `--character` か環境変数 `REMORISE_CHARACTER_ID` で、公式キャラクターは起動引数 `--official-character` か環境変数 `REMORISE_OFFICIAL_CHARACTER_ID` で選びます。同じ種類の指定では起動引数が環境変数より優先されます。

両方を指定すると起動時エラーになります。

どちらの指定も無ければ `remora`（同梱の公式キャラクター）で起動します。

データベースはキャラクターごとに分かれます。

同じキャラクターでデータベースを分けたいときは、起動引数 `--profile` か環境変数 `REMORISE_PROFILE` でプロファイルを指定できます。

詳細は [キャラクター設定フォーマット](characters.md) と [設定リファレンス](settings.md) を参照してください。

## 起動する

接続先の LLM サーバーを起動したうえで、展開したフォルダの直下で以下のコマンドを実行します。

`[]` で囲まれた部分は任意の引数です。指定しない場合は `[]` ごと削除し、指定する場合は `[]` を除けて指定します。
`--character` と `--official-character` は、同時には指定できません。

初回は、フロントエンドのビルドも一緒に行う `--build` 付きで起動します。

```bash
python prod.py --build [--character <character_id>] [--official-character <character_id>] [--profile <profile_id>]
```

次回以降は、更新を入れていない限り次のコマンドで起動します。

```bash
python prod.py [--character <character_id>] [--official-character <character_id>] [--profile <profile_id>]
```

ブラウザーで `http://127.0.0.1:8000` を開くとチャットが始まります。

うまくいかないときは [トラブルシューティング](troubleshooting.md) を参照してください。

## 更新

更新するときは、新しい版を取得して、同じ手順でセットアップし直します。

zip で取得した場合は、古いフォルダーをすべて削除してから、新しい版を展開してください。

データはリポジトリの外、ドキュメントフォルダ内の Remorise フォルダに保存されるため、古いフォルダーを削除しても会話や記憶は消えません。

## 関連ドキュメント

手動でのセットアップは [README の手動セットアップ](../README.md#手動セットアップ) に、開発環境の構築は [CONTRIBUTING.md](../CONTRIBUTING.md) にあります。
