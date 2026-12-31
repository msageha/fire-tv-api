"""アプリの一覧と起動: GET /api/apps と POST /api/apps/launch。"""

import json

import pytest

from tests.harness import Reply, Stack


def test_only_installed_apps_are_listed_in_device_order(stack: Stack) -> None:
    stack.device.reset()
    # 名前でも ID でも昇順にならない並びにする。
    stack.device.apps = [
        {
            "appId": "com.netflix.ninja",
            "name": "Netflix",
            "isInstalled": True,
            "tvIconArt": "https://m.media-amazon.com/images/I/netflix.png",
            "isShortcutApp": False,
        },
        {"appId": "com.example.shop", "name": "未購入のアプリ", "isInstalled": False},
        {"appId": "com.amazon.cloud9", "name": "Amazon Silk", "isInstalled": True},
    ]

    response = stack.api.get("/api/apps")

    assert response.status_code == 200
    assert response.json() == [
        {
            "app_id": "com.netflix.ninja",
            "name": "Netflix",
            "icon_url": "https://m.media-amazon.com/images/I/netflix.png",
        },
        {"app_id": "com.amazon.cloud9", "name": "Amazon Silk", "icon_url": None},
    ]


@pytest.mark.parametrize(
    "reply",
    [
        Reply(500),
        Reply(200, b"not JSON"),
        Reply(200, b"{}"),
        Reply(200, json.dumps([{"name": "Netflix"}]).encode()),
    ],
    ids=["error", "not JSON", "not a list", "missing ID"],
)
def test_unusable_app_list_is_bad_gateway(stack: Stack, *, reply: Reply) -> None:
    stack.device.reset()
    stack.device.replies["GET /v1/FireTV/appsV2"] = reply

    assert stack.api.get("/api/apps").status_code == 502


def test_app_is_launched_after_waking_device(stack: Stack) -> None:
    stack.device.reset()
    stack.device.asleep = True

    response = stack.api.post("/api/apps/launch", json={"app_id": "com.netflix.ninja"})

    assert response.status_code == 204
    assert stack.device.opened == ("com.netflix.ninja", "")
    wakeup, launch = stack.device.requests
    assert wakeup.target == "POST /v1/FireTV?action=wakeup"
    # 復帰した直後に起動したアプリは、後から出るホーム画面に隠れる。
    assert launch.received_at - wakeup.received_at >= 1.5


@pytest.mark.parametrize(
    "app_id",
    [
        "",
        "netflix",
        "com..ninja",
        ".com.netflix",
        "com.netflix.ninja ",
        "com.netflix.ninja\n",
        # Fire TV に送る URL の path を変えうる文字。
        "com.netflix/../pin.display",
        "com.netflix.ninja?action=home",
        "com.netflix.ninja#x",
        "com.netflix%2fninja.x",
        "com." + "a" * 252,
    ],
)
def test_malformed_app_id_is_rejected(stack: Stack, *, app_id: str) -> None:
    stack.device.reset()

    response = stack.api.post("/api/apps/launch", json={"app_id": app_id})

    assert response.status_code == 422
    assert stack.device.requests == []
