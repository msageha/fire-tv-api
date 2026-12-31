# Fire TV API

[![CI](https://github.com/msageha/fire-tv-api/actions/workflows/ci.yaml/badge.svg?event=pull_request)](https://github.com/msageha/fire-tv-api/actions/workflows/ci.yaml)

Fire TV (Fire TV Stick など) を、LAN から HTTP で操作する非公式の REST サーバーです。
スマートフォンの Fire TV アプリと同じ、機器の操作用 API に直接つなぎます。クラウドも ADB も使いません。ブラウザで操作する Web UI も配信します。

```mermaid
flowchart LR
    client([HTTP client]) -- "HTTP (REST)" --> api[fire-tv-api]
    browser([ブラウザ]) -- "HTTP (Web UI)" --> api
    api -- "HTTP (起動・機種の照会)<br/>HTTPS (操作)" --> dev[(Fire TV)]
```

できること:

- リモコンのボタン (十字キー・決定・戻る・ホーム・メニュー・再生と一時停止・早送りと早戻し・スリープと復帰・音量と消音・テレビの電源)
- インストール済みのアプリの一覧と起動 (Web UI には YouTube・Netflix・ABEMA・Prime Video を開くボタンもある)
- YouTube の動画と Netflix の作品を、URL から開く
- テレビで開いている入力欄への文字入力 (日本語も入る)
- 上の操作をブラウザから行い、どの Fire TV につながっているかも見られる Web UI

再生中の内容・前面のアプリ・音量の値・スリープ中かどうかは、この操作用 API からは読めません。

> [!WARNING]
> 認証はありません。LAN 内の誰でも操作できる前提で運用してください。

## セットアップ

[mise](https://mise.jdx.dev/) を使います。

1. clone したリポジトリのルートでツールを入れます。`mise install` は、ツールに続けて Python の依存 (`api/.venv`) と Web UI の依存 (`web/node_modules`) を入れ、git hooks を登録します。

   ```bash
   mise trust
   mise install
   ```

2. 接続先の Fire TV の IP アドレスかホスト名を、git 管理外の `mise.local.toml` に書きます。IP アドレスは、Fire TV の「設定」→「My Fire TV」→「バージョン情報」→「ネットワーク」で確かめられます。
   `mise.toml` には作者の環境の接続先があり、シェルの環境変数より優先されるので、シェルではなくこのファイルで上書きします。

   ```toml
   [env]
   FIRE_TV_HOST = "192.168.1.20"
   ```

## 起動

Web UI を build してから、API サーバーを起動します。Web UI と Swagger UI (`/docs`) を使わないなら `mise run build-web` は要りません。

```bash
mise run build-web
mise run dev
```

http://127.0.0.1:8000/ で Web UI を、http://127.0.0.1:8000/docs で Swagger UI を開けます。

Docker で動かすなら `mise run run-image` です (image の build も行い、LAN 内のほかの機器からもホストの port 8000 で開けます)。

## ペアリング

最初に 1 回だけ、テレビの前で行います。Web UI では「テレビに PIN を出す」を押し、テレビに出た 4 桁の PIN を入れます。API では次のとおりです。

```bash
curl -X POST http://127.0.0.1:8000/api/pairing/start
curl -X POST -H 'Content-Type: application/json' -d '{"pin": "1234"}' http://127.0.0.1:8000/api/pairing/verify
```

Fire TV が発行した token は、サーバーが `TOKEN_FILE` のファイル (所有者だけが読める権限) に保存し、再起動の後も使います。token を持つ人は、その Fire TV を LAN から操作できます。
Fire TV を初期化したときなど、保存した token を受け付けなくなったら、操作は 409 (`code` は `not_paired`) になります。ペアリングをやり直すと、token を置き換えます。

## 使い方

| エンドポイント             | 内容                                                                                   | ペアリング |
| -------------------------- | -------------------------------------------------------------------------------------- | ---------- |
| `GET /api/health`          | サーバーの生存の確認 (Fire TV には触れない)                                            | 不要       |
| `GET /api/device`          | 接続先のアドレスと、Fire TV の名前・機種・機体の ID                                    | 不要       |
| `GET /api/pairing`         | ペアリングの有無 (Fire TV には触れない)                                                | 不要       |
| `POST /api/pairing/start`  | PIN をテレビに出す                                                                     | 不要       |
| `POST /api/pairing/verify` | PIN を渡してペアリングを終える                                                         | 不要       |
| `GET /api/status`          | OS とリモコンアプリ用サービスの版                                                      | 要         |
| `POST /api/key`            | ボタンを押す (`button`、押す回数 `repeat` は 1〜50 で省略時は 1)                       | 要         |
| `GET /api/apps`            | インストール済みのアプリの一覧                                                         | 要         |
| `POST /api/apps/launch`    | アプリを起動する (`app_id`)。スリープ中なら復帰させてから起動する                      | 要         |
| `POST /api/links/open`     | YouTube の動画か Netflix の作品の URL を開く (`url`)。スリープ中なら復帰させてから開く | 要         |
| `POST /api/keyboard`       | テレビで開いている入力欄に文字を入れる (`text`)                                        | 要         |

操作の成功の応答は 204 (本文なし) です。

```bash
curl -X POST -H 'Content-Type: application/json' -d '{"button": "down", "repeat": 3}' http://127.0.0.1:8000/api/key
curl -X POST -H 'Content-Type: application/json' -d '{"app_id": "com.netflix.ninja"}' http://127.0.0.1:8000/api/apps/launch
curl -X POST -H 'Content-Type: application/json' -d '{"url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ"}' http://127.0.0.1:8000/api/links/open
```

アプリの起動とリンクの 204 は、Fire TV が要求を受け付けたことだけを示します。インストールしていないアプリならテレビにインストールの画面が出て、Fire TV が知らない ID でも 204 になります。
Prime Video は一覧に出ませんが、`com.amazon.avod` で起動できます。

YouTube と Netflix のほかのアプリの作品や Web ページは、URL からは開けません。

失敗は `{"detail": ...}` で返します。

| status | 意味                                                                                                                                       |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| 409    | 今の状態では操作できない。`code` は `not_paired` (ペアリングが要る)・`pin_rejected` (PIN が違う)・`keyboard_closed` (入力欄が開いていない) |
| 422    | 要求の形が誤っているか、`url` が YouTube の動画でも Netflix の作品でもない                                                                 |
| 502    | Fire TV がエラーか、解釈できない応答を返した                                                                                               |
| 504    | Fire TV に接続できないか、期限 (25 秒) までに終わらない。操作の途中なら、どこまで実行されたかは分からない                                  |

## 設定

環境変数で渡します。

| 変数            | 必須 | 内容                                                                                                                                          |
| --------------- | ---- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `FIRE_TV_HOST`  | ○    | Fire TV の IPv4 アドレスかホスト名 (port と scheme を付けない)。アドレスが変わらないよう、ルーターの DHCP 予約などで固定する                  |
| `TOKEN_FILE`    | ○    | token を保存するファイル。ディレクトリは先に作っておく。`mise run dev` では `tmp/token`、Docker イメージでは `/data/token` に設定してある     |
| `ALLOWED_HOSTS` |      | IP アドレスと `localhost` のほかに受け付ける、このサーバーのホスト名 (`,` 区切り、port と scheme を付けない)。ほかの名前の要求には 400 を返す |

Docker イメージは UID 65532 で動くので、`/data` には、その UID が書ける volume を mount します。空の named volume なら、イメージの `/data` の所有者を引き継ぎます。mount しないと、read-only の root filesystem では起動に失敗し、書き込める root filesystem ではコンテナを作り直すたびに token が消えます。

## 注意

- 操作用 API は Amazon が公開していないもので、Fire TV の更新で使えなくなることがあります。形式と確かめた範囲は [docs/protocol.md](docs/protocol.md) にあります。
- 操作用 API のサービスは、ふだんは止まっています。最初の操作は、サービスを起動させてから送るので、数秒かかります。
- 深いスリープに入った Fire TV と、電源が切れた Fire TV は応答しないので、504 になります。リモコンやテレビで復帰させてください。
- 認証の代わりに、ブラウザから悪用される経路を塞いでいます。別のサイトのページからの状態を変える要求は 403 で、攻撃者のドメインをこのサーバーに向ける DNS rebinding は、知らないホスト名の要求を 400 で断って防ぎます。
- Web UI のアプリの画像は、画面を開いた端末が Amazon のサーバーから直接読みます。インターネットに出られない端末では、画像だけが出ません。
- Fire TV の証明書は自己署名なので検証しません。LAN の中で Fire TV になりすました機器には、ペアリングの PIN・token と操作の内容が渡ります。

## 開発

コードの構成・検査・CI・リポジトリ設定は [docs/development.md](docs/development.md) にあります。タスクは `mise run <task>` で実行します。

## 免責 / Disclaimer

本プロジェクトは **Amazon 非公式**で、Amazon.com, Inc. とその関連会社とは関係ありません。

- 自分が管理する機器にだけ使ってください。
- 本ソフトウェアは現状有姿 (AS IS) で提供し、いかなる保証もありません。

## ライセンス

[AGPL-3.0](LICENSE)

## タスク一覧

<!-- dprint-ignore-start -->
<!-- mise-tasks -->
## `build-image`

- **Usage:** `build-image`

Docker イメージ fire-tv-api:latest を build する

## `build-web`

- Depends: openapi-client

- **Usage:** `build-web`

web UI をビルドし、API が /static/ で配信する api/src/api/static に置く

## `check-image`

- Depends: build-image

- **Usage:** `check-image`

Docker イメージを build し、read-only・capability なしで起動して、/api/health と web UI が応答することと、知らないホスト名の要求を断ることを確かめる (CI の image job と同じ)。Fire TV には接続しない

## `clean`

- **Usage:** `clean`

キャッシュを削除する

## `dev`

- **Usage:** `dev`

API の開発サーバーを http://127.0.0.1:8000 で起動する。ソースを変えると自動で再起動する

## `dev-web`

- Depends: openapi-client

- **Usage:** `dev-web`

web UI の開発サーバーを http://127.0.0.1:4321/static/ で起動する。/api への要求は mise run dev のサーバーへ送る

## `docs`

- **Usage:** `docs`

README.md のタスク一覧を mise.toml から生成し直す

## `format`

- **Usage:** `format`

API の Python のファイルを整形し、import を並べ替える

## `format-web`

- Depends: install-web

- **Usage:** `format-web`

web UI のファイルを整形し、import と CSS のプロパティを並べ替える

## `install-web`

- **Usage:** `install-web`

web UI の依存を web/pnpm-lock.yaml どおりに入れる。web UI のタスクが先に実行する

## `lint`

- **Usage:** `lint`

API の Python の lint と整形 (ruff)、モジュール間の依存の向き (import-linter)、型 (ty) を検査する

## `lint-web`

- Depends: openapi-client

- **Usage:** `lint-web`

web UI の型 (astro check)、lint と整形 (biome) を検査する

## `openapi-client`

- Depends: install-web

- **Usage:** `openapi-client`

API の OpenAPI から、web UI が API を呼ぶ関数と型 (web/src/api/generated.ts) を orval で生成する。web UI の検査・build・開発サーバーが先に実行する

## `pre-commit`

- **Usage:** `pre-commit`

全ファイルに pre-commit の hook を実行する (CI の prek job と同じ検査)

## `run-image`

- Depends: build-image

- **Usage:** `run-image`

Docker イメージを build し、root filesystem を read-only にして capability をすべて外した状態で port 8000 で起動する。接続先は FIRE_TV_HOST で、ALLOWED_HOSTS を設定していれば渡す。token は Docker の volume fire-tv-api-data に残る

## `test`

- **Usage:** `test`

API のテストを並列に実行し、coverage を表示する。実機には接続しない
<!-- /mise-tasks -->
<!-- dprint-ignore-end -->
