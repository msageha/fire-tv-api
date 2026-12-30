"""FastAPI アプリ。Fire TV のクライアントの生成と破棄、別のサイトのページからの操作の拒否、firetv の例外から HTTP status への変換、web UI の配信を行う。"""

import ipaddress
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from api import WebFiles, router
from api.schemas import Conflict
from firetv.dial import DialClient
from firetv.errors import (
    FireTvConnectionError,
    FireTvError,
    FireTvKeyboardClosedError,
    FireTvNotPairedError,
    FireTvPinRejectedError,
    FireTvUnsupportedLinkError,
)
from firetv.remote import RemoteClient
from firetv.token_store import TokenStore
from settings import settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    token_store = TokenStore(settings.token_file)
    async with httpx.AsyncClient(
        # Fire TV の証明書は自己署名で、照合できる発行元が無い。
        verify=False,  # noqa: S501
        # LAN の機器への接続を、環境変数の proxy に送らない。
        trust_env=False,
        # 操作用 API は、つないでから約 5 秒のうちに要求が届かない接続を切るので、それより長く接続を待っても使えない。
        timeout=httpx.Timeout(10, connect=5),
        # 操作用 API は、使っていない接続も約 5 秒で切る。切れる瞬間に送ると、届いたか分からない失敗になるので、早めに捨てる。
        limits=httpx.Limits(keepalive_expiry=2),
    ) as http:
        app.state.dial = DialClient(http=http, host=settings.fire_tv_host)
        app.state.remote = RemoteClient(
            http=http,
            host=settings.fire_tv_host,
            dial=app.state.dial,
            token_store=token_store,
        )
        yield


app = FastAPI(
    title="Fire TV API",
    version="0.1.0",
    description="Fire TV を LAN から操作する API。スマートフォンの Fire TV アプリと同じ、機器の操作用 API を使う。",
    lifespan=lifespan,
    # 既定の /docs と /redoc は、版も中身も固定しない CDN の script を API と同じ origin で動かすので使わない。
    # /docs は下の swagger_ui が返し、web UI のビルドに含めた Swagger UI を読む。
    docs_url=None,
    redoc_url=None,
)
app.include_router(router)


