"""リモコンのボタン: POST /api/key。"""

from concurrent.futures import ThreadPoolExecutor
from itertools import groupby

import pytest
from hypothesis import given, strategies as st

from tests.harness import REMOTE_PORT, DeviceRequest, Stack

# 操作用 API のボタンの名前。docs/protocol.md が挙げる公開の実装 (reelhouse-home-assistant) による。
ACTIONS = {
    "up": "dpad_up",
    "down": "dpad_down",
    "left": "dpad_left",
    "right": "dpad_right",
    "select": "select",
    "back": "back",
    "home": "home",
    "menu": "menu",
    "wakeup": "wakeup",
    "sleep": "sleep",
    "power": "power",
    "volume_up": "volume_up",
    "volume_down": "volume_down",
    "mute": "mute",
}


def _press(action: str) -> DeviceRequest:
    return DeviceRequest(REMOTE_PORT, f"POST /v1/FireTV?action={action}")


def _scan(direction: str) -> DeviceRequest:
    return DeviceRequest(
        REMOTE_PORT,
        "POST /v1/media?action=scan",
        {"direction": direction, "durationInSeconds": "10", "speed": "1"},
    )


BUTTONS = {button: _press(action) for button, action in ACTIONS.items()} | {
    "play_pause": DeviceRequest(REMOTE_PORT, "POST /v1/media?action=play"),
    "rewind": _scan("back"),
    "fast_forward": _scan("forward"),
}


@pytest.mark.parametrize(("button", "request_to_device"), BUTTONS.items())
def test_button_is_pressed_once_by_default(
    stack: Stack, *, button: str, request_to_device: DeviceRequest
) -> None:
    stack.device.reset()

    response = stack.api.post("/api/key", json={"button": button})

    assert response.status_code == 204
    assert stack.device.requests == [request_to_device]


@pytest.mark.parametrize("repeat", [1, 2, 50])
def test_button_is_pressed_repeat_times(stack: Stack, *, repeat: int) -> None:
    stack.device.reset()

    response = stack.api.post("/api/key", json={"button": "down", "repeat": repeat})

    assert response.status_code == 204
    assert stack.device.requests == [_press("dpad_down")] * repeat


@given(repeat=st.integers(max_value=0) | st.integers(min_value=51))
def test_repeat_out_of_range_is_rejected(stack: Stack, *, repeat: int) -> None:
    stack.device.reset()

    response = stack.api.post("/api/key", json={"button": "down", "repeat": repeat})

    assert response.status_code == 422
    assert stack.device.requests == []


@given(button=st.text().filter(lambda text: text not in BUTTONS))
def test_unknown_button_is_rejected(stack: Stack, *, button: str) -> None:
    stack.device.reset()

    response = stack.api.post("/api/key", json={"button": button})

    assert response.status_code == 422
    assert stack.device.requests == []


def test_concurrent_operations_reach_device_one_at_a_time(stack: Stack) -> None:
    stack.device.reset()
    stack.device.reply_seconds = 0.02
    buttons = ["up", "down", "left", "right"]

    with ThreadPoolExecutor(len(buttons)) as pool:
        responses = list(
            pool.map(
                lambda button: stack.api.post(
                    "/api/key", json={"button": button, "repeat": 5}
                ),
                buttons,
            )
        )

    assert [response.status_code for response in responses] == [204] * len(buttons)
    assert stack.device.max_in_flight == 1
    # 別の操作のボタンが、連打の途中に入らない。
    runs = [
        (target, len(list(presses)))
        for target, presses in groupby(
            request.target for request in stack.device.requests
        )
    ]
    assert sorted(runs) == sorted(
        (_press(ACTIONS[button]).target, 5) for button in buttons
    )
