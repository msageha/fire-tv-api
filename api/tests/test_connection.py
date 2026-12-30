"""Fire TV との接続: サービスの起動、応答しない Fire TV、操作の期限。"""

import time
from concurrent.futures import ThreadPoolExecutor

from tests.harness import DIAL_PORT, REMOTE_PORT, DeviceRequest, Fault, Reply, Stack

HOME = "POST /v1/FireTV?action=home"


def test_stopped_remote_service_is_started_before_operation(stack: Stack) -> None:
    stack.device.reset()
    stack.device.stop_remote_service()

    response = stack.api.post("/api/key", json={"button": "home"})

    assert response.status_code == 204
    assert stack.device.requests == [
        DeviceRequest(DIAL_PORT, "POST /apps/FireTVRemote"),
        DeviceRequest(REMOTE_PORT, HOME),
    ]


def test_operation_is_not_repeated_when_reply_is_lost(stack: Stack) -> None:
    """押したか分からないボタンを送り直すと、二重に押すおそれがある。"""
    stack.device.reset()
    stack.device.replies[HOME] = Fault.DISCONNECT

    response = stack.api.post("/api/key", json={"button": "home", "repeat": 2})

    assert response.status_code == 504
    assert stack.device.requests == [DeviceRequest(REMOTE_PORT, HOME)]


def test_operation_rejected_by_device_is_bad_gateway(stack: Stack) -> None:
    stack.device.reset()
    # docs/protocol.md で、知らないボタンや引数の誤りへの応答。
    stack.device.replies[HOME] = Reply(400)

    response = stack.api.post("/api/key", json={"button": "home", "repeat": 2})

    assert response.status_code == 502
    assert stack.device.requests == [DeviceRequest(REMOTE_PORT, HOME)]


def test_unreachable_device_is_gateway_timeout(stack: Stack) -> None:
    stack.device.reset()
    stack.device.power_off()

    responses = {
        "device": stack.api.get("/api/device"),
        "pairing": stack.api.post("/api/pairing/start"),
        "status": stack.api.get("/api/status"),
        "key": stack.api.post("/api/key", json={"button": "home"}),
    }

    assert {name: response.status_code for name, response in responses.items()} == {
        "device": 504,
        "pairing": 504,
        "status": 504,
        "key": 504,
    }


def test_idle_connection_is_not_reused(stack: Stack) -> None:
    """Fire TV が使っていない接続を切る瞬間に送ると、ボタンが届いたか分からなくなる。"""
    stack.device.reset()

    before = stack.api.post("/api/key", json={"button": "home", "repeat": 2})
    # 2 秒使わなかった接続を捨てる (docs/protocol.md)。
    time.sleep(2.2)
    after = stack.api.post("/api/key", json={"button": "home"})

    assert (before.status_code, after.status_code) == (204, 204)
    first, second, third = (request.client_port for request in stack.device.requests)
    assert first == second != third


def test_operations_are_stopped_at_deadline_including_wait(stack: Stack) -> None:
    stack.device.reset()
    stack.device.reply_seconds = 0.9
    started_at = time.monotonic()

    # 1 つの操作だけでも、50 回押し終わるまでには 45 秒かかる。もう 1 つは、その間ずっと順番を待つ。
    with ThreadPoolExecutor() as pool:
        responses = list(
            pool.map(
                lambda button: stack.api.post(
                    "/api/key", json={"button": button, "repeat": 50}
                ),
                ["up", "down"],
            )
        )

    elapsed = time.monotonic() - started_at
    presses = len(stack.device.requests)
    assert [response.status_code for response in responses] == [504, 504]
    # web UI は 30 秒で応答を待つのをやめる。
    assert 25 <= elapsed < 30
    # 打ち切った操作の残りを、後から送らない。
    assert stack.api.get("/api/status").status_code == 200
    assert stack.device.requests[presses:] == [
        DeviceRequest(REMOTE_PORT, "GET /v1/FireTV/status")
    ]
