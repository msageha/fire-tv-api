"""動画と作品を開く: POST /api/links/open。"""

import pytest
from hypothesis import given, strategies as st

from tests.harness import DIAL_PORT, REMOTE_PORT, Reply, Stack

VIDEO = ("YouTube", "v=aqz-KE-bpKQ")
TITLE = ("Netflix", "m=https://www.netflix.com/title/80057281&source_type=4")


@pytest.mark.parametrize(
    ("url", "opened"),
    [
        ("https://www.youtube.com/watch?v=aqz-KE-bpKQ&t=10s", VIDEO),
        ("https://youtube.com/shorts/aqz-KE-bpKQ", VIDEO),
        ("https://www.youtube.com/live/aqz-KE-bpKQ?feature=share", VIDEO),
        ("https://youtu.be/aqz-KE-bpKQ?si=x", VIDEO),
        ("https://www.netflix.com/title/80057281", TITLE),
        ("https://www.netflix.com/watch/80057281?trackId=1", TITLE),
        ("https://www.netflix.com/browse?jbv=80057281", TITLE),
        ("https://www.netflix.com/jp/title/80057281", TITLE),
    ],
)
def test_link_is_opened_after_waking_device(
    stack: Stack, *, url: str, opened: tuple[str, str]
) -> None:
    stack.device.reset()
    stack.device.asleep = True

    response = stack.api.post("/api/links/open", json={"url": url})

    assert response.status_code == 204
    assert stack.device.opened == opened
    wakeup, launch = stack.device.requests
    assert wakeup.target == "POST /v1/FireTV?action=wakeup"
    # 復帰した直後に起動したアプリは、後から出るホーム画面に隠れる。
    assert launch.received_at - wakeup.received_at >= 1.5


@pytest.mark.parametrize(
    "url",
    [
        "https://www.primevideo.com/detail/B0AAAAAAAA",
        "https://example.com/watch?v=aqz-KE-bpKQ",
        "https://youtube.com.attacker.example/watch?v=aqz-KE-bpKQ",
        "https://www.youtube.com/",
        "https://www.youtube.com/watch",
        "https://www.youtube.com/watch?v=short",
        # アプリに渡す本文に、別の値を足そうとする ID。
        "https://www.youtube.com/watch?v=aqz-KE-bpKQ%26x%3D1",
        "https://www.netflix.com/title/80057281%26x%3D1",
        "https://www.netflix.com/title/abc",
        "https://www.netflix.com/browse",
        "https://[",
        "aqz-KE-bpKQ",
        "",
    ],
)
def test_unsupported_link_is_rejected(stack: Stack, *, url: str) -> None:
    stack.device.reset()

    response = stack.api.post("/api/links/open", json={"url": url})

    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert error["loc"] == ["body", "url"]
    assert stack.device.requests == []


@given(
    url=st.text(max_size=2000)
    | st.builds(
        "https://{}{}".format,
        st.text(max_size=30) | st.sampled_from(["www.youtube.com/", "youtu.be/"]),
        # path が、どのアプリの ID にも使わない文字で終わるようにする。
        st.text(st.characters(codec="utf-8", exclude_characters="?#"), max_size=30).map(
            "{}!".format
        ),
    )
)
def test_any_other_text_is_rejected(stack: Stack, *, url: str) -> None:
    stack.device.reset()

    response = stack.api.post("/api/links/open", json={"url": url})

    assert response.status_code == 422
    assert stack.device.requests == []


def test_app_that_does_not_accept_link_is_bad_gateway(stack: Stack) -> None:
    stack.device.reset()
    # DIAL は、名前を登録していないアプリに 404 を返す。
    stack.device.replies["POST /apps/Netflix"] = Reply(404)

    response = stack.api.post(
        "/api/links/open", json={"url": "https://www.netflix.com/title/80057281"}
    )

    assert response.status_code == 502
    assert [request.port for request in stack.device.requests] == [
        REMOTE_PORT,
        DIAL_PORT,
    ]