_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@app.middleware("http")
async def reject_cross_origin_writes(  # noqa: PLR0917 - Starlette が位置引数で呼ぶ
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # 本文の無い POST (/api/pairing/start) は CORS の preflight を経ないので、ブラウザは別のサイトのページからも送り、
    # 認証が無いのでそれだけで Fire TV を操作できる (CSRF)。ブラウザは GET・HEAD 以外の要求に Origin を付けるので、
    # 要求先 (Host) と違う origin からの状態を変える要求を拒む。Sec-Fetch-Site は平文 HTTP の LAN のアドレスへは付かないので
    # 使わない。curl などのブラウザ以外の client は Origin を付けないので影響しない。
    origin = request.headers.get("origin")
    if (
        request.method not in _SAFE_METHODS
        and origin is not None
        # Origin は scheme://host[:port] だけの形なので、解析せずに host[:port] を取り出して比べる
        # (解析できない値も一致しないものとして拒む)。
        and origin.partition("://")[2] != request.headers.get("host")
    ):
        return JSONResponse(
            {
                "detail": f"requests from origin {origin!r} that change state are not allowed"
            },
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return await call_next(request)


def _is_allowed_host(host: str) -> bool:
    try:
        name = urlsplit(f"//{host}").hostname or ""
    except ValueError:
        return False
    if name == "localhost" or name in settings.allowed_hosts:
        return True
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return False
    return True


@app.middleware("http")
async def reject_unknown_hosts(  # noqa: PLR0917 - Starlette が位置引数で呼ぶ
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # DNS rebinding (攻撃者のドメインをこのサーバーの IP アドレスに向ける) では、攻撃者のページがこのサーバーと同じ origin に
    # なり、ブラウザの同一 origin policy も Origin と Host の照合も効かずに Fire TV を操作できる。このとき Host は攻撃者の
    # ドメインになるので、知らない名前を拒む。IP アドレスで開いたページの origin は攻撃者が作れないので、設定なしで受け付ける。
    # Starlette の TrustedHostMiddleware は、IP アドレスをまとめて許可できないので使わない。
    # request.url は、Host が不正なときに server の IP アドレスで組み立てられるので使わない。
    host = request.headers.get("host", "")
    if not _is_allowed_host(host):
        return JSONResponse(
            {
                "detail": f"host {host!r} is not an IP address, localhost or a name in ALLOWED_HOSTS"
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return await call_next(request)


@app.middleware("http")
async def add_security_headers(  # noqa: PLR0917 - Starlette が位置引数で呼ぶ
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # web UI と /docs の Swagger UI からは Fire TV を操作できるので、別のサイトのページに埋め込ませない (clickjacking の防止)。
    # web UI の <meta> の CSP では frame-ancestors を指定できないので、ヘッダで付ける。
    # nosniff は、応答を Content-Type と違う種類 (JSON を script など) としてブラウザに解釈させない。
    # Starlette は後に登録した middleware を外側で動かすので、最後に登録し、ほかの middleware が返す応答にも付ける。
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    # 既定の応答は各エラーに入力値を付けるが、NaN や孤立した surrogate のように JSON の応答に
    # 書けない値では応答の生成が失敗して 500 になるので除く。
    errors = [
        {key: value for key, value in error.items() if key != "input"}
        for error in exc.errors()
    ]
    return JSONResponse(
        {"detail": jsonable_encoder(errors)},
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    )


@app.exception_handler(FireTvNotPairedError)
async def not_paired(_request: Request, exc: FireTvNotPairedError) -> JSONResponse:
    return _conflict(
        Conflict(
            detail=f"{exc}: pair with POST /api/pairing/start and /api/pairing/verify",
            code="not_paired",
        )
    )


@app.exception_handler(FireTvPinRejectedError)
async def pin_rejected(_request: Request, exc: FireTvPinRejectedError) -> JSONResponse:
    return _conflict(Conflict(detail=str(exc), code="pin_rejected"))


@app.exception_handler(FireTvKeyboardClosedError)
async def keyboard_closed(
    _request: Request, exc: FireTvKeyboardClosedError
) -> JSONResponse:
    return _conflict(Conflict(detail=str(exc), code="keyboard_closed"))


@app.exception_handler(FireTvUnsupportedLinkError)
async def unsupported_link(
    _request: Request, exc: FireTvUnsupportedLinkError
) -> JSONResponse:
    # OpenAPI が 422 に示す、FastAPI の入力の検証の失敗と同じ形で返す。
    return JSONResponse(
        {
            "detail": [
                {"type": "unsupported_link", "loc": ["body", "url"], "msg": str(exc)}
            ]
        },
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    )


def _conflict(content: Conflict) -> JSONResponse:
    return JSONResponse(content.model_dump(), status_code=status.HTTP_409_CONFLICT)


@app.exception_handler(FireTvConnectionError)
async def device_unreachable(
    _request: Request, exc: FireTvConnectionError
) -> JSONResponse:
    return JSONResponse(
        {"detail": str(exc)}, status_code=status.HTTP_504_GATEWAY_TIMEOUT
    )


@app.exception_handler(FireTvError)
async def device_failed(_request: Request, exc: FireTvError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=status.HTTP_502_BAD_GATEWAY)


app.mount("/static", WebFiles())


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse("/static/")


# FastAPI の既定の /docs と同じく HEAD も受ける。
@app.api_route("/docs", methods=["GET", "HEAD"], include_in_schema=False)
async def swagger_ui() -> HTMLResponse:
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title=f"{app.title} - Swagger UI",
        swagger_js_url="/static/swagger-ui/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger-ui/swagger-ui.css",
        swagger_favicon_url="/static/favicon.svg",
    )
