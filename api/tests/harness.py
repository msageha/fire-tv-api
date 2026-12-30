"""
e2e テストの実行環境: Fire TV を模した fake と、それに接続した API サーバー。

fake は docs/protocol.md の 3 つのポートを loopback で受け付け、届いた要求を記録する。
API サーバーは実機に対するのと同じ経路で動く。
"""

import datetime as dt
import errno
import json
import os
import re
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from collections.abc import Generator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from enum import Enum, auto
from functools import cache
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from typing import NamedTuple, Self, override

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

DESCRIPTION_PORT = 60000
DIAL_PORT = 8009
REMOTE_PORT = 8080

# 接続先のポートは設定で変えられず、fake は実機と同じ番号で待ち受けるので、同時に動く fake ごとに別のアドレスが要る。
# macOS の loopback には 127.0.0.1 しか無い。
LOOPBACK_ADDRESSES = (
    ("127.0.0.1",)
    if sys.platform == "darwin"
    else tuple(f"127.0.0.{number}" for number in range(1, 17))
)
# このポートを bind している間、そのアドレスはほかの fake (別の worker・別の pytest の実行) に使われない。
_CLAIM_PORT = 18009
_CLAIM_TIMEOUT_SECONDS = 180

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Reply(NamedTuple):
    """fake が返す応答。"""

    status: int
    body: bytes = b""


class Fault(Enum):
    """応答の代わりに起こす失敗。"""

    DISCONNECT = auto()
    """要求を受け取った後、応答せずに接続を切る。"""


@dataclass(frozen=True)
class DeviceRequest:
    """fake に届いた要求。"""

    port: int
    target: str
    """method と、query を含む path。"""
    body: object = None
    """操作用 API では JSON を解析した値、ほかでは文字列。本文が無ければ None。"""
    received_at: float = field(default=0, compare=False)
    client_port: int = field(default=0, compare=False)
    """接続元のポート。同じ接続で届いた要求どうしで等しい。"""


