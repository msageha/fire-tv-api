from enum import StrEnum

from pydantic import BaseModel, Field


class RemoteKey(StrEnum):
    """
    リモコンのボタン。

    ``play_pause`` は再生と一時停止の切り替え、``power`` はテレビの電源の切り替え (HDMI-CEC)。
    浅いスリープの Fire TV は、どのボタンにも成功を返すが、``wakeup`` と ``home`` でだけ復帰する。
    音量・ミュート・``power`` は、機種とテレビによって効かない。
    """

    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    SELECT = "select"
    BACK = "back"
    HOME = "home"
    MENU = "menu"
    REWIND = "rewind"
    PLAY_PAUSE = "play_pause"
    FAST_FORWARD = "fast_forward"
    WAKEUP = "wakeup"
    SLEEP = "sleep"
    POWER = "power"
    VOLUME_UP = "volume_up"
    VOLUME_DOWN = "volume_down"
    MUTE = "mute"


class DeviceDescription(BaseModel):
    """接続先と、その Fire TV が LAN に公開している自己紹介。ペアリングなしで読める。"""

    host: str = Field(
        description="接続先の IP アドレスかホスト名 (`FIRE_TV_HOST`)",
        examples=["192.168.1.20"],
    )
    friendly_name: str = Field(
        description="Fire TV に付けた名前", examples=["リビングの Fire TV"]
    )
    model_name: str = Field(description="機種の識別子", examples=["AFTSSS"])
    udn: str = Field(
        description="Unique Device Name (機体ごとに異なる)",
        examples=["uuid:00000000-0000-0000-0000-000000000000"],
    )


class SystemStatus(BaseModel):
    os_version: str = Field(
        validation_alias="osVersion", description="OS のビルドの番号"
    )
    platform_type: str = Field(
        validation_alias="platformType",
        description="OS の系統",
        examples=["android"],
    )
    service_version: str = Field(
        validation_alias="turnstileVersion",
        description="Fire TV で動く、リモコンアプリ用サービスの版",
    )


class App(BaseModel):
    app_id: str = Field(
        validation_alias="appId",
        description="アプリの ID。起動するときに渡す",
        examples=["com.netflix.ninja"],
    )
    name: str = Field(description="アプリの名前", examples=["Netflix"])
    icon_url: str | None = Field(
        default=None,
        validation_alias="tvIconArt",
        description="アプリの画像の URL (Amazon のサーバー)",
    )
    installed: bool = Field(
        default=True,
        validation_alias="isInstalled",
        exclude=True,
        description="Fire TV はインストールしていないアプリも返す",
    )
