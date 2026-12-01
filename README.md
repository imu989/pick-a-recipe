# Pick-a-Recipe 日本語 単体保存版

料理動画やレシピページから抽出した内容を、単独で保存・検索・編集できるようにした個人運用向けの改良版です。日本語の材料・分量を確認し、スマホからも扱いやすいレシピ管理を目指しています。

## プロジェクトの位置づけ

本プロジェクトは [pickeld/pick-a-recipe](https://github.com/pickeld/pick-a-recipe) を基にしています。動画取得、AI接続、音声認識、認証、Mealie/Tandoor連携などの基盤は上流由来です。ゼロから制作したアプリとして紹介するものではありません。

このリポジトリでは、単体保存、既存履歴からの移行、日本語表示、処理時間の計測、動画文字解析、コメントからの再生成、再生成前後の差分表示を追加・改善しています。開発と文書整備にはCodexの支援を使用しています。詳しい背景と実装箇所は[設計と改善の解説](docs/beginner-story-ja.md)を参照してください。

**ライセンスと出典**：原作READMEのMIT宣言に基づき、標準のMIT許諾文を [LICENSE](LICENSE)、原作の表記と出典を [NOTICE](NOTICE) に掲載しています。原作から別ファイルのLICENSE原文は取得できていないため、復元した原文としては扱っていません。追加部分の著作権表示と原作の権利を区別しています。[詳しい出典](ATTRIBUTION.md)も参照してください。

## 追加した機能と設計の工夫

- **独立したレシピ保存**：処理履歴と `saved_recipes` を分離し、履歴を整理してもレシピを保持します。移行は再起動で重複しない方式とし、所有者ごとの閲覧・編集権限を扱います。実装：[recipe_library.py](ui/recipe_library.py)、[database.py](ui/database.py)。
- **日本語での確認と修正**：分量が不明な場合は確認画面を開き、☆・★などの材料グループを保持します。長いレシピ本文がスマホで操作欄と重ならないよう、本文の高さと折り返しを修正しました。実装：[recipe-view.tsx](ui/frontend/src/components/recipe-view.tsx)。
- **短時間の字幕への対応**：画像解析経路は約0.5秒間隔、最大240枚でサンプリングし、8枚ずつAIへ渡します。動画を直接扱える接続先では直接送信を維持します。実装：[transcriber.py](transcriber.py)、テスト：[test_visual_sampling.py](tests/test_visual_sampling.py)。
- **取得できないコメントの補完操作**：投稿者コメントを貼り付け、現在のレシピと合わせて再生成できます。生成結果は編集可能な下書きに反映し、確認後に保存します。自動取得できなかったコメントを取得済みとは扱いません。実装：[comment-regenerator.tsx](ui/frontend/src/components/comment-regenerator.tsx)、[recipe_library.py](ui/recipe_library.py)。
- **再生成結果の差分確認**：料理名・説明・人数・材料・手順について追加と削除を示します。分量変更は旧行の削除と新行の追加、手順の並べ替えは順序変更として表示します。実装：[recipe-changes.ts](ui/frontend/src/lib/recipe-changes.ts)。
- **処理時間を測って改善**：音声・文字解析・写真選択を並行実行し、工程別の秒数を保存します。写真選択では候補を一覧画像へまとめます。実装：[pipeline.py](pipeline.py)、[processing_metrics.py](processing_metrics.py)。

## 技術構成

バックエンドはPython・Flask、データ保存はSQLiteです。フロントエンドはReact・TypeScript・Viteを使います。動画取得はyt-dlp、動画・音声処理はFFmpeg、音声認識はWhisper、画像と文章の解析は設定したAI接続先が担います。Dockerの複数段ビルドでフロントエンドを組み立て、Pythonアプリと合わせて配信します。

URL登録から、動画・投稿情報取得、音声と画面文字の解析、レシピ生成、内容確認、SQLite保存へ進みます。コメントからの再生成も、確認してから保存する経路です。UIの下書きと保存済みデータを分けることで、再生成しただけで元データを上書きしないようにしています。

## はじめて読む方へ

操作を始める前に、アプリを動かす端末、接続方法、データの保存先を確認してください。コマンドはWindowsのPowerShellを想定しています。

### この説明書が前提とする環境

- **アプリを動かす場所**：Windows PC上のDocker Desktopです。スマホは操作画面として使い、解析とデータ保存はPC側で行います。利用中はPCとDockerを起動し、PCをスリープさせないようにします。
- **PCからのアクセス**：アプリを動かしているPCで `http://localhost:5006` を開きます。
- **スマホからのアクセス**：個人運用では **Tailscaleを使用しています**。PCとスマホを同じTailscaleネットワーク（tailnet）へ接続し、端末間の通信を許可します。直接接続ではPCのTailscale IPとポート5006を使います。HTTPSの接続先を別途設定した環境では、そのURLを使用します。[スマホ接続手順](docs/getting-started-ja.md#スマホからtailscale経由で開く)で確認できます。
- **AIの構成**：検証記録の基準はWindows側のOllama `gemma3:4b`、Whisper `small`、日本語出力です。モデル本体は別途用意し、実際の設定はアプリの設定画面で確認します。外部AIサービスを選ぶ場合は料金や送信先も確認してください。
- **保存方式**：Mealieを必要としない単体保存モードです。レシピ・アカウント・設定はDocker Volume `pick-a-recipe-data` に保持します。GitHubはコードと説明書の保存先です。

Tailscaleは端末間の接続を担い、GitHubの公開範囲とは別に管理します。添付ComposeはPCのポート5006を公開するため、実際に接続できる範囲はPCのファイアウォールとネットワーク設定にも依存します。

### 読み進める順番

- [設計と改善の解説](docs/beginner-story-ja.md)：課題、設計理由、追加実装の背景。
- [起動とGitHub保存の手順](docs/getting-started-ja.md)：操作の意味、スマホ接続、確認方法。
- [詳しい運用手順](docs/standalone-ja.md)：バックアップ、移行、切り替え、復元。
- [今後の改善](docs/improvements-ja.md)：測定と精度確認の進め方。
- [引き継ぎ資料](docs/handover.md)：変更履歴と確認結果。

## 新しい環境で起動する

すでに `pick-a-recipe` が動いているPCでは、先に[切り替え手順](docs/standalone-ja.md#dockerの再ビルドと切り替え)を確認してください。以下は新規環境の手順です。

```powershell
docker volume create pick-a-recipe-data
docker compose -f docker-compose.standalone.yml up -d --build
```

PCで `http://localhost:5006` を開き、管理者アカウントを作成してAI接続先を設定します。Windows側のOllamaへDockerから接続する場合、通常は `http://host.docker.internal:11434/v1` を指定します。Whisperなどの初回モデル取得には時間がかかります。

保存レシピは `/recipes` から開けます。コメント貼り付けによる再生成では、材料や手順の追加・削除を見てから保存してください。

## 最新性と検証結果

2026年12月1日、公開候補のアプリソース・テスト・補助スクリプト170ファイルを、稼働中コンテナ内の対応ファイルとSHA-256で照合し、全件一致を確認しました。これは個人運用中の改良版との一致を示します。上流の最新版を取り込んだという意味ではありません。同期した24ファイルの一覧とハッシュは [SOURCE-SYNC-20261201.json](SOURCE-SYNC-20261201.json) にあります。

- **Python**：ネットワークなし、本番データ未接続、ソース読み取り専用のコンテナで、全362テスト成功。上流由来のテストも含む回帰テストです。
- **フロントエンド**：既存9テスト成功。Dockerの `node-build` ステージでTypeScriptチェックとViteビルドに成功しました。
- **データ移行の過去記録**：2026年11月2日の検証用コピーで、移行元7件と移行後7件のJSONが一致しました。
- **処理時間の過去記録**：2026年11月3日の同一投稿1回の比較は258.672秒から215.397秒で16.7%短縮でした。11月9日には画像解析枚数を増やしたため、この数値を現在版の速度保証としては扱いません。

自動テストは外部AIの出力精度を保証しません。実投稿と実AIを使った再生成から差分表示・保存までの一連の実機確認、最新の画像解析方式での速度再計測は今後の課題です。Instagram側の制限でコメントや動画を取得できない場合があります。

### 検証コマンド

Pythonの回帰テストは、本番Volumeを接続せず、一時データ領域を指定して実行します。

```powershell
docker compose -f docker-compose.standalone.yml build
docker run --rm --network none --read-only --tmpfs /tmp -e DATA_DIR=/tmp/par-test-data -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python pick-a-recipe:standalone -m unittest discover -s tests
docker build --target node-build -t pick-a-recipe:frontend-check .
docker run --rm --network none pick-a-recipe:frontend-check npm test
```

## 出典と保存対象

上流由来の説明書は [UPSTREAM-README.md](docs/UPSTREAM-README.md)、出典・ライセンス確認状況は [ATTRIBUTION.md](ATTRIBUTION.md) を参照してください。`CONTAINER-SOURCE-MANIFEST.json` は最初に取り出した時点の記録で、現在版全体のハッシュ一覧ではありません。

GitHubには実際のレシピDB、投稿動画、取得コメント、Cookie、APIキー、ログ、モデル、バックアップを含めません。OCR比較用の画像はリポジトリ内の固定文面から作成した検証用データです。レシピやアカウントの復元には、別途管理したSQLite・Volumeのバックアップが必要です。公開リポジトリの閲覧者に個人運用サーバーを提供する構成ではありません。
