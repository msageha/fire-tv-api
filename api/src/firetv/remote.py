"""
スマホの Fire TV アプリが使う操作用 API (HTTPS、port 8080) のクライアント。

Amazon が公開していない API で、形式と確かめた範囲は docs/protocol.md にある。
"""

import asyncio
import json
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from firetv.dial import DialClient
from firetv.errors import (
    FireTvConnectionError,
    FireTvError,
    FireTvKeyboardClosedError,
    FireTvNotPairedError,
    FireTvPinRejectedError,
)
from firetv.links import AppLink
from firetv.models import App, RemoteKey, SystemStatus
from firetv.token_store import TokenStore, is_token

_PORT = 8080
# リモコンアプリを示す固定の値で、どの Fire TV でも同じ。secret は、ペアリングで受け取る token だけ。
_API_KEY = "0987654321"
# PIN と一緒にテレビに出る、ペアリングを求めた側の名前。
_FRIENDLY_NAME = "fire-tv-api"

# 順番待ち・サービスの起動・要求の繰り返しを含む、1 つの操作の上限。web UI (web/src/api/client.ts) が要求を打ち切る
# 30 秒より短くし、打ち切られた後に操作が続かないようにする。
_OPERATION_TIMEOUT_SECONDS = 25
_SERVICE_START_TIMEOUT_SECONDS = 20
_SERVICE_POLL_SECONDS = 0.3
_TOKEN_POLL_SECONDS = 1.0
# 復帰した直後に起動したアプリは、後から出るホーム画面に隠れるので、間を空ける。
_WAKE_SECONDS = 1.5

_KEY_ACTIONS: dict[RemoteKey, str] = {
    RemoteKey.UP: "dpad_up",
    RemoteKey.DOWN: "dpad_down",
    RemoteKey.LEFT: "dpad_left",
    RemoteKey.RIGHT: "dpad_right",
    RemoteKey.SELECT: "select",
    RemoteKey.BACK: "back",
    RemoteKey.HOME: "home",
    RemoteKey.MENU: "menu",
    RemoteKey.WAKEUP: "wakeup",
    RemoteKey.SLEEP: "sleep",
    RemoteKey.POWER: "power",
    RemoteKey.VOLUME_UP: "volume_up",
    RemoteKey.VOLUME_DOWN: "volume_down",
    RemoteKey.MUTE: "mute",
}
_SCAN_DIRECTIONS: dict[RemoteKey, str] = {
    RemoteKey.REWIND: "back",
    RemoteKey.FAST_FORWARD: "forward",
}


