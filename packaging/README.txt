Remorise 配布版の使い方

■ 起動手順（GUIランチャー）

1. アーカイブを展開し、フォルダの中のランチャーを実行します。
   - Windows: launcher.bat をダブルクリック
   - macOS: launcher.command をダブルクリック
   - Linux: ./launcher.sh

   初回のみ、Python と依存関係が自動でダウンロードされます（数分かかります）。

2. 「環境設定 (.env)」タブで、次の2項目を設定して保存してください。
   - LLM_BASE_URL: LLM サーバーの接続先 URL（例: http://127.0.0.1:9931/v1）
   - LLM_MODEL: サーバーで使うモデル名（「接続テスト」で候補から選べます）

   API キーは、llama-server 側に手動でキーを設定した場合だけ入力してください。
   通常は空欄です。
   LLM サーバーは Remorise とは別に起動しておく必要があります。
   動作を検証しているのは llama.cpp です。

3. 「起動」タブでキャラクターを選んで「開始」を押し、
   ブラウザで http://127.0.0.1:8000 を開いてください。

■ 起動手順（ランチャーなし）

start.bat（Windows）、start.command（macOS）、./start.sh（Linux）でも
起動できます。
初回実行時は backend/.env が作成されて一度終了するので、
LLM_BASE_URL と LLM_MODEL を設定してから、もう一度実行してください。

■ macOS で警告が出る場合

この配布物は署名されていないため、初回実行時に Gatekeeper の警告で
ブロックされることがあります。その場合は launcher.command を右クリックして
「開く」を選んでください。一度許可すれば次回から通常通り起動できます。

■ データの場所

会話、記憶、キャラクターのデータは、このフォルダの外に保存されます。
既定ではドキュメントフォルダの Remorise フォルダです
（backend/.env の REMORISE_DATA_DIR で変更できます）。

■ 更新方法

新しい版が出ると、ランチャーの起動時に通知が出ます。
ダウンロードを選ぶと、更新用アーカイブが Remorise フォルダに保存されます。
ダウンロードが終わったらランチャーを閉じ、Remorise フォルダの
update.bat（Windows）、update.command（macOS）、./update.sh（Linux）を
実行してください。展開と backend/.env の引き継ぎ、古いフォルダの削除まで
自動で行われます。データはフォルダ外にあるため、そのまま引き継がれます。

■ アンインストール

このフォルダを削除してください。
ダウンロードされた Python と依存関係もフォルダの中にあるため、一緒に消えます。
データ（ドキュメントフォルダの Remorise）も不要であれば、そちらも削除してください。

■ 困ったとき

エラーコード（E101 など）が出て止まった場合は、トラブルシューティングを
参照してください。
https://github.com/datenn-si/remorise/blob/main/docs/troubleshooting.md
