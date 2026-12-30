"""機種の照会: GET /api/device と GET /api/status。"""

import json

import pytest

from tests.harness import DESCRIPTION_PORT, DeviceRequest, Reply, Stack


def test_device_describes_itself_without_starting_remote_service(stack: Stack) -> None:
    stack.device.reset()
    stack.device.stop_remote_service()

    response = stack.api.get("/api/device")

    assert response.status_code == 200
    assert response.json() == {
        "host": stack.device.address,
        "friendly_name": "リビングの Fire TV",
        "model_name": "AFTSSS",
        "udn": "uuid:00000000-0000-0000-0000-000000000001",
    }
    assert stack.device.requests == [DeviceRequest(DESCRIPTION_PORT, "GET /dd.xml")]


def test_status_returns_os_and_service_versions(stack: Stack) -> None:
    stack.device.reset()

    response = stack.api.get("/api/status")

    assert response.status_code == 200
    assert response.json() == {
        "os_version": "0036609377412",
        "platform_type": "android",
        "service_version": "0.1.147068",
    }


@pytest.mark.parametrize(
    "reply",
    [Reply(500), Reply(200, b"<html"), Reply(200, b"<root/>")],
    ids=["error", "not XML", "no device"],
)
def test_unusable_description_is_bad_gateway(stack: Stack, *, reply: Reply) -> None:
    stack.device.reset()
    stack.device.replies["GET /dd.xml"] = reply

    assert stack.api.get("/api/device").status_code == 502


@pytest.mark.parametrize(
    "reply",
    [
        Reply(500),
        Reply(200, b"not JSON"),
        Reply(200, json.dumps({"osVersion": "0036609377412"}).encode()),
    ],
    ids=["error", "not JSON", "missing fields"],
)
def test_unusable_status_is_bad_gateway(stack: Stack, *, reply: Reply) -> None:
    stack.device.reset()
    stack.device.replies["GET /v1/FireTV/status"] = reply

    assert stack.api.get("/api/status").status_code == 502
