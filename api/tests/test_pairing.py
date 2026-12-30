"""ペアリング: /api/pairing と、ペアリングが要る操作の拒否。"""

import json
import string
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from hypothesis import given, strategies as st

from tests.harness import (
    FakeFireTv,
    Reply,
    Stack,
    api_settings,
    pair,
    run_api,
    startup_error,
)

VERIFY = "POST /v1/FireTV/pin/verify"
OPERATIONS: list[tuple[str, str, dict[str, object] | None]] = [
    ("GET", "/api/status", None),
    ("GET", "/api/apps", None),
    ("POST", "/api/key", {"button": "home"}),
    ("POST", "/api/keyboard", {"text": "a"}),
    ("POST", "/api/apps/launch", {"app_id": "com.netflix.ninja"}),
    ("POST", "/api/links/open", {"url": "https://youtu.be/aqz-KE-bpKQ"}),
]


@contextmanager
def _api(device: FakeFireTv, *, directory: Path) -> Generator[httpx.Client]:
    """``directory`` に token を保存する API サーバー。同じ ``directory`` で起動し直すと、token を引き継ぐ。"""
    settings = api_settings(host=device.address, token_file=directory / "token")
    with run_api(settings, log_path=directory / "uvicorn.log") as api:
        yield api


def _pairing(api: httpx.Client) -> object:
    return api.get("/api/pairing").json()


def test_pairing_is_kept_after_restart(device: FakeFireTv, *, tmp_path: Path) -> None:
    device.reset()

    with _api(device, directory=tmp_path) as api:
        assert _pairing(api) == {"paired": False}

        assert api.post("/api/pairing/start").status_code == 204
        assert device.pin_shown_for == "fire-tv-api"

        pair(api)
        assert _pairing(api) == {"paired": True}
        assert api.get("/api/status").status_code == 200

    with _api(device, directory=tmp_path) as api:
        assert _pairing(api) == {"paired": True}
        assert api.get("/api/status").status_code == 200


def test_token_file_is_readable_only_by_owner(
    device: FakeFireTv, *, tmp_path: Path
) -> None:
    device.reset()

    with _api(device, directory=tmp_path) as api:
        pair(api)

    assert (tmp_path / "token").stat().st_mode & 0o077 == 0


def test_pairing_again_replaces_token(device: FakeFireTv, *, tmp_path: Path) -> None:
    device.reset()

    with _api(device, directory=tmp_path) as api:
        pair(api)
        # Fire TV を初期化すると、前の token は使えなくなる。
        device.token = "fake-token-after-reset"  # noqa: S105 - fake が発行する値
        rejected = api.get("/api/status")
        pair(api)
        accepted = api.get("/api/status")

    assert (rejected.status_code, rejected.json()["code"]) == (409, "not_paired")
    assert accepted.status_code == 200
    with _api(device, directory=tmp_path) as api:
        assert api.get("/api/status").status_code == 200


def test_wrong_pin_is_conflict(device: FakeFireTv, *, tmp_path: Path) -> None:
    device.reset()

    with _api(device, directory=tmp_path) as api:
        response = api.post("/api/pairing/verify", json={"pin": "9999"})

        assert (response.status_code, response.json()["code"]) == (409, "pin_rejected")
        assert _pairing(api) == {"paired": False}


def test_pairing_waits_until_device_issues_token(
    device: FakeFireTv, *, tmp_path: Path
) -> None:
    device.reset()
    device.checks_before_token = 2

    with _api(device, directory=tmp_path) as api:
        pair(api)

        assert api.get("/api/status").status_code == 200


@given(pin=st.text(string.digits, min_size=4, max_size=4))
def test_pin_reaches_device_unchanged(stack: Stack, *, pin: str) -> None:
    stack.device.reset()

    stack.api.post("/api/pairing/verify", json={"pin": pin})

    [request] = stack.device.requests
    assert (request.target, request.body) == (VERIFY, {"pin": pin})


