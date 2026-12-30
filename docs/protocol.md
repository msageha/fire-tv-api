# プロトコルの詳細

Fire TV を LAN から操作する経路は次のとおりで、このサーバーは ADB のほかを使います。

| ポート           | 用途                                                      | 認証                 |
| ---------------- | --------------------------------------------------------- | -------------------- |
| TCP 60000        | 機種の照会 (`GET /dd.xml`)                                | なし                 |
| TCP 8009         | DIAL。操作用 API のサービスの起動と、動画や作品を開く操作 | なし                 |
| TCP 8080 (HTTPS) | 操作用 API。スマートフォンの Fire TV アプリが使う         | PIN で受け取る token |
| TCP 5555         | ADB。開発者向けオプションで有効にしたときだけ開く         | テレビの画面での承認 |

操作用 API は Amazon が仕様を公開していません。以下は、次の公開の実装と調査に基づきます。

- [grimreaper-byte/reelhouse-home-assistant](https://github.com/grimreaper-byte/reelhouse-home-assistant) (Fire OS 6 と Vega OS の実機で確認したもの)
- [hms-homelab/hms-firetv](https://github.com/hms-homelab/hms-firetv)
- [zane-programs/reversing-with-claude-code](https://github.com/zane-programs/reversing-with-claude-code/blob/master/fire-tv/PROTOCOL.md) と [zane-programs/C4-FireTV-RE](https://github.com/zane-programs/C4-FireTV-RE)

## 動作の確認状況

2026 年 12 月に、次の 2 台の実機 (どちらも OS のビルドは `0036609377412`、サービスの版は `0.1.147068`) で確かめた範囲です。

| 対象                                                                        | Fire TV Stick 第 3 世代 (`AFTSSS`)     | Fire TV Stick Lite (`AFTSS`) |
| --------------------------------------------------------------------------- | -------------------------------------- | ---------------------------- |
| 機種の照会、サービスの起動、ペアリング                                      | 動く                                   | 動く                         |
| OS とサービスの版、アプリの一覧                                             | 動く                                   | 動く                         |
| ホーム・戻る・上下左右                                                      | 動く                                   | 成功の応答だけを確認         |
| アプリの起動 (画面が点いているとき)                                         | 動く                                   | 成功の応答だけを確認         |
| Prime Video の起動、未インストールのアプリの起動 (インストールの画面が開く) | 動く                                   | 未確認                       |
| YouTube の動画、Netflix の作品                                              | 動く                                   | 未確認                       |
| 文字入力 (ホームの検索)                                                     | 動く                                   | 未確認                       |
| 音量・消音                                                                  | 動く                                   | 未確認                       |
| スリープと復帰、スリープした直後のアプリの起動                              | 動く                                   | 未確認                       |
| テレビの電源                                                                | 成功を返すが、つないだテレビは切れない | 未確認                       |
| 決定・再生・早送り・早戻し・メニュー                                        | 未確認                                 | 未確認                       |
| 深いスリープ                                                                | 未確認                                 | 未確認                       |

「成功の応答だけを確認」は、画面が動いたかを見ていないものです。

## サービスの起動

操作用 API の port 8080 は、サービスが起動するまで接続を拒否します。DIAL でサービスを起動させると、数秒後に開きます。

```mermaid
sequenceDiagram
    participant A as このサーバー
    participant D as Fire TV (DIAL 8009)
    participant R as Fire TV (操作用 API 8080)
    A ->> R: 操作の要求
    R --x A: 接続拒否
    A ->> D: POST /apps/FireTVRemote (本文なし)
    D ->> A: 201
    loop port が開くまで
        A ->> R: 同じ要求
    end
    R ->> A: 200
```

接続できた後に応答が途切れたときは、操作が実行されたか分からないので、送り直しません。

## 動画と作品を開く

操作用 API には、アプリに開かせる動画や作品を渡す方法が見つかっていません。DIAL の `POST /apps/<名前>` は、本文をアプリに渡すので、それを使います。

| アプリ  | 要求                                                                                     | `<ID>` を読み取る URL                                                |
| ------- | ---------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| YouTube | `POST /apps/YouTube` `v=<ID>`。`Origin: https://www.youtube.com` を付けないと 403 になる | `youtube.com/watch?v=`・`/shorts/`・`/live/`、`youtu.be/`            |
| Netflix | `POST /apps/Netflix` `m=https://www.netflix.com/title/<ID>&source_type=4`                | `netflix.com/title/`・`/watch/`、`/browse?jbv=` (国や言語の付く形も) |

- 本文を受け取れるのは、DIAL に名前を登録しているアプリだけです。`GET /apps/<名前>` が 404 なら登録されていません。Prime Video と ABEMA は登録されていません。
- Silk (`com.amazon.cloud9`) は登録されていますが、本文に URL を渡しても開きません (`https://…` と `url=https://…` で確認)。
- DIAL は起動を受け付けると 201 を返します。開けたかは、応答からは分かりません。

## 操作用 API

どの要求にも、固定の `X-Api-Key: 0987654321` と `Content-Type: application/json; charset=utf-8` を付けます (charset が無いと早送り・早戻しが 400 になる)。ペアリング以外の要求には、token を `X-Client-Token` に付けます。token が無効なら 401 か 403、知らないボタンや引数の誤りは 400 です。

| 要求                                                                                                       | 内容                                                                                              |
| ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `POST /v1/FireTV/pin/display` `{"friendlyName": "<名前>"}`                                                 | PIN をテレビに出す                                                                                |
| `POST /v1/FireTV/pin/verify` `{"pin": "<PIN>"}`                                                            | 応答の `description` が token。空文字なら PIN の誤り、`OK` なら token がまだ発行されていない      |
| `POST /v1/FireTV?action=<ボタン>`                                                                          | ボタンを押す                                                                                      |
| `POST /v1/media?action=play`                                                                               | 再生と一時停止の切り替え                                                                          |
| `POST /v1/media?action=scan` `{"direction": "forward" か "back", "durationInSeconds": "10", "speed": "1"}` | 早送り・早戻し                                                                                    |
| `GET /v1/FireTV/appsV2`                                                                                    | アプリの一覧 (`appId`・`name`・`isInstalled`・`tvIconArt`)                                        |
| `POST /v1/FireTV/app/<appId>`                                                                              | アプリの起動                                                                                      |
| `GET /v1/FireTV/properties`                                                                                | `status` の項目に加えて、シリアル番号 (`dsn`)、内部の識別子、対応する機能。このサーバーは使わない |
| `GET /v1/FireTV`                                                                                           | テレビの電源と音量を操作できるかの見込み。音量の値は無い。このサーバーは使わない                  |
| `GET /v1/FireTV/keyboard`                                                                                  | 入力欄の状態。`state` が `visible` (空の欄) か `text` (文字のある欄) なら開いている               |
| `POST /v1/FireTV/keyboard` `{"text": "<文字列>"}`                                                          | 入力欄に文字を入れる                                                                              |
| `GET /v1/FireTV/status`                                                                                    | `osVersion`・`platformType`・`turnstileVersion` (サービスの版)                                    |

### 応答だけでは分からないこと

- 深いスリープに入った Fire TV は、8009 番も閉じて応答しなくなります。このサーバーからは復帰させられず、操作は 504 になります。
- 浅いスリープの間は、どのボタンにも成功を返しますが、`wakeup` と `home` でしか復帰しません。アプリの起動も成功を返すだけで起動しないので、このサーバーは先に `wakeup` を送り、1.5 秒待ってから起動します。
- アプリの起動は、インストールしていないアプリでも、知らない `appId` でも成功を返します。`appsV2` に `isInstalled` が false で載っているアプリなら、インストールの画面が開きます。
- Prime Video は `appsV2` に載りませんが、`com.amazon.avod` で起動します。
- 入力欄が閉じていても `POST /v1/FireTV/keyboard` は成功を返すので、先に状態を確かめます。独自のキーボードを使うアプリの入力欄は、開いていても `state` が閉じたままになります。
- `power` (テレビの電源の切り替え) と音量・消音は HDMI-CEC でテレビに送られ、テレビと機種によっては効きません。

### 接続

一度に多くつなぐと応答しなくなる機種があるので、要求は 1 つずつ送ります。操作用 API は、要求が約 5 秒届かない接続を切ります。切れる瞬間に送った要求は届いたか分からなくなるので、このサーバーは 2 秒使わなかった接続を捨て、つなぎ直します。
