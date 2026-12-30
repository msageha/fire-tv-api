from typing import Literal

from pydantic import BaseModel, Field

from firetv.models import RemoteKey


class Health(BaseModel):
    status: Literal["ok"] = Field(description="常に ok")


class Pairing(BaseModel):
    paired: bool = Field(
        description="ペアリングで受け取った token を保存しているか。Fire TV 側で登録を消していても true になる"
    )


class Conflict(BaseModel):
    detail: str = Field(description="理由の説明")
    code: Literal["not_paired", "pin_rejected", "keyboard_closed"] = Field(
        description=(
            "not_paired: ペアリングしていないか、Fire TV が保存した token を受け付けない。"
            "pin_rejected: Fire TV が PIN を受け付けない (新しい PIN を出してやり直す)。"
            "keyboard_closed: テレビで入力欄が開いていない"
        )
    )


class PinRequest(BaseModel):
    pin: str = Field(
        pattern=r"^[0-9]{4}$", description="テレビに出た 4 桁の PIN", examples=["1234"]
    )


class KeyRequest(BaseModel):
    button: RemoteKey
    repeat: int = Field(default=1, ge=1, le=50, description="押す回数")


class TextRequest(BaseModel):
    text: str = Field(
        max_length=1000, description="入力欄に入れる文字列", examples=["となりのトトロ"]
    )


class LaunchRequest(BaseModel):
    # URL のパスの一部として Fire TV に送るので、ドット区切りの識別子だけに限る。
    app_id: str = Field(
        pattern=r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)+$",
        max_length=255,
        description="アプリの ID (`GET /api/apps` の app_id)",
        examples=["com.netflix.ninja"],
    )


class LinkRequest(BaseModel):
    url: str = Field(
        max_length=2000,
        description="YouTube の動画か Netflix の作品の URL",
        examples=["https://www.youtube.com/watch?v=aqz-KE-bpKQ"],
    )
