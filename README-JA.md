# Pick-a-Recipe 日本語版の案内

最新の機能、技術構成、検証結果、出典は [README.md](README.md) にまとめています。

## はじめて読む方へ

Windows PCのDocker Desktopでアプリを動かし、スマホからはTailscale経由で利用する構成です。PCとスマホを同じTailscaleネットワークへ接続し、PCとDockerを起動しておきます。PC側の確認は `http://localhost:5006`、スマホからの直接接続はPCのTailscale IPと5006番ポートを使用します。HTTPS接続先を用意した環境では、そのURLを使います。

- [前提条件](README.md#この説明書が前提とする環境)
- [起動とスマホ接続](docs/getting-started-ja.md)
- [設計と改善](docs/beginner-story-ja.md)
- [運用と復元](docs/standalone-ja.md)
- [出典とライセンス確認](ATTRIBUTION.md)
- [引き継ぎ資料](docs/handover.md)
