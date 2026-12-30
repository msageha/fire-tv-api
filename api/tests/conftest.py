import os
from collections.abc import Iterator

import pytest
from hypothesis import settings

from tests.harness import (
    LOOPBACK_ADDRESSES,
    FakeFireTv,
    Stack,
    api_settings,
    pair,
    run_api,
)

# 1 つの入力が 2 つのプロセスを跨ぐ HTTP の往復で、並列実行の負荷による遅れを入力ごとの失敗にしないため deadline を外す。
settings.register_profile("e2e", deadline=None)
settings.load_profile("e2e")


def pytest_xdist_auto_num_workers() -> int:
    """worker ごとに fake を起動するので、fake に使えるアドレスより増やさない。"""
    return min(len(LOOPBACK_ADDRESSES), os.process_cpu_count() or 1, 4)


@pytest.fixture(scope="session")
def device() -> Iterator[FakeFireTv]:
    """fake の Fire TV (worker ごとに 1 台)。各テストと property の各入力は、最初に ``reset`` を呼ぶ。"""
    with FakeFireTv() as device:
        yield device


@pytest.fixture(scope="session")
def stack(
    *, device: FakeFireTv, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Stack]:
    """
    ペアリング済みの API サーバー (worker ごとに 1 つ) と、その接続先の fake。

    ペアリングの状態を変えるテストは、``run_api`` で専用の API サーバーを起動する。
    """
    directory = tmp_path_factory.mktemp("api")
    settings = api_settings(host=device.address, token_file=directory / "token")
    with run_api(settings, log_path=directory / "uvicorn.log") as api:
        device.reset()
        pair(api)
        yield Stack(device, api)
