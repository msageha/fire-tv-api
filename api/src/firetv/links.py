"""動画や作品の URL を、そのアプリに DIAL で渡す起動の指定に変える。"""

import re
from typing import NamedTuple
from urllib.parse import parse_qs, urlsplit

from firetv.errors import FireTvUnsupportedLinkError

_YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_NETFLIX_ID = re.compile(r"[0-9]+")


class AppLink(NamedTuple):
    """
    ``app`` は DIAL に登録された名前、``params`` はアプリが起動するときに読む値。

    ``origin`` は、呼び出し元を限るアプリが受け付ける ``Origin``。
    """

    app: str
    params: str
    origin: str | None = None


def parse_link(url: str) -> AppLink:
    """YouTube の動画か Netflix の作品の URL を読む。ほかの URL は ``FireTvUnsupportedLinkError`` にする。"""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError as err:
        raise FireTvUnsupportedLinkError(f"not a URL: {err}") from err
    site = host.removeprefix("www.").removeprefix("m.")
    query = parse_qs(parts.query)
    match site, parts.path.strip("/").split("/"):
        case "youtube.com", ["watch"]:
            return _youtube(query.get("v", [""])[0])
        case "youtube.com", ["shorts" | "live", video_id]:
            return _youtube(video_id)
        case "youtu.be", [video_id]:
            return _youtube(video_id)
        # 作品の URL には、/jp/title/<ID> のように国や言語が前に付くものがある。
        case "netflix.com", [*_, "title" | "watch", title_id]:
            return _netflix(title_id)
        # 一覧から作品を開いているときの URL。
        case "netflix.com", [*_, "browse"]:
            return _netflix(query.get("jbv", [""])[0])
        case _:
            raise _unsupported()


def _youtube(video_id: str) -> AppLink:
    if _YOUTUBE_ID.fullmatch(video_id) is None:
        raise _unsupported()
    return AppLink(
        app="YouTube", params=f"v={video_id}", origin="https://www.youtube.com"
    )


def _netflix(title_id: str) -> AppLink:
    if _NETFLIX_ID.fullmatch(title_id) is None:
        raise _unsupported()
    return AppLink(
        app="Netflix",
        params=f"m=https://www.netflix.com/title/{title_id}&source_type=4",
    )


def _unsupported() -> FireTvUnsupportedLinkError:
    return FireTvUnsupportedLinkError(
        "the URL is neither a YouTube video nor a Netflix title"
    )
