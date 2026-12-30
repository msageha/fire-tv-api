"""文字入力: POST /api/keyboard。"""

import pytest
from hypothesis import given, strategies as st

from tests.harness import Reply, Stack

STATE = "GET /v1/FireTV/keyboard"


@given(text=st.text(max_size=1000), current=st.sampled_from(["", "前の文字"]))
def test_text_replaces_content_of_open_field(
    stack: Stack, *, text: str, current: str
) -> None:
    stack.device.reset()
    stack.device.text_field = current

    response = stack.api.post("/api/keyboard", json={"text": text})

    assert response.status_code == 204
    assert stack.device.text_field == text


@pytest.mark.parametrize(("length", "status"), [(1000, 204), (1001, 422)])
def test_text_length_is_limited(stack: Stack, *, length: int, status: int) -> None:
    stack.device.reset()
    stack.device.text_field = ""
    text = "あ" * length

    response = stack.api.post("/api/keyboard", json={"text": text})

    assert response.status_code == status
    assert stack.device.text_field == (text if status == 204 else "")


def test_closed_field_is_conflict(stack: Stack) -> None:
    stack.device.reset()

    response = stack.api.post("/api/keyboard", json={"text": "a"})

    assert (response.status_code, response.json()["code"]) == (409, "keyboard_closed")


@pytest.mark.parametrize(
    "reply", [Reply(500), Reply(200, b"not JSON")], ids=["error", "not JSON"]
)
def test_unusable_field_state_is_bad_gateway(stack: Stack, *, reply: Reply) -> None:
    stack.device.reset()
    stack.device.replies[STATE] = reply

    response = stack.api.post("/api/keyboard", json={"text": "a"})

    assert response.status_code == 502
