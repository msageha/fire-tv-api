# CLAUDE.md

Fire TV を LAN から操作する REST サーバー (FastAPI + pydantic、Python 3.14、uv) と、ブラウザで使う Web UI (`web/`)。スマートフォンの Fire TV アプリと同じ操作用 API (HTTPS、port 8080) を使い、DIAL (port 8009) でそのサービスの起動と、YouTube の動画・Netflix の作品を開く操作を行う。
使い方と endpoint は README.md、コードの構成・ツール・CI・依存の更新・リポジトリ設定は docs/development.md、Fire TV との通信の詳細と実機で確かめた範囲は docs/protocol.md を参照する。
API サーバーの Python のプロジェクト (`pyproject.toml`・`uv.lock`・`.python-version`・`src/`・`tests/`) は `api/` の下にある。以下でこれらと `.venv` を指すパスは `api/` からの相対パス。
Web UI (Astro + React、pnpm) は build した静的ファイルを API サーバーが `/static/` で配信する (`/` は `/static/` へ redirect する)。`/docs` の Swagger UI も、CDN からではなく、web の build が `static/swagger-ui/` に置く `swagger-ui-dist` のファイルを読む。
Python を扱う mise task (`dev`・`test`・`lint`・`format`・`clean`) は mise が `api/` を作業ディレクトリにして実行する。以下のコマンドはリポジトリのルートから実行する。

## セットアップと検証

- `mise trust` (新しい clone で 1 回) と `mise install`: ツールのインストール、`uv sync --locked --project api` (`.venv` の作成)、`pnpm --dir web install --frozen-lockfile` (`web/node_modules`)、git hooks (pre-commit / commit-msg / pre-push) の登録 (CI では行わない)。`.pre-commit-config.yaml` を変えたら `mise exec -- prek install` で hook を登録し直す。
- `mise run lint`: ファイルを書き換えない検査 (ruff check / ruff format --check / lint-imports / ty check)。1 つが失敗しても全部を回してから失敗を返す。
- `mise run format`: `api/` 全体の import の並べ替えと ruff format (ファイルを書き換える)。
- `mise run lint-web` / `mise run format-web`: Web UI の型検査 (astro check)・lint と整形の検査 (biome。info の診断も失敗にする) / 整形。`lint-web` (と `build-web`・`dev-web`) は先に `mise run openapi-client` で API の OpenAPI から API を呼ぶ関数と型 (`web/src/api/generated.ts`。追跡しない) を orval で生成し直すので、API の要求・応答の変更で Web UI が合わなくなると失敗する。
- `mise run build-web`: Web UI を build して `src/api/static/` (`.gitkeep` 以外は追跡しない) に置く。`mise run dev-web` は `/api` を `mise run dev` の API サーバーへ転送する開発サーバー。
- `mise run test`: coverage 付き pytest (xdist で並列。CI の `verify` job と pre-push hook も実行する)。テストは機能ごとの e2e で、worker ごとに `uvicorn main:app --app-dir src` を subprocess で起動し、loopback の fake の Fire TV (`tests/harness.py`) につなぐ。実機には触れない。入力の全域で成り立つ契約は Hypothesis の property で書き、src の内部を直接 import・patch しない。
- `mise run pre-commit`: commit 時の hook (dprint・arbitre・zizmor・hadolint・typos・ruff の整形・lint・gitleaks 等) を全追跡ファイルに実行する (CI の `prek` job と同じ検査。commit-msg の commitlint と、zizmor・arbitre の online の検査は含まない)。整形の hook はファイルを書き換える。
- `mise run check-image`: Docker イメージを `fire-tv-api:latest` として build し、read-only・capability なしで起動して、`/api/health` と Web UI (HTML と、それが読む JS・CSS と、JS が `"./<name>.js"` で import するファイル) の応答、埋め込みの禁止とキャッシュのヘッダ、知らないホスト名の `Host` に 400 を返すことを確かめる (CI の `image` job が amd64 / arm64 で同じ task を実行する)。image の build の入力 (`Dockerfile`・`.dockerignore`・`mise.toml`・`mise.lock`・`api/` の依存とソース・`web/`) か、この task を変えたら実行する。Docker を使えない環境では、その変更を含む commit で走った PR の `image` job の結果で確かめ、無ければ未検証と報告する。ランナーは distroless で shell が無いので、中は `docker run --rm --entrypoint python fire-tv-api:latest -c '<code>'` で調べる。
- zizmor・arbitre の online の検査 (impostor-commit 等) は CI の `actions-lint` job が token 付きで行い、hook は offline の検査だけを行う。`.github/` を変えたら、`ZIZMOR_GITHUB_TOKEN=$(gh auth token) mise exec zizmor -- zizmor --persona auditor --strict-collection .` と `GITHUB_TOKEN=$(gh auth token) mise exec arbitre shellcheck -- arbitre --strict-exit --online=strict` で CI と同じ範囲を確かめる。
- `mise run docs`: `mise.toml` の tasks を変更したあと README のタスク一覧を同期する。
- git hook: commit 時は整形の hook と lint が、push 時は `mise run test` が走る (対象のファイルが変わったときだけ)。main を checkout しているときの commit は `no-commit-to-branch` hook が止める。commit 時の hook がファイルを書き換えると、その commit は失敗する。書き換えた差分を見直し、stage し直してから commit し直す。