class RemoteClient:
    """
    操作用 API のクライアント。

    ボタンの順序を保つため、操作は 1 つずつ処理する。サービスが起動していなければ、起動させてから送る。
    ``http`` は、機器の自己署名の証明書を受け付け、待ち時間の上限を持つものを渡す。
    """

    def __init__(
        self,
        *,
        http: httpx.AsyncClient,
        host: str,
        dial: DialClient,
        token_store: TokenStore,
    ) -> None:
        self._http = http
        self._host = host
        self._dial = dial
        self._token_store = token_store
        self._token = token_store.load()
        self._lock = asyncio.Lock()

    @property
    def paired(self) -> bool:
        """token を持っているか。Fire TV がその token を今も受け付けるかは、操作してみるまで分からない。"""
        return self._token is not None

    async def show_pin(self) -> None:
        """ペアリングの PIN をテレビに出す。"""
        async with self._operation():
            await self._send(
                "POST",
                path="/v1/FireTV/pin/display",
                body={"friendlyName": _FRIENDLY_NAME},
                token=None,
            )

    async def pair(self, pin: str) -> None:
        """テレビに出た PIN を渡し、受け取った token を保存する。"""
        async with self._operation():
            while True:
                response = await self._send(
                    "POST", path="/v1/FireTV/pin/verify", body={"pin": pin}, token=None
                )
                match _json(response):
                    case {"description": ""}:
                        raise FireTvPinRejectedError("the Fire TV rejected the PIN")
                    case {"description": "OK"}:
                        # PIN は受け付けられたが、token がまだ発行されていない。
                        await asyncio.sleep(_TOKEN_POLL_SECONDS)
                    case {"description": str(token)} if is_token(token):
                        self._token_store.save(token)
                        self._token = token
                        return
                    case _:
                        raise FireTvError("the reply to the PIN has no token")

    async def press(self, key: RemoteKey, *, repeat: int = 1) -> None:
        async with self._operation():
            for _ in range(repeat):
                await self._press(key)

    async def type_text(self, text: str) -> None:
        """テレビで開いている入力欄の文字を ``text`` にする。"""
        async with self._operation():
            response = await self._command("GET", path="/v1/FireTV/keyboard")
            # 入力欄が閉じていても POST は成功を返すので、先に確かめる。visible は空の欄、text は文字のある欄。
            match _json(response):
                case {"state": "visible" | "text"}:
                    pass
                case _:
                    raise FireTvKeyboardClosedError(
                        "no text field is open on the Fire TV"
                    )
            await self._command("POST", path="/v1/FireTV/keyboard", body={"text": text})

    async def status(self) -> SystemStatus:
        async with self._operation():
            response = await self._command("GET", path="/v1/FireTV/status")
        return _parse(TypeAdapter(SystemStatus), reply=_json(response))

    async def apps(self) -> list[App]:
        """インストール済みのアプリを、Fire TV が返す順に返す。"""
        async with self._operation():
            response = await self._command("GET", path="/v1/FireTV/appsV2")
        apps = _parse(TypeAdapter(list[App]), reply=_json(response))
        return [app for app in apps if app.installed]

    async def launch_app(self, app_id: str) -> None:
        """
        アプリを起動する。

        インストールしていないアプリなら、Fire TV がインストールの画面を開く。Fire TV は、知らない ID にも成功を返す。
        """
        async with self._operation():
            await self._wake()
            await self._command("POST", path=f"/v1/FireTV/app/{app_id}")

    async def open_link(self, link: AppLink) -> None:
        """動画や作品を、そのアプリで開く。"""
        async with self._operation():
            await self._wake()
            await self._dial.open_link(link)

    @asynccontextmanager
    async def _operation(self) -> AsyncGenerator[None]:
        """ほかの操作を割り込ませずに、期限までに終える範囲。"""
        try:
            async with asyncio.timeout(_OPERATION_TIMEOUT_SECONDS), self._lock:
                yield
        except TimeoutError as err:
            raise FireTvConnectionError(
                f"the Fire TV did not finish the operation within {_OPERATION_TIMEOUT_SECONDS} seconds"
            ) from err

    async def _wake(self) -> None:
        """スリープ中の Fire TV は、アプリを起動せずに成功を返すので、起動の前に復帰させる。"""
        await self._press(RemoteKey.WAKEUP)
        await asyncio.sleep(_WAKE_SECONDS)

    async def _press(self, key: RemoteKey) -> None:
        if key is RemoteKey.PLAY_PAUSE:
            await self._command("POST", path="/v1/media?action=play")
        elif key in _SCAN_DIRECTIONS:
            await self._command(
                "POST",
                path="/v1/media?action=scan",
                body={
                    "direction": _SCAN_DIRECTIONS[key],
                    "durationInSeconds": "10",
                    "speed": "1",
                },
            )
        else:
            await self._command("POST", path=f"/v1/FireTV?action={_KEY_ACTIONS[key]}")

    async def _command(
        self, method: str, *, path: str, body: dict[str, str] | None = None
    ) -> httpx.Response:
        """ペアリングが要る要求を送り、成功の応答を返す。"""
        if self._token is None:
            raise FireTvNotPairedError("not paired with the Fire TV")
        return await self._send(method, path=path, body=body, token=self._token)

    async def _send(
        self,
        method: str,
        *,
        path: str,
        body: dict[str, str] | None,
        token: str | None,
    ) -> httpx.Response:
        """サービスが起動していなければ起動させてから要求を送り、成功の応答を返す。"""
        # charset を付けないと、早送り・巻き戻しが拒否される。
        headers = {
            "X-Api-Key": _API_KEY,
            "Content-Type": "application/json; charset=utf-8",
        }
        if token is not None:
            headers["X-Client-Token"] = token
        request = self._http.build_request(
            method,
            f"https://{self._host}:{_PORT}{path}",
            headers=headers,
            content=None if body is None else json.dumps(body).encode(),
        )
        try:
            response = await self._send_after_start(request)
        except httpx.HTTPError as err:
            raise FireTvConnectionError(
                f"no reply from the Fire TV to {method} {path}: {err!r}"
            ) from err
        if token is not None and response.status_code in (
            httpx.codes.UNAUTHORIZED,
            httpx.codes.FORBIDDEN,
        ):
            raise FireTvNotPairedError("the Fire TV did not accept the token")
        if not response.is_success:
            raise FireTvError(
                f"the Fire TV rejected {method} {path} with HTTP {response.status_code}"
            )
        return response

    async def _send_after_start(self, request: httpx.Request) -> httpx.Response:
        try:
            return await self._http.send(request)
        except httpx.ConnectError, httpx.ConnectTimeout:
            # サービスが止まっている間は port が閉じている。接続できていないので、送り直しても操作は重複しない。
            await self._dial.start_remote_service()
        deadline = time.monotonic() + _SERVICE_START_TIMEOUT_SECONDS
        while True:
            await asyncio.sleep(_SERVICE_POLL_SECONDS)
            try:
                return await self._http.send(request)
            except httpx.ConnectError, httpx.ConnectTimeout:
                # TLS の失敗もここに来るので、期限が来たら最後の失敗を伝える。
                if time.monotonic() > deadline:
                    raise


def _json(response: httpx.Response) -> object:
    try:
        return response.json()
    except ValueError as err:
        raise FireTvError(
            f"the reply to {response.request.method} {response.request.url.path} is not JSON"
        ) from err


def _parse[T: BaseModel | list[Any]](adapter: TypeAdapter[T], *, reply: object) -> T:
    try:
        return adapter.validate_python(reply)
    except ValidationError as err:
        raise FireTvError(f"unexpected value in the Fire TV reply: {err}") from err
