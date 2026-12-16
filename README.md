<!-- markdownlint-disable MD033 MD041 -->
<div align="center">
<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-with-text-dark.svg" />
    <img src="docs/assets/logo-with-text.svg" alt="Remorise" width="320" />
  </picture>
</h1>

**忘れていく記憶、思い出すたびに深まる絆。**

[![release](https://img.shields.io/github/v/release/datenn-si/remorise?color=9125ba&label=release&style=for-the-badge)](https://github.com/datenn-si/remorise/releases/latest)
[![license](https://img.shields.io/badge/license-AGPL--3.0-9125ba?style=for-the-badge)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.png" />
  <img src="docs/assets/banner-light.png" alt="Remorise のバナー" />
</picture>
</div>
<!-- markdownlint-enable MD033 MD041 -->

ローカル LLM と会話するキャラクターチャットです。
一つの会話として、チャット、長期記憶、感情、好感度を保持します。

> [!WARNING]
> これは初期の開発版（v0.x）です。
> 長期間の運用テストはまだ行っておらず、特に記憶の想起まわりは検証の途上です。
> 予期しない挙動があったり、今後の版で挙動が変わったりする可能性があります。
>
> 大切なデータは、データフォルダごとバックアップを取ってからお使いください。

## 目的別ドキュメントガイド

<!-- markdownlint-disable MD033 -->
<div align="center">
<table>
  <tr>
    <td align="center"><a href="docs/quick-start.md"><img src="docs/assets/link-imgs/guide-quick-start.png" alt="使ってみたい" /></a></td>
    <td align="center"><a href="docs/troubleshooting.md"><img src="docs/assets/link-imgs/guide-troubleshooting.png" alt="セットアップや起動、利用で困った" /></a></td>
  </tr>
  <tr>
    <td align="center"><a href="docs/characters.md"><img src="docs/assets/link-imgs/guide-characters.png" alt="キャラクターを自作したい" /></a></td>
    <td align="center"><a href="CONTRIBUTING.md"><img src="docs/assets/link-imgs/guide-contributing.png" alt="開発に参加したい" /></a></td>
  </tr>
</table>
</div>
<!-- markdownlint-enable MD033 -->

ドキュメントの一覧は[ドキュメント目次](docs/README.md)を見てください。

## 特徴

- **ローカルで完結**：llama.cpp の llama-server に接続して動きます。会話も記憶も自分の PC の中にあり、自分で指定しない限り外部のサーバーには送信されません。
- **忘れていく記憶**：記憶には期間があり、時間とともに薄れて忘れられていきます。会話の中で指摘されると想起して、忘れにくくなります。
- **感情と好感度**：会話に合わせて感情と好感度が変化し、立ち絵の表情やポーズ、返答の雰囲気に反映されます。
- **立ち絵**：レイヤー構造の立ち絵で、瞬き、口パク、呼吸のモーションに対応します。  
  表情やポーズの差分も使えます（1 枚絵だけでも表示できます）。
- **キャラクターを自作できる**：設定ファイルを書けば、名前、性格、口調、語尾まで自分のキャラクターに差し替えられます。
- **スマホからも**：本番構成は単一プロセスで動き、スマートフォンのブラウザーからも使えます。
- **データは手元に**：会話と記憶は SQLite ファイルに保存されます。更新時は自動でマイグレーションされるので、データを持ったままアップデートできます。
- **キャラクターの人格が変わらない**：キャラクターの人格に影響を及ぼす更新については、実際にそうした更新を行う際に、利用者が選べる形を検討します。こちら側の更新で人格が勝手に変わることはありません。

> [!WARNING]
> Remorise の更新によって人格が強制的に変わるリスクがないだけで、お使いの LLM モデルを変更した際や推論環境が変わった際まで人格が不変だという保証はできません。
>
> LLM モデルに関しては Remorise 側で制約を設けたりすることはありません。あくまで自分で変更した際に人格が変わるリスクがあります。

## スクリーンショット

<!-- markdownlint-disable MD033 -->
<div align="center">
<table>
  <tr>
    <td align="center" colspan="2"><img src="docs/assets/screenshots/chat-desktop.png" alt="デスクトップのチャット画面" /></td>
  </tr>
  <tr>
    <td align="center" colspan="2">感情と好感度がヘッダーに表示され、立ち絵の表情に反映されます。</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/assets/screenshots/chat-debug.png" alt="デバッグ表示を有効にしたチャット画面" /></td>
    <td align="center"><img src="docs/assets/screenshots/character.png" alt="キャラクター画面" /></td>
  </tr>
  <tr>
    <td align="center">デバッグ表示では、前段処理の内容（感情、気分、好感度の変化、記憶の検索と作成）がその場で確認できます。</td>
    <td align="center">キャラクターの設定と、現在の感情や好感度です。</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/assets/screenshots/sprite-debug.png" alt="立ち絵デバッグ画面" /></td>
    <td align="center"><img src="docs/assets/screenshots/settings.png" alt="設定画面" /></td>
  </tr>
  <tr>
    <td align="center">立ち絵デバッグでは、表情、ポーズ、目や口の状態、モーションを個別に確認できます。</td>
    <td align="center">テーマの色相や、サーバーの動作を調整できます。</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/assets/screenshots/chat-mobile.png" alt="スマートフォンのチャット画面" width="360" /></td>
    <td align="center"><img src="docs/assets/remora.png" alt="同梱キャラクター「レモラ」の立ち絵" width="360" /></td>
  </tr>
  <tr>
    <td align="center">スマートフォンでの会話です。立ち絵の上にメッセージが重なって表示されます。</td>
    <td align="center">同梱キャラクター「レモラ」の立ち絵です。レイヤー構造で、表情やポーズの差分を持ちます。</td>
  </tr>
</table>
</div>
<!-- markdownlint-enable MD033 -->

立ち絵の画像は、AI で生成した画像をもとに制作しています。

## 構成

- `frontend/`：React + TypeScript + Vite の画面。
  立ち絵と会話 UI。
- `backend/`：FastAPI。
  llama.cpp に同梱されている llama-server の OpenAI 互換 API に接続し、SQLite に会話、記憶、状態を保存します。
- `launcher/`：PySide6 の GUI ランチャー。
  サーバーの開始・停止と `backend/.env` の編集を行います。

同梱の公式キャラクターは `characters/remora/` にあります。
自分のキャラクターに差し替えることもできます。

ユーザーキャラクター、画像、レイヤー設定、SQLite データベースはリポジトリ外のデータディレクトリに保存します。
配置と形式は [キャラクター設定フォーマット](docs/characters.md) を参照してください。

## セットアップ

配布パッケージで最短で動かす手順は [クイックスタート](docs/quick-start.md)、ソースコードから入れる方法や設定・起動の詳細は [セットアップ](docs/setup.md) を参照してください。

使っている OS に合った最新版のアーカイブをダウンロードして展開してください。

[![release](https://img.shields.io/github/v/release/datenn-si/remorise?color=9125ba&label=release&style=for-the-badge)](https://github.com/datenn-si/remorise/releases/latest)

[![Windows](https://img.shields.io/badge/Windows-%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89-0078D4?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0iI2ZmZiIgZD0iTTMgMTJWNi43NWw2LTEuMzJ2Ni40OHptMTctOXY4Ljc1bC0xMCAuMTVWNS4yMXpNMyAxM2w2IC4wOXY2LjgxbC02LTEuMTV6bTE3IC4yNVYyMmwtMTAtMS45MVYxMy4xeiIvPjwvc3ZnPg%3D%3D)](https://github.com/datenn-si/remorise/releases/latest/download/remorise-windows-x64.zip)
[![macOS](<https://img.shields.io/badge/macOS%20(Apple%20Silicon)-%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89-000000?style=for-the-badge&logo=apple&logoColor=white>)](https://github.com/datenn-si/remorise/releases/latest/download/remorise-macos-arm64.tar.gz)
[![Linux](https://img.shields.io/badge/Linux-%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89-FCC624?style=for-the-badge&logo=linux&logoColor=white)](https://github.com/datenn-si/remorise/releases/latest/download/remorise-linux-x64.tar.gz)

展開したフォルダの中の GUI ランチャー（Windows は `launcher.bat`、macOS は `Remorise.app`、Linux は `./launcher.sh`）を実行し、ランチャーの「環境設定 (.env)」タブで必須の設定を済ませてから、「起動」タブで開始してください。

> [!WARNING]
> macOS では署名がないため、Gatekeeper の警告でブロックされることがあります。
> その場合は、システム設定の「プライバシーとセキュリティ」を開き、「このまま開く」を選んでください。

必要環境、ソースコードから入れる方法、手動セットアップ、必須・任意の設定、コマンドでの起動、他の端末から開く方法は、[セットアップ](docs/setup.md) にまとめています。

## 開発に参加する

開発環境の構築、開発サーバーの起動、変更の提案方法は [CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。

## ドキュメント

- [ドキュメント目次](docs/README.md)：読者別の一覧
- [クイックスタート](docs/quick-start.md)：配布パッケージで最短で動かす手順
- [セットアップ](docs/setup.md)：ソースコードから入れる方法、設定、起動、更新までの手順
- [キャラクター設定フォーマット](docs/characters.md)：`character.json` と `layers.json` の形式
- [設定リファレンス](docs/settings.md)：環境変数と設定項目の全一覧
- [トラブルシューティング](docs/troubleshooting.md)：エラーコードの対応と、起動できないときの確認事項
- [プライバシーポリシー](docs/privacy-policy.md)：情報の取り扱い
- [他の端末から開く](docs/remote-access.md)：待ち受けアドレスの指定と Tailscale Serve（HTTPS）の違いと注意点
- [Tailscale で tailnet 内を HTTPS 化する](docs/tailscale-https.md)：他の端末から安全に開くための手順
- [記憶処理の流れ](docs/memory-flow.md)：段階 A / B / C と記憶のライフサイクル
- [レモラ利用規約](characters/remora/terms.md)：公式キャラクター「レモラ」の利用条件と、二次創作や商用利用の扱い
- [クレジット](CREDIT.md)：コードでないアセットの権利者と取り扱い
- [API](backend/docs/api.md)：エンドポイントと SSE の契約
- [AGENTS.md](AGENTS.md)：エージェント向け実装規約

## プライバシー

会話、記憶、設定は、あなたの PC のデータフォルダーに保存され、テレメトリ等の送信はありません。
会話や記憶の一部が送られるのは、接続先に設定した LLM（ローカルの llama.cpp など）だけです。

他の端末から接続する場合、アプリ自体に認証はないため、安全な経路（Tailscale Serve など）で公開してください。

詳しくは [プライバシーポリシー](docs/privacy-policy.md) を参照してください。

## セキュリティ

脆弱性の報告方法は [SECURITY.md](SECURITY.md) を参照してください。

## ライセンス

ソースコードは [AGPL-3.0 only](LICENSE) です。

ただし、コードでないアセットは AGPL-3.0 only の対象外であり、著作権はそれぞれの制作者に帰属します。
対象のアセットと取り扱いの詳細は [CREDIT.md](CREDIT.md) を参照してください。

## 支援と連絡先

使ってみて気に入ったら、GitHub でスターを付けてもらえると励みになります。

- GitHub: [datenn-si](https://github.com/datenn-si)
- X: [@datenn_si](https://x.com/datenn_si)
- メール: [こちらのページ](https://datenn.si/email/)から確認