## 規約

- commit message は Conventional Commits (`type(scope): subject`)。commit-msg hook の commitlint (prek が `language: node` の隔離環境に入れ、規則は `.config/commitlint.config.mjs`) が検査し、CI の `pr-title / pr-title` が PR タイトルを同じ規則で検査する。
- python は ruff (format / lint)・ty・import-linter、Web UI (ts / tsx / astro / css) は biome と astro check、json / yaml / markdown / toml / Dockerfile は dprint で検査・整形する。手で整えず、`mise run format` (python)・`mise run format-web` (Web UI)・`mise run pre-commit` (全種類) に任せる。
- lint の指摘は原因を直し、設定 (規則・severity・hook の option) を緩めて通さない。直せない誤検知だけを、理由を添えて最小の範囲で除外する。
  - python: 該当行に `# noqa: <code>`・`# ty: ignore[<rule>]` (`# type: ignore` は無効)。ruff の診断に出るのは規則の名前だけなので、code は `mise exec uv -- uv run --locked --project api ruff rule <name>` で調べる。ruff の同じ規則を同じ理由でファイルの何か所も外すなら、`pyproject.toml` の `per-file-ignores`。
  - biome: 該当行の前に `biome-ignore lint/<group>/<rule>: <理由>` のコメント。`web/` 全体に当てはまる理由なら `web/biome.jsonc` で規則を外す。
  - hadolint: `.hadolint.yaml` の `ignored` (Dockerfile 内の `# hadolint ignore=` は無効)。Dockerfile の `LABEL` を足すときは `.hadolint.yaml` の `label-schema` にも足す。
  - typos: `typos.toml`。
  - arbitre・zizmor: 指摘は workflow を直して解消し、直せない誤検知だけを理由を添えた ignore コメントか `.github/arbitre.yaml` で除外する。
- `src/` の下は `api` (FastAPI 層)・`firetv` (Fire TV との通信)・`main.py`・`settings.py` をトップレベルの名前で import する (`src.` は付けない)。層の依存は `pyproject.toml` の `[tool.importlinter]` が検査する (`main.py`・`settings.py` 自身の import は対象外)。`api` → `firetv` の向きにだけ依存し、`api`・`firetv` は `main`・`settings`・`pydantic_settings` を import しない。fastapi・starlette を直接 import できるのは `api`、httpx は `firetv.dial` と `firetv.remote` だけ。`api`・`firetv` の中の層は契約の `layers` を見る。直下にモジュールを足したら、`exhaustive = true` の契約の `layers` にも足す (足さないと lint-imports が失敗する)。
- `.gitignore` はホワイトリスト方式。新しいファイルを追跡するときは対応する `!` の行を追記する。
- ツールは `mise.toml` に exact version で pin し、変更したら `mise lock` で `mise.lock` を追従させる。`Dockerfile` は node・pnpm・uv を `mise.lock` から入れるので、版は `mise.toml` だけで決まる。Python の依存は `pyproject.toml` と `uv.lock` で固定し、`uv run --locked` で実行する。Python 本体の minor は `.python-version` で固定し、Renovate の対象外。
- Web UI の依存は `web/package.json` と `web/pnpm-lock.yaml` で固定し、`web/pnpm-workspace.yaml` の `minimumReleaseAge` で公開から 7 日未満の版を入れない。
- ペアリングで受け取る token は secret。ログ・例外メッセージ・API の応答に出さない。保存先は `TOKEN_FILE` だけ。
- workflow の `uses:` は commit SHA で固定し、バージョンをコメントで併記する。
- コメント・ドキュメントは日本語で書き、技術用語・識別子は原語のまま使う。例外メッセージ・ログは英語。

## 設計上の制約

- 認証は無く、LAN 内からの利用を前提にする。その代わり `main.py` の middleware が、別の origin からの状態を変える要求 (CSRF) を 403 で、`Host` が IP アドレス・`localhost`・`ALLOWED_HOSTS` のどれでもない要求 (DNS rebinding) を 400 で断る。状態を変える endpoint は POST にする。GET が Fire TV に及ぼしてよいのは、操作用 API のサービスの起動だけ。
- `firetv/` は FastAPI 非依存のまま保つ。例外から HTTP status への変換は `main.py` の exception handler で行う。
- Fire TV への操作は `RemoteClient` の中で 1 つずつ処理する。直列化と token の反映はプロセスの中でしか効かないので、uvicorn の worker は 1 つにする。
- 接続できた後に失敗した要求は送り直さない (ボタンの二重押しになる)。送り直すのは、接続を確立できず (拒否・時間切れ)、届いていないときだけ。
- 1 つの操作は 25 秒で打ち切る。Web UI は 30 秒で要求を打ち切るので、これより長くするなら `web/src/api/client.ts` も合わせる。
- Web UI は、開いただけでは操作用 API のサービスを起動させない (読むのは `/api/device` と `/api/pairing` だけ)。
- 実機の状態を変える操作 (PIN の表示・ボタン・アプリの起動・リンクを開く・文字入力) は、指示があるときだけ送る。動作は、fake の Fire TV (`tests/harness.py`) につないで確かめる。
