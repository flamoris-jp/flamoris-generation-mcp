# Generation MCP の配布と更新

2.12.2 は Files Dropbox 交換開始の正常応答に含まれる `error: null` の誤判定を修正します。2.12.1 からの更新に対応し、既存の検証、設定、書き出し許可を保持します。

2.12.1 は Files Dropbox 交換の複数チャンク転送時のサイズ照合を修正します。Controller 2.10.1、既存30ツール、書き出し許可と設定を維持します。2.12.0 からの更新に対応します。

2.12.0 は Controller 2.10.1 を維持し、[生成物の Files Dropbox 交換](FILES_EXCHANGE.md)を追加します。既存の環境設定を保持し、対応する30ツールのHubカタログを更新してください。Files 0.5.6の非公開HTTPSバイナリAPIと交換機能、別の明示的な書き出し許可が必要です。既定は無効です。公開・実機反映・転送成功は別の確認です。

## 2.9.0 の配布と更新

[2.9.0の配布カタログ](https://github.com/flamoris-jp/flamoris-generation-mcp/releases/download/v2.9.0/catalog.json)には
Linux amd64・arm64用のイメージと、組み込みのGeneration Controller 2.8.0の情報が含まれます。
Filesの[一括取り込み](LORA_TRAINING.md#direct-files-import-270)は既定で無効です。更新時は運用側の環境設定を保持し、対応するHubカタログも更新してください。
Controllerを別サービスとして導入する必要はありません。
更新前に実行中と状態未確定のJOBを確認し、処理が完了してから更新します。
更新後は system.health で組み込みController 2.8.0と空き状態を確認し、
HubでGenerationの loras.list、loras.register、comfy.register の説明変更を確認して反映します。
29ツールのスキーマと権限は維持します。[追加学習の短時間試験](LORA_TRAINING.md#continuing-from-registered-weights)で段階的に確認します。
LoRA登録は初期状態では無効です。標準のモデルマウントは読み取り専用のまま維持します。利用時は[登録手順](LORA_TRAINING.md#opt-in-registration-250)に従い、運用側で署名設定、利用許可、学習出力の読み取り専用マウント、LoRA専用の書き込みマウントを設定してください。更新後もこの設定が維持されているか確認してください。


Google連携は既定で無効です。利用する場合は更新前に[共有キーと利用設定](NANO_BANANA.md)を設定してください。

## 旧独立版YuE2を使っていた環境

更新後は旧方式の `music-generate` を実行できません。
更新前に旧版で未確定の要求を照合し、必要な出力を取得して保存してください。
保存済みIDと取得済みのアーカイブは維持します。旧レシピの自動変換や再送は行いません。
未確定の予約が残る場合は[復旧手順](LEGACY_RETIREMENT.md)を確認してください。

旧設定 `FLAMORIS_YUE2_CONFIG` と旧出力専用のマウントは運用側で個別に解除してください。
メディアと `FLAMORIS_YUE2_COMFY_CONFIG` は残します。
[ComfyUI版](YUE2_NATIVE_MUSIC.md)の作曲と音楽生成には別途ノードとモデルの承認が必要です。
採譜の設定は独立しています。

## 配布と互換性

インストールを始める前に、[入力値の用途・取得元・自動生成と導入後の設定](FIRST_SETUP.md)を確認してください。Updaterの項目名だけで値を推測せず、このアプリの手順に沿って進めます。

このリポジトリがソース・ビルド・Release・配布物・インストールカタログを管理します。Updaterは配布物を集め直さず、カタログに記載したこのリポジトリのReleaseから、選択したアプリとCPU向けのファイルだけを取得します。

公開成功後のカタログURL：
`https://github.com/flamoris-jp/flamoris-generation-mcp/releases/download/v2.9.0/catalog.json`

`.github/workflows/publish-updater-release.yml` はこのアプリだけをamd64/arm64でビルドし、固定image IDまたは完全なoffline wheelhouse、ファイルのSHA-256、設定と起動方法をカタログへ記録します。`release/install-recipe.json` がアプリ所有のインストール定義です。公開前にUpdater自身の型と実際のprofile展開処理で検証します。検証用のUpdater依存はCIツール環境だけに入れ、アプリのランタイムへは追加しません。

既存のReleaseとタグは上書きしません。更新元の一覧は
[インストール定義](../release/install-recipe.json)の `compatible_from` を参照してください。
CIでは2.8.0からの更新で設定、マウント、保存データの維持と両パッケージの版を確認します。
他の更新元すべてで同じ検証を行ったことや、旧機能を実行できることは意味しません。

カタログの `components` とイメージの版情報の照合には、Updater 1.0.10以降が必要です。別のControllerサービスを起動しません。ComfyUI・モデル・Irodori・Music等の既存ランタイムとそのプロファイルは別途設定します。

Updater 1.0.10以降へ更新後、このURLをカタログ画面へ登録して個別に導入します。アプリ自身の接続トークン・DBパスワード等は必要な設定であり、Updaterのログイン認証とは別です。初回導入後の設定、実際のプロキシ/トンネル、GPU・モデル動作は運用時に確認します。CI・公開成功を実機受入として報告しません。設定・DB・データは実行ファイルの更新対象から分離します。

従来の高度なOwner/移行用SDKは内部統合用としてソースに残りますが、通常のこの新規インストールにOwnerプロファイル・mTLS・DBバックアップ・旧配置の取り込みは要求しません。

## Generation 1.0.3 prerequisites

Generation 1.0.3 catalogs declare embedded Controller 1.0.1. Upgrade Updater to 1.0.9 or newer before installing/updating this catalog; older Updater versions reject the component declaration. Configure ComfyUI nodes/models and shared input storage as described in COMFY_REGISTRATION.md and MANAGED_INPUTS.md. No model downloads or real-host configuration are performed by the source change.
