# Pick-a-Recipe 出典とライセンス

## 上流プロジェクト

基盤となるプロジェクトは [pickeld/pick-a-recipe](https://github.com/pickeld/pick-a-recipe) です。動画取得、AI接続、音声認識、認証、外部レシピ管理との連携などを利用しています。このリポジトリはコンテナから取り出したソースを基に改善したもので、Gitの履歴を保ったGitHub上のforkではありません。

初期取り出しの記録は `CONTAINER-SOURCE-MANIFEST.json`、2026年12月1日の更新は `SOURCE-SYNC-20261201.json` に保存しています。単体保存、日本語表示、計測、文字解析改善、コメント再生成、差分表示についてはREADMEから対応コードを参照できます。開発・検証・文書整備にはCodexの支援を使用しています。

## この改良版の配布について

原作READMEに明記されたMIT宣言に基づき、改良版をMITの条件を保持して配布します。[LICENSE](LICENSE) に標準のMIT許諾文を掲載し、[NOTICE](NOTICE) に原作の表記、出典、追加・改変範囲を記録しています。原作の別ファイルのLICENSEは取得できていないため、このLICENSEを「原作から回収した原文」とはしていません。

`Copyright (c) 2026 imu989 (modifications only)` は追加・改変部分のみを示し、原作全体の所有権を主張するものではありません。原作の著作権者名や年は推測で追加していません。元の表示が後日確認できた場合は、その内容を保持して反映します。

## 原作のMIT宣言の確認

原作はREADMEでMITライセンスを明記しています。この表記は2026年1月13日の [README更新コミット](https://github.com/pickeld/pick-a-recipe/commit/38e358b85ffd302a8c4791e3d7c2d97d65c80897) で追加され、現在のREADMEにも残っています。MITバッジも同日の [別コミット](https://github.com/pickeld/pick-a-recipe/commit/1bdf3cdeed5a31126ffa91446a252b1c54031478) で追加されています。

GitHub公式は、LICENSEファイルを置く方法に加えて、READMEへライセンスを明記する形も案内しています。したがって、LICENSEファイルが存在しないことだけで「ライセンスがない」「原作者の追加許可が必須」とは判断できません。READMEのMIT表明を確認し、原作者への追加許可を公開の必須条件とはしていません。

参照：[GitHub公式 ライセンスの置き場所](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository#determining-the-location-of-your-license)

### 2026年12月1日の追加調査

- 原作HEAD `73acd6f20c309aae524282a8b82507ddc9d09f18` と、公開されているもう1本のブランチ `feat/mealie-optimizer` を確認しました。取得した250コミットとタグの履歴にも、LICENSE・LICENCE・COPYINGに該当するファイルは見つかりませんでした。
- GitHub公開APIのライセンス判定は `null`、LICENSE取得APIは404でした。これはライセンスファイルの未検出を示すもので、READMEのMIT宣言を否定する結果ではありません。
- 公開リリース33件、既存Issue・PR 76件とライセンス関連の公開検索を確認し、コードのライセンスについて別条件を示す説明は見つかりませんでした。Docker Hubの公開説明と手元の原作配布イメージのラベルからも、追加のライセンス本文は得られませんでした。
- 原作者へのメール、Issue、コメントなどの連絡は行っていません。

### 公開時に残すべき情報

MITは一般に改変・配布を認め、著作権表示と許諾文の保持を条件とするライセンスです。原作がMITを選択していることにはREADMEという根拠がありますが、元の著作権表示と参照先LICENSEの原文は未確認です。出典、原作READMEのMIT表記、改変範囲を保持し、著作権者名や年を推測して原文として記載しない方針です。

参照：[GitHub Choose a License MITの条件と本文](https://choosealicense.com/licenses/mit/)

公開にあたり、原作READMEのMIT表記を保存し、標準のMIT許諾文と出典通知を同梱します。原作者への連絡は行っていません。

## 原作者の他作品での扱い

2026年12月1日に、GitHubでfork扱いでない公開リポジトリ9件（本作を含む）を確認しました。6件ではLICENSEファイルにMIT本文がありました。ただし、GitHubでfork扱いでないことは、全コードがその作者の独自制作であることを意味しません。

- [baseus-cam-bridge](https://github.com/pickeld/baseus-cam-bridge/blob/main/LICENSE)、[baseus-home-assistant](https://github.com/pickeld/baseus-home-assistant/blob/main/LICENSE)、[roborock-camera](https://github.com/pickeld/roborock-camera/blob/main/LICENSE)：いずれもMIT本文と `Copyright (c) 2026 pickeld` を記載し、3件のLICENSEファイルは同一内容でした。
- [nuki_integration](https://github.com/pickeld/nuki_integration/blob/main/LICENSE)：MIT本文があり、著作権表示は2024年の別名義です。
- [paperclip-bedrock-tunnel](https://github.com/pickeld/paperclip-bedrock-tunnel/blob/main/LICENSE)：MIT本文があり、著作権行は `Copyright (c) 2026` です。
- [hebrew-wordle](https://github.com/pickeld/hebrew-wordle/blob/main/LICENSE)：MIT本文がありますが、著作権表示はExpoです。このファイルだけで、作者が作品全体へ独自の許諾を与えたとは判断しません。
- [glinet_integration](https://github.com/pickeld/glinet_integration) と [hassio_IsraelRails](https://github.com/pickeld/hassio_IsraelRails)：GitHubのライセンス判定はnull、LICENSE取得APIは404で、READMEにもライセンス表記は見つかりませんでした。

この比較は、作者が複数の作品をMITで公開していることを示し、本作READMEのMIT表明と整合します。本作のLICENSEファイルが同梱漏れである可能性はありますが、それは推測です。他作品の著作権表示やLICENSEを、本作の原文としてそのまま転用する根拠にはしていません。原作者への連絡は行っていません。

## 検証用データと利用データ

`tests/fixtures/vision-benchmark/` の画像は、同フォルダーの `cases.json` と `scripts/create_vision_fixtures.ps1` から作成した固定文面の検証用データです。利用者が取得した投稿動画や写真は含めていません。

依存ライブラリや外部データには、それぞれの利用条件があります。たとえばOpen Food Factsのデータは上流READMEでOpen Database Licenseとして案内されています。アプリのコード、AIモデル、投稿コンテンツの権利はそれぞれ確認が必要です。
