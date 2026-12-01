# Pick-a-Recipe 単体保存版

## 利用環境の前提

Windows PCのDocker Desktopでアプリを動かし、PCでは `http://localhost:5006`、スマホではTailscale経由でアクセスする構成です。PCとスマホを同じTailscaleネットワークに接続し、PC側のアプリを起動しておきます。スマホから指定するのはPCのTailscale IPアドレスとポート5006です。準備と確認の順序は[初心者向け接続手順](getting-started-ja.md#スマホからtailscale経由で開く)を参照してください。

## 調査と実装の順序

2026年11月2日、ローカルと稼働中のSQLiteの双方で、成功履歴7件・全件レシピJSONありを確認しました。従来は解析後のMealie/Tandoor送信が成功条件で、レシピは処理履歴に付随していました。

バックアップ、独立した保存先と移行、単体保存、材料グループと計測、画面の日本語化、回帰テストの順で実装しています。稼働コンテナとMealieは切り替えていません。

## 保存と移行

- 新しいSQLiteテーブル` saved_recipes `にレシピを保存します。処理履歴を削除しても保存レシピは残ります。
- 初回起動時、成功履歴の有効なレシピJSONを複製します。元の履歴は残ります。再起動しても複製は増えません。
- 履歴のjobに記録された所有者を引き継ぎます。所有者不明の過去レシピは管理者のみ閲覧・編集できます。
- 一覧は`/recipes`、APIは`/api/library`と`/api/library/<id>`です。検索は料理名、材料、手順を含むJSON全体が対象です。
- レシピの削除は保存領域から非表示にする方式です。移行元の履歴から復活しません。バックアップや元履歴まで消去する操作ではありません。
- 抽出内容に名前・材料・手順があり、材料の分量が記載されていれば自動保存します。不足時は既存の確認画面で編集して保存します。解析自体の失敗は処理状況から再試行できます。
- 投稿文、取得できたコメント、動画内の文字、音声を解析します。Instagram側の制限やyt-dlpの対応状況によりコメントが取得できない投稿があります。未取得コメントを生成して補完することはありません。
- ☆や★などの接頭記号を保持し、同じ記号を材料グループとして表示します。分量不明は空欄のままです。異なる分量の材料を自動加算しません。
- SQLite日時はUTCのまま保持し、画面ではAsia/Tokyoで表示します。新規設定の出力言語は日本語です。既存の言語設定は維持します。

## バックアップと移行確認の結果

`backups/`にローカルSQLite、両Docker Volumeのアーカイブ、稼働SQLiteのオンラインバックアップがあります。APIキーを含む設定・Cookie・アカウント情報が入る可能性があるため、GitとDockerのビルド対象から除外しています。

- ローカルSQLite：`backups/20261102-161651/pick-a-recipe.db`
- 両Volume：`backups/docker-volumes-20261102-075509.tar.gz`
- 稼働SQLite：`backups/docker-online-pick-a-recipe.db`（整合性検査ok）
- 移行検証用コピー：`backups/migration-verified.db`

移行コピーでは元の成功レシピ7件と保存後7件のJSONがすべて一致しました。Mealieにも7件あり、元投稿URLは全件一致しましたが、名前が1件異なります。Mealie上での編集、画像や補足情報も確認するまでMealieを削除しないでください。今回の自動移行元はPick-a-Recipeの履歴です。Mealie上だけの変更を上書きで同期する処理は行いません。

移行を再検証する場合は、未使用の出力ファイル名を指定します。

```powershell
python scripts/verify_recipe_migration.py --source backups/docker-online-pick-a-recipe.db --destination backups/migration-check-2.db --mealie-archive backups/docker-volumes-20261102-075509.tar.gz
```

ローカルSQLiteの新しいバックアップ：

```powershell
python scripts/backup_sqlite.py
```

稼働SQLiteはWALを含むため、稼働コンテナ内でSQLiteのbackup APIを使用してからコピーします。ファイル単体のコピーで代用しないでください。

```powershell
docker exec pick-a-recipe python -c "import sqlite3; s=sqlite3.connect('/app/data/pick-a-recipe.db'); b=sqlite3.connect('/tmp/par-backup.db'); s.backup(b); assert b.execute('pragma integrity_check').fetchone()[0]=='ok'; b.close(); s.close()"
docker cp pick-a-recipe:/tmp/par-backup.db backups/new-online-backup.db
```

## Dockerの再ビルドと切り替え

作業ディレクトリはこのプロジェクトのルートです。

```powershell
docker compose -f docker-compose.standalone.yml build
```

ビルドは稼働サービスに影響しません。今回確認した既存コンテナはCompose管理ではなく、データVolume名は`pick-a-recipe-data`でした。添付ComposeはこのVolumeを再利用します。別の環境ではVolume名を実際のものに合わせてください。

切り替え前にバックアップを更新し、進行中の解析が完了するのを待ちます。SSO、モバイル認証、プロキシなど独自の環境変数がある場合は既存の設定を新しいComposeへ引き継いでください。秘密値を画面やログに出す必要はありません。

```powershell
docker stop pick-a-recipe
docker rename pick-a-recipe pick-a-recipe-before-standalone
docker compose -f docker-compose.standalone.yml up -d
```

既存コンテナは停止したまま残ります。Mealieは操作しません。Flaskの署名キーを明示指定している場合は同じ値を`.env`で設定するとセッションを維持できます。未指定時はデータ領域に生成・保存します。

PCで `http://localhost:5006/recipes` を開いてログインし、記録上の移行対象7件の名前・材料・手順を確認します。現在の件数は、切り替え前に控えた件数とも照合してください。スマホからはTailscaleへ接続したうえで `http://＜PCのTailscale IPアドレス＞:5006/recipes` を開きます。山括弧を含む部分を実際のPCのTailscale IPアドレスへ置き換えます。

## 動作確認

1. 保存したレシピの一覧、料理名・材料での検索、詳細表示を確認します。
2. 1件を編集し、画面を再読み込みして保存内容が保持されることを確認します。
3. 試験用レシピを削除し、再起動後も一覧へ戻らないことを確認します。
4. 分量・手順が明記されたInstagram投稿を解析し、確認操作なしで保存されることを確認します。
5. 分量が不明な投稿では確認画面が開き、空欄が勝手に補われないことを確認します。
6. ☆醤油・☆みりんと★の材料が別グループで表示されることを確認します。
7. 解析詳細の「処理時間」を開き、最も長い工程とAI処理の内訳を確認します。
8. 画面幅390px程度で、入力・一覧・編集・確認画面に横方向のはみ出しがないことを確認します。日時は日本時間です。
9. 別ユーザーでは他人の保存レシピを閲覧・編集・削除できないことを確認します。

既存の動画解析、認証、キュー、旧Mealie連携は既存テストを維持しています。旧連携のテストでは`PICK_A_RECIPE_STANDALONE=false`を明示しています。

```powershell
docker run --rm --network none --read-only --tmpfs /tmp -e DATA_DIR=/tmp/par-test-data -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python pick-a-recipe:standalone -m unittest discover -s tests
```

実投稿と外部AIを使った確認は上記4〜7で行います。自動テストでは外部サービスをモック化しており、APIを消費しません。

## 処理時間の読み方

2026年11月3日の高速化で、音声解析・文字解析・料理写真の選択を並行実行するようにしました。レシピ生成は写真選択を待ちません。写真選択では元の候補12枚を1枚の一覧画像へまとめてAIへ送り、元画像12枚と選択後の高画質画像は保持します。当時は材料・分量を読むOCR画像を維持しました。11月9日以降は下記の画像サンプリング改善を適用しています。一覧画像の作成に失敗した場合は従来の画像送信へ戻ります。

音声モデルのキャッシュ先は`HF_HUB_CACHE=/app/data/model-cache/huggingface/hub`とし、Docker Volumeへ永続化します。モデル変更時の初回ダウンロードは必要ですが、通常の再ビルドやコンテナ再作成では既存モデルを再利用できます。

同じVolumeを`/tmp`にもマウントし、動画・文字解析結果・料理画像も再作成後に残します。旧構成から変更する際は、旧コンテナを削除する前に`scripts/preserve_analysis_cache.py`を旧コンテナ内で実行し、一時領域の動画キャッシュをデータVolumeへコピーします。これにより確認待ちレシピの画像パスも維持されます。

2026年11月3日の同じ投稿での1回の実測比較は258.672秒→215.397秒（16.7%短縮）、写真選択は85.158秒→29.219秒でした。この比較時点では文字解析用の入力を変更していません。画像枚数を増やした現在版の性能保証を示す数値ではありません。計測時のローカルモデルはgemma3:4b、GPU使用メモリは0でCPU動作でした。AIの応答やPC負荷により所要時間は変動します。

`audio_analysis`、`visual_analysis`、`dish_image_selection`は並行タスクそれぞれの実時間です。主処理スレッドだけが進捗とSQLiteを更新し、タスクごとの計測値は終了後に集約します。AIサーバー側の同時実行数によっては要求が順番待ちになるため、並行化の効果は環境に依存します。

`recipe_jobs.timings_json`と自動保存レシピの`processingTimes`に秒数を保存します。投稿情報・動画取得・音声・文字抽出・画像選択・AIレシピ生成を区別できます。動画をAIサービスへ送る経路では、アップロード、リモート処理待ち、生成を別々に計測します。画像を送る経路では`ai_images`に画像の送信とAI解析の合計が入ります。内訳は工程時間に含まれるため、単純に全数値を足さないでください。

最も時間がかかった工程を画面に表示します。キャッシュを利用した場合はその所要時間です。実際のボトルネックは投稿・モデル・サーバー性能に依存するため、実解析結果で判断します。計測では入力文、URL、APIキーをログへ出しません。既存のログ秘匿処理も維持しています。

## 11月9日以降の機能更新

画像で文字を読む経路は、約0.5秒間隔、最大240枚を抽出し、8枚ずつAIへ渡します。長い動画では上限に合わせて間隔が広がるため、短時間の表示を必ず取得できるわけではありません。画像キャッシュは `visual_frames_v2/`、文字結果は `visual_v2_<language>.txt` です。以前のキャッシュと分けて再解析します。

取得したコメントは投稿者情報と合わせて扱い、投稿者の訂正や固定コメントを優先します。自動取得できなかった場合は、レシピ詳細・処理履歴・保存前の確認画面でコメントを貼り付け、編集可能な下書きへ再生成できます。追加・削除の差分を確認してから保存します。保存レシピ詳細からの保存はライブラリ、処理履歴からの保存は履歴を更新します。保存済みレシピは自動では再生成しません。

12月1日に公開候補と稼働ソースを照合し、対応170ファイルの一致、Python 362テスト、フロントエンド9テスト、TypeScriptとViteのビルドを確認しました。実AIでの再生成からスマホでの保存までの一連の確認は別途必要です。

## 切り戻しと復元

アプリだけ切り戻す場合：

```powershell
docker compose -f docker-compose.standalone.yml down
docker rename pick-a-recipe-before-standalone pick-a-recipe
docker start pick-a-recipe
```

`down -v`は使いません。新しい保存テーブルは追加方式なので元の履歴は保持されています。

DBそのものを復元するときはアプリを停止し、現在のDBを別途退避してから、オンラインバックアップをデータVolumeへ戻します。停止後の古い`pick-a-recipe.db-wal`と`pick-a-recipe.db-shm`はDBと組み合わせないでください。安全に検証するには、まず新しいVolumeへバックアップを配置し、ComposeのVolume名をその検証用Volumeへ変更します。既存VolumeとMealieは残したまま復旧を確認できます。
