from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Request, status

from api.schemas import (
    Conflict,
    Health,
    KeyRequest,
    LaunchRequest,
    LinkRequest,
    Pairing,
    PinRequest,
    TextRequest,
)
from firetv.dial import DialClient
from firetv.links import parse_link
from firetv.models import App, DeviceDescription, SystemStatus
from firetv.remote import RemoteClient

router = APIRouter(prefix="/api")

# main の exception handler が firetv の例外から変換する status。
_DEVICE_ERRORS: dict[int | str, dict[str, Any]] = {
    502: {"description": "Fire TV がエラーか、解釈できない応答を返した"},
    504: {
        "description": "Fire TV に接続できないか、期限までに終わらない。操作の途中なら、どこまで実行されたかは分からない"
    },
}
_REMOTE_ERRORS: dict[int | str, dict[str, Any]] = {
    409: {
        "model": Conflict,
        "description": "Fire TV かペアリングの今の状態では操作できない。理由は code にある",
    },
    **_DEVICE_ERRORS,
}


def _dial(request: Request) -> DialClient:
    # app.state は型を持たないので、main の lifespan が置いた型をここで宣言する。
    return cast("DialClient", request.app.state.dial)


def _remote(request: Request) -> RemoteClient:
    return cast("RemoteClient", request.app.state.remote)


Dial = Annotated[DialClient, Depends(_dial)]
Remote = Annotated[RemoteClient, Depends(_remote)]


@router.get("/health", tags=["system"])
async def health() -> Health:
    """Fire TV に触れずに、サーバーが応答できることを返す。"""
    return Health(status="ok")


@router.get("/device", tags=["device"], responses=_DEVICE_ERRORS)
async def get_device(dial: Dial) -> DeviceDescription:
    """つないでいる Fire TV の接続先・名前・機種・機体の ID を返す。ペアリングは要らず、読んでもテレビの画面は変わらない。"""
    return await dial.description()


@router.get("/status", tags=["device"], responses=_REMOTE_ERRORS)
async def get_status(remote: Remote) -> SystemStatus:
    """OS とリモコンアプリ用サービスの版を返す。返れば、ペアリングは有効。"""
    return await remote.status()


@router.get("/pairing", tags=["pairing"])
async def get_pairing(remote: Remote) -> Pairing:
    """ペアリングの有無を、Fire TV に触れずに返す。"""
    return Pairing(paired=remote.paired)


@router.post(
    "/pairing/start",
    tags=["pairing"],
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_DEVICE_ERRORS,
)
async def start_pairing(remote: Remote) -> None:
    """ペアリングの PIN をテレビに出す。"""
    await remote.show_pin()


@router.post(
    "/pairing/verify",
    tags=["pairing"],
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_REMOTE_ERRORS,
)
async def verify_pairing(*, body: PinRequest, remote: Remote) -> None:
    """テレビに出た PIN でペアリングを終え、token をサーバーに保存する。前の token は置き換わる。"""
    await remote.pair(body.pin)


@router.post(
    "/key",
    tags=["remote"],
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_REMOTE_ERRORS,
)
async def press_key(*, body: KeyRequest, remote: Remote) -> None:
    """リモコンのボタンを押す。"""
    await remote.press(body.button, repeat=body.repeat)


@router.post(
    "/keyboard",
    tags=["remote"],
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_REMOTE_ERRORS,
)
async def type_text(*, body: TextRequest, remote: Remote) -> None:
    """テレビで開いている入力欄に文字を入れる。独自のキーボードを使うアプリの入力欄には入れられない。"""
    await remote.type_text(body.text)


@router.get("/apps", tags=["apps"], responses=_REMOTE_ERRORS)
async def list_apps(remote: Remote) -> list[App]:
    """インストール済みのアプリを、Fire TV が返す順に返す。"""
    return await remote.apps()


@router.post(
    "/apps/launch",
    tags=["apps"],
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_REMOTE_ERRORS,
)
async def launch_app(*, body: LaunchRequest, remote: Remote) -> None:
    """アプリを起動する。スリープ中なら復帰させてから起動する。インストールしていないアプリなら、テレビにインストールの画面が出る。"""
    await remote.launch_app(body.app_id)


@router.post(
    "/links/open",
    tags=["apps"],
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_REMOTE_ERRORS,
)
async def open_link(*, body: LinkRequest, remote: Remote) -> None:
    """YouTube の動画か Netflix の作品を、そのアプリで開く。スリープ中なら復帰させてから開く。ほかの URL は 422 になる。"""
    await remote.open_link(parse_link(body.url))