@given(
    pin=st.text().filter(
        lambda text: len(text) != 4 or not set(text) <= set(string.digits)
    )
    # 正しい PIN と、前後の空白・桁数・ASCII の数字かどうかだけが違う形。
    | st.from_regex(
        r"[0-9]{4}\s|\s[0-9]{4}|[0-9]{3}|[0-9]{5}|[^\D0-9]{4}", fullmatch=True
    )
)
def test_malformed_pin_is_rejected(stack: Stack, *, pin: str) -> None:
    stack.device.reset()

    response = stack.api.post("/api/pairing/verify", json={"pin": pin})

    assert response.status_code == 422
    assert stack.device.requests == []


def test_operations_need_pairing(device: FakeFireTv, *, tmp_path: Path) -> None:
    device.reset()

    with _api(device, directory=tmp_path) as api:
        responses = {
            path: api.request(method, path, json=body)
            for method, path, body in OPERATIONS
        }

    assert {
        path: (response.status_code, response.json()["code"])
        for path, response in responses.items()
    } == {path: (409, "not_paired") for _, path, _ in OPERATIONS}
    assert device.requests == []


def test_device_can_be_identified_before_pairing(
    device: FakeFireTv, *, tmp_path: Path
) -> None:
    device.reset()

    with _api(device, directory=tmp_path) as api:
        assert api.get("/api/device").status_code == 200


@pytest.mark.parametrize("status", [401, 403])
def test_token_rejected_by_device_is_conflict(stack: Stack, *, status: int) -> None:
    stack.device.reset()
    stack.device.replies["GET /v1/FireTV/status"] = Reply(status)

    response = stack.api.get("/api/status")

    assert (response.status_code, response.json()["code"]) == (409, "not_paired")
    # token を保存しているかだけを返す (OpenAPI の paired の説明)。
    assert _pairing(stack.api) == {"paired": True}


@pytest.mark.parametrize(
    "reply",
    [
        Reply(500),
        Reply(200, b"not JSON"),
        Reply(200, b"{}"),
        # ヘッダに載せて送れない token。
        Reply(200, json.dumps({"description": "secret token"}).encode()),
        Reply(200, json.dumps({"description": "secret\r\ntoken"}).encode()),
    ],
    ids=["error", "not JSON", "no token", "space in token", "line break in token"],
)
def test_unusable_reply_to_pin_is_bad_gateway(
    device: FakeFireTv, *, tmp_path: Path, reply: Reply
) -> None:
    device.reset()
    device.replies[VERIFY] = reply

    with _api(device, directory=tmp_path) as api:
        response = api.post("/api/pairing/verify", json={"pin": device.PIN})

        assert response.status_code == 502
        assert _pairing(api) == {"paired": False}

    assert "secret" not in response.text
    assert "secret" not in (tmp_path / "uvicorn.log").read_text(encoding="utf-8")


def test_token_never_appears_in_responses_or_log(
    device: FakeFireTv, *, tmp_path: Path
) -> None:
    device.reset()
    device.token = "do-not-leak-this"  # noqa: S105 - fake が発行する値

    with _api(device, directory=tmp_path) as api:
        responses = [
            api.post("/api/pairing/verify", json={"pin": device.PIN}),
            api.get("/api/pairing"),
            api.get("/api/status"),
        ]
        # 操作の失敗の文言にも含めない。
        for reply in (Reply(401), Reply(500), Reply(200, b"not JSON")):
            device.replies["GET /v1/FireTV/status"] = reply
            responses.append(api.get("/api/status"))
        device.power_off()
        responses.append(api.get("/api/status"))

    assert [response.status_code for response in responses] == [
        204,
        200,
        200,
        409,
        502,
        502,
        504,
    ]
    assert all(device.token not in response.text for response in responses)
    log = (tmp_path / "uvicorn.log").read_text(encoding="utf-8")
    assert device.token not in log


def test_server_refuses_to_start_with_broken_token_file(tmp_path: Path) -> None:
    token_file = tmp_path / "token"
    token_file.write_text("do-not-leak\nthis", encoding="utf-8")

    error = startup_error(api_settings(host="192.0.2.1", token_file=token_file))

    assert str(token_file) in error
    assert "do-not-leak" not in error
