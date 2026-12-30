"""環境変数から読む設定。import 時に検証し、不正なら起動前に失敗する。"""

from pathlib import Path
from typing import Annotated

from pydantic import Field, StringConstraints, field_validator
from pydantic_settings import BaseSettings, NoDecode

# port や scheme を付けた値は、接続先の URL にも Host のホスト名との照合にも使えないので、設定の誤りとして起動時に拒む。
type HostName = Annotated[
    str, StringConstraints(to_lower=True, pattern=r"^[A-Za-z0-9._-]+$")
]


class Settings(BaseSettings):
    fire_tv_host: HostName = Field(
        description="Fire TV の IPv4 アドレスかホスト名 (port と scheme を除く)"
    )
    token_file: Path = Field(
        description="ペアリングで Fire TV が発行した token を保存するファイル。ディレクトリは先に作っておく"
    )
    allowed_hosts: Annotated[list[HostName], NoDecode] = Field(
        default=[],
        description=(
            "IP アドレスと localhost のほかに受け付ける、このサーバーの URL のホスト名 (`,` 区切り、port と scheme を除く)。"
            "reverse proxy の公開名や、ほかのコンテナから呼ぶときのコンテナ名を書く"
        ),
    )

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: object) -> object:
        if isinstance(value, str):
            return [host.strip() for host in value.split(",") if host.strip()]
        return value


settings = Settings()