@cache
def _tls_context() -> ssl.SSLContext:
    """Fire TV と同じく、自己署名の証明書を使う TLS の設定。"""
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.UTC)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fake-fire-tv")])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with tempfile.NamedTemporaryFile(suffix=".pem") as file:
        file.write(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        file.write(certificate.public_bytes(serialization.Encoding.PEM))
        file.flush()
        context.load_cert_chain(file.name)
    return context


class _Server(ThreadingHTTPServer):
    @override
    def server_bind(self) -> None:
        # HTTPServer は名前の逆引きをし、DNS によっては待たされるので通さない。
        super(HTTPServer, self).server_bind()


class FakeFireTv:
    """
    1 台の Fire TV を模したサーバー群。

    操作用 API は、知らない path とヘッダの誤りを 400、token の無い要求を 401 で断る。ボタンの名前と引数は検査しないので、
    テストが ``requests`` で確かめる。スリープ中は、アプリの起動に成功を返すだけで起動しない。

    テストは最初に ``reset`` を呼び、``replies`` (要求の target をキーにした、次からの応答) などの属性で状態を変える。
    """

    PIN = "0427"
    DESCRIPTION = """<?xml version="1.0"?>
<root xmlns="urn:schemas-upnp-org:device-1-0">
  <device>
    <friendlyName>リビングの Fire TV</friendlyName>
    <modelName>AFTSSS</modelName>
    <UDN>uuid:00000000-0000-0000-0000-000000000001</UDN>
  </device>
</root>
"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._servers: dict[int, _Server] = {}
        self._connections: dict[int, set[socket.socket]] = defaultdict(set)
        self._service_start: threading.Timer | None = None
        self.address, self._claim = self._claim_address()
        self.reset()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.power_off()
        self._claim.close()

    def reset(self) -> None:
        """記録と状態を最初に戻し、電源が入って操作用 API のサービスも動いている状態にする。"""
        self._cancel_service_start()
        with self._lock:
            self.requests: list[DeviceRequest] = []
            self.replies: dict[str, Reply | Fault] = {}
            self.token = "fake-token"  # noqa: S105 - fake が発行する値
            self.checks_before_token = 0
            self.pin_shown_for: str | None = None
            self.asleep = False
            self.opened: tuple[str, str] | None = None
            self.text_field: str | None = None
            self.apps: list[dict[str, object]] = []
            self.reply_seconds = 0.0
            self.max_in_flight = 0
            self._in_flight = 0
        for port in (DESCRIPTION_PORT, DIAL_PORT, REMOTE_PORT):
            if port not in self._servers:
                self._listen(port, address=self.address)

    def power_off(self) -> None:
        """電源が切れたとき・深いスリープのときのように、すべてのポートを閉じる。"""
        self._cancel_service_start()
        for port in list(self._servers):
            self._close(port)

    def stop_remote_service(self) -> None:
        """操作用 API のサービスが止まっているときのように、そのポートだけを閉じる。"""
        self._close(REMOTE_PORT)

    def _cancel_service_start(self) -> None:
        if self._service_start is not None:
            self._service_start.cancel()
            self._service_start.join()
            self._service_start = None

    def _claim_address(self) -> tuple[str, socket.socket]:
        """ほかの fake が使っておらず、3 つのポートが空いているアドレスを確保し、待ち受けを始める。"""
        deadline = time.monotonic() + _CLAIM_TIMEOUT_SECONDS
        while True:
            for address in LOOPBACK_ADDRESSES:
                claim = socket.socket()
                try:
                    claim.bind((address, _CLAIM_PORT))
                    for port in (DESCRIPTION_PORT, DIAL_PORT, REMOTE_PORT):
                        self._listen(port, address=address)
                except OSError as error:
                    self.power_off()
                    claim.close()
                    if error.errno != errno.EADDRINUSE:
                        raise
                else:
                    return address, claim
            if time.monotonic() > deadline:
                raise RuntimeError(
                    f"one of the ports {DIAL_PORT}, {REMOTE_PORT}, {_CLAIM_PORT} and {DESCRIPTION_PORT} is in use "
                    "on every loopback address: stop the process that listens on it"
                )
            time.sleep(0.2)

    def _listen(self, port: int, *, address: str) -> None:
        server = _Server((address, port), self._handler(port))
        if port == REMOTE_PORT:
            server.socket = _tls_context().wrap_socket(server.socket, server_side=True)
        self._servers[port] = server
        # 既定の間隔 (0.5 秒) では、shutdown がその分だけ待つ。
        threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        ).start()

    def _close(self, port: int) -> None:
        server = self._servers.pop(port, None)
        if server is not None:
            server.shutdown()
            server.server_close()
            # 待ち受けをやめても、つながったままの接続は残る。
            for connection in list(self._connections[port]):
                # 相手か handler が先に閉じた接続では失敗する。
                with suppress(OSError):
                    connection.shutdown(socket.SHUT_RDWR)

    def _handler(self, port: int) -> type[BaseHTTPRequestHandler]:
        device = self
        connections = self._connections[port]

        class Handler(BaseHTTPRequestHandler):
            # 操作用 API は、応答の後も接続を保ち、約 5 秒使われないと切る。
            protocol_version = "HTTP/1.1"
            timeout = 5
            # ヘッダと本文を分けて書くので、Nagle のアルゴリズムがあると、本文が相手の ACK を待って遅れる。
            disable_nagle_algorithm = True

            @override
            def setup(self) -> None:
                super().setup()
                connections.add(self.connection)

            @override
            def finish(self) -> None:
                connections.discard(self.connection)
                super().finish()

            def do_GET(self) -> None:
                self._answer()

            def do_POST(self) -> None:
                self._answer()

            def _answer(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                reply = device._receive(
                    port,
                    target=f"{self.command} {self.path}",
                    headers=dict(self.headers.items()),
                    body=body,
                    client_port=self.client_address[1],
                )
                if isinstance(reply, Fault):
                    self.close_connection = True
                    return
                self.send_response(reply.status)
                self.send_header("Content-Length", str(len(reply.body)))
                self.end_headers()
                self.wfile.write(reply.body)

            @override
            def log_message(self, format: str, *args: object) -> None:
                pass

        return Handler

    def _receive(
        self,
        port: int,
        *,
        target: str,
        headers: Mapping[str, str],
        body: bytes,
        client_port: int,
    ) -> Reply | Fault:
        received_at = time.monotonic()
        # ヘッダの名前は大文字と小文字を区別しない。
        headers = {name.lower(): value for name, value in headers.items()}
        content: object = None
        if body:
            content = json.loads(body) if port == REMOTE_PORT else body.decode()
        with self._lock:
            self.requests.append(
                DeviceRequest(port, target, content, received_at, client_port)
            )
            self._in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self._in_flight)
        try:
            time.sleep(self.reply_seconds)
            with self._lock:
                if target in self.replies:
                    return self.replies[target]
                if port == DESCRIPTION_PORT:
                    return self._describe(target)
                if port == DIAL_PORT:
                    return self._dial(target, headers=headers, params=content)
                return self._remote(target, headers=headers, body=content)
        finally:
            with self._lock:
                self._in_flight -= 1

    def _describe(self, target: str) -> Reply:
        if target != "GET /dd.xml":
            return Reply(404)
        return Reply(200, self.DESCRIPTION.encode())

    def _dial(
        self, target: str, *, headers: Mapping[str, str], params: object
    ) -> Reply:
        match target:
            case "POST /apps/FireTVRemote":
                if REMOTE_PORT not in self._servers:
                    # port が開くのは、起動を受け付けた数秒後になる。
                    self._service_start = threading.Timer(
                        2, lambda: self._listen(REMOTE_PORT, address=self.address)
                    )
                    self._service_start.start()
                return Reply(201)
            case "POST /apps/YouTube":
                if headers.get("origin") != "https://www.youtube.com":
                    return Reply(403)
                self._open("YouTube", params=str(params))
                return Reply(201)
            case "POST /apps/Netflix":
                self._open("Netflix", params=str(params))
                return Reply(201)
            case _:
                return Reply(404)

    def _remote(
        self, target: str, *, headers: Mapping[str, str], body: object
    ) -> Reply:
        if (
            headers.get("x-api-key") != "0987654321"
            or headers.get("content-type") != "application/json; charset=utf-8"
        ):
            return Reply(400)
        if target.startswith("POST /v1/FireTV/pin/"):
            return self._pair(target, body=body)
        if headers.get("x-client-token") != self.token:
            return Reply(401)
        return self._operate(target, body=body)

    def _pair(self, target: str, *, body: object) -> Reply:
        match target, body:
            case "POST /v1/FireTV/pin/display", {"friendlyName": str(name)}:
                self.pin_shown_for = name
                return _json_reply({"description": "OK"})
            case "POST /v1/FireTV/pin/verify", {"pin": pin}:
                return _json_reply({"description": self._check_pin(pin)})
            case _:
                return Reply(400)

    def _operate(self, target: str, *, body: object) -> Reply:
        reply: object = {"description": "OK"}
        match target, body:
            case "GET /v1/FireTV/status", _:
                reply = {
                    "osVersion": "0036609377412",
                    "platformType": "android",
                    "turnstileVersion": "0.1.147068",
                }
            case "GET /v1/FireTV/appsV2", _:
                reply = self.apps
            case "GET /v1/FireTV/keyboard", _:
                reply = self._keyboard()
            case "POST /v1/FireTV/keyboard", {"text": str(text)}:
                if self.text_field is not None:
                    self.text_field = text
            case "POST /v1/FireTV?action=wakeup" | "POST /v1/FireTV?action=home", _:
                self.asleep = False
            case _ if target.startswith("POST /v1/FireTV/app/"):
                self._open(target.removeprefix("POST /v1/FireTV/app/"), params="")
            case _ if not target.startswith(
                (
                    "POST /v1/FireTV?action=",
                    "POST /v1/media?action=",
                )
            ):
                return Reply(400)
            case _:
                pass
        return _json_reply(reply)

    def _check_pin(self, pin: object) -> str:
        if pin != self.PIN:
            return ""
        if self.checks_before_token > 0:
            self.checks_before_token -= 1
            return "OK"
        return self.token

    def _keyboard(self) -> dict[str, str | None]:
        if self.text_field is None:
            return {"state": "hidden", "text": None}
        if not self.text_field:
            return {"state": "visible", "text": None}
        return {"state": "text", "text": self.text_field}

    def _open(self, app: str, *, params: str) -> None:
        if not self.asleep:
            self.opened = (app, params)


def _json_reply(value: object) -> Reply:
    return Reply(200, json.dumps(value).encode())


@dataclass(frozen=True)
class Stack:
    """fake の Fire TV と、それにペアリングした API サーバー。"""

    device: FakeFireTv
    api: httpx.Client


API_COMMAND = [
    sys.executable,
    # uvicorn は signal で終わるので、バッファに残った標準出力は書き出されない。
    "-u",
    "-m",
    "uvicorn",
    "main:app",
    "--app-dir",
    "src",
    "--host",
    "127.0.0.1",
    "--port",
    "0",
    "--no-access-log",
]
_STARTED = re.compile(r"Uvicorn running on (http://\S+)")


def api_settings(*, host: str, token_file: Path) -> dict[str, str]:
    """必須の設定だけを持つ、API サーバーの環境変数。"""
    return {"FIRE_TV_HOST": host, "TOKEN_FILE": str(token_file)}


@contextmanager
def run_api(settings: Mapping[str, str], *, log_path: Path) -> Generator[httpx.Client]:
    """API サーバーを ``settings`` の環境変数で起動し、抜けるときに終了させる。"""
    # mise の [env] には実機の FIRE_TV_HOST があるので、実行環境の変数は coverage の計測に使うものだけを引き継ぐ。
    env = {k: v for k, v in os.environ.items() if k.startswith("COVERAGE_")}
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(  # noqa: S603 - 引数は固定値と sys.executable だけ
            API_COMMAND,
            cwd=_PROJECT_ROOT,
            env=env | dict(settings),
            stdout=log,
            stderr=log,
        )
    try:
        url = _wait_until_started(process, log_path=log_path)
        # 実行環境の HTTP_PROXY などを使わず、loopback の API サーバーへ直接つなぐ。
        with httpx.Client(base_url=url, trust_env=False, timeout=40) as api:
            yield api
        _stop(process)
    except BaseException as error:
        process.kill()
        process.wait()
        error.add_note(f"server log:\n{log_path.read_text(encoding='utf-8')}")
        raise


def _wait_until_started(process: subprocess.Popen[bytes], *, log_path: Path) -> str:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if started := _STARTED.search(log_path.read_text(encoding="utf-8")):
            return str(started[1])
        if process.poll() is not None:
            raise RuntimeError("the server exited during startup")
        time.sleep(0.01)
    raise RuntimeError("the server did not start in time")


def _stop(process: subprocess.Popen[bytes]) -> None:
    process.terminate()
    # uvicorn は終了処理の後に SIGTERM を投げ直して終わる。
    if (code := process.wait(timeout=10)) != -signal.SIGTERM:
        raise RuntimeError(f"the server did not stop cleanly ({code})")


def startup_error(settings: Mapping[str, str]) -> str:
    """起動に失敗するはずの設定で API サーバーを起動し、その出力を返す。"""
    result = subprocess.run(  # noqa: S603 - 引数は固定値と sys.executable だけ
        API_COMMAND,
        cwd=_PROJECT_ROOT,
        # coverage の変数を渡さない。起動に失敗するプロセスも main.py を import するので、計測すると、
        # 起動した API サーバーの計測が欠けても mise run test の検査が気付かない。
        env=dict(settings),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert _STARTED.search(result.stdout) is None
    return result.stdout


def pair(api: httpx.Client) -> None:
    """fake の PIN でペアリングする。"""
    response = api.post("/api/pairing/verify", json={"pin": FakeFireTv.PIN})
    assert response.status_code == 204, response.text
