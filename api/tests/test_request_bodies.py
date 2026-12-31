"""要求の本文の検査: 形の誤った本文は、値を JSON の応答に書けなくても 422 で断る。"""

import pytest

from tests.harness import Stack

PATHS = [
    "/api/pairing/verify",
    "/api/key",
    "/api/keyboard",
    "/api/apps/launch",
    "/api/links/open",
]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    "body",
    [
        "",
        "{",
        "{}",
        "[]",
        # Python の json は受け付けるが、JSON では表せない数。
        "NaN",
        '{"unknown": Infinity}',
        # UTF-8 で表せない、対になっていない surrogate。
        r'"\ud800"',
        r'{"pin": "\ud800", "button": "\ud800", "text": "\ud800", "app_id": "\ud800", "url": "\ud800"}',
    ],
)
def test_malformed_body_is_rejected(stack: Stack, *, path: str, body: str) -> None:
    stack.device.reset()

    response = stack.api.post(
        path,
        content=body,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert stack.device.requests == []
