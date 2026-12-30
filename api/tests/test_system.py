"""サーバーの起動と GET /api/health。"""

from pathlib import Path

import pytest

from tests.harness import FakeFireTv, Stack, api_settings, run_api, startup_error

# 文書用のアドレス (RFC 5737)。Fire TV に触れないことを確かめるテストが使う。
UNUSED_HOST = "192.0.2.1"


def test_health_and_pairing_state_are_answered_without_contacting_device(
    stack: Stack,
) -> None:
    stack.device.reset()

    health = stack.api.get("/api/health")
    pairing = stack.api.get("/api/pairing")

    assert (health.status_code, health.json()) == (200, {"status": "ok"})
    assert (pairing.status_code, pairing.json()) == (200, {"paired": True})
    assert stack.device.requests == []


def test_server_starts_with_only_required_settings_without_contacting_device(
    device: FakeFireTv, *, tmp_path: Path
) -> None:
    # 下の起動の失敗が、それぞれの設定によることの対照にもなる。
    device.reset()
    settings = api_settings(host=device.address, token_file=tmp_path / "token")

    with run_api(settings, log_path=tmp_path / "log") as api:
        assert api.get("/api/health").status_code == 200

    assert device.requests == []


@pytest.mark.parametrize(
    "changes",
    [
        {"FIRE_TV_HOST": None},
        {"FIRE_TV_HOST": ""},
        {"FIRE_TV_HOST": "192.0.2.1:8080"},
        {"FIRE_TV_HOST": "http://192.0.2.1"},
        {"TOKEN_FILE": None},
        {"ALLOWED_HOSTS": "firetv.local:8000"},
        {"ALLOWED_HOSTS": "http://firetv.local"},
    ],
    ids=str,
)
def test_server_refuses_to_start_with_invalid_settings(
    changes: dict[str, str | None], *, tmp_path: Path
) -> None:
    settings: dict[str, str | None] = {
        **api_settings(host=UNUSED_HOST, token_file=tmp_path / "token"),
        **changes,
    }

    startup_error(
        {name: value for name, value in settings.items() if value is not None}
    )


@pytest.mark.parametrize("mode", [None, 0o500], ids=["missing", "read-only"])
def test_server_refuses_to_start_when_token_cannot_be_saved(
    mode: int | None, *, tmp_path: Path
) -> None:
    directory = tmp_path / "data"
    if mode is not None:
        directory.mkdir(mode)

    error = startup_error(
        api_settings(host=UNUSED_HOST, token_file=directory / "token")
    )

    assert str(directory) in error
