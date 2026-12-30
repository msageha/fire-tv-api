"""DIAL (アプリの起動用の公開の仕様) のクライアント。ペアリングは要らない。"""

# etree は外部のエンティティを読み込まず、Python が使う expat は、入れ子のエンティティの展開 (billion laughs) を途中で打ち切る。
import xml.etree.ElementTree as ET  # noqa: S405

import httpx

from firetv.errors import FireTvConnectionError, FireTvError
from firetv.links import AppLink
from firetv.models import DeviceDescription

_DIAL_PORT = 8009
_DESCRIPTION_PORT = 60000
_UPNP = "{urn:schemas-upnp-org:device-1-0}"


class DialClient:
    def __init__(self, *, http: httpx.AsyncClient, host: str) -> None:
        self._http = http
        self._host = host

    async def description(self) -> DeviceDescription:
        response = await self._send(
            "GET", url=f"http://{self._host}:{_DESCRIPTION_PORT}/dd.xml"
        )
        try:
            device = ET.fromstring(response.content).find(f"{_UPNP}device")  # noqa: S314
        except ET.ParseError as err:
            raise FireTvError(f"device description is not XML: {err}") from err
        if device is None:
            raise FireTvError("device description has no device element")
        return DeviceDescription(
            host=self._host,
            friendly_name=device.findtext(f"{_UPNP}friendlyName", ""),
            model_name=device.findtext(f"{_UPNP}modelName", ""),
            udn=device.findtext(f"{_UPNP}UDN", ""),
        )

    async def start_remote_service(self) -> None:
        """リモコンアプリ用のサービスを起動させる。操作用 API の port が開くのは、この数秒後になる。"""
        await self._send(
            "POST", url=f"http://{self._host}:{_DIAL_PORT}/apps/FireTVRemote"
        )

    async def open_link(self, link: AppLink) -> None:
        """アプリを起動し、動画や作品を開かせる。アプリが開けたかは、応答からは分からない。"""
        headers = {"Content-Type": "text/plain; charset=utf-8"}
        if link.origin is not None:
            headers["Origin"] = link.origin
        await self._send(
            "POST",
            url=f"http://{self._host}:{_DIAL_PORT}/apps/{link.app}",
            headers=headers,
            content=link.params,
        )

    async def _send(
        self,
        method: str,
        *,
        url: str,
        headers: dict[str, str] | None = None,
        content: str | None = None,
    ) -> httpx.Response:
        try:
            response = await self._http.request(
                method, url, headers=headers, content=content
            )
        except httpx.HTTPError as err:
            raise FireTvConnectionError(
                f"cannot reach the Fire TV at {url}: {err!r}"
            ) from err
        if not response.is_success:
            raise FireTvError(f"{method} {url} returned HTTP {response.status_code}")
        return response
