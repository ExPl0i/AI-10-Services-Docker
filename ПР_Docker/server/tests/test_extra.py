"""Повышенная сложность: ограничения памяти и процессора контейнера (сервис «Привет»)."""

import time

import httpx
import pytest

from conftest import build
from testkit import DockerContainer

pytestmark = pytest.mark.extra

LIMITS = ["--memory", "128m", "--memory-swap", "128m", "--cpus", "0.5"]


def test_limits_visible_inside():
    build("hello")
    with DockerContainer("zhurnal-test-hello", args=LIMITS) as box:
        response = box.wait_http("/limits")
        assert response.status_code == 200, "напишите /limits в hello/app.py"
        assert response.json() == {"memory_max_mb": 128, "cpus": 0.5}


def test_no_limits_by_default():
    build("hello")
    with DockerContainer("zhurnal-test-hello") as box:
        assert box.wait_http("/limits").json()["memory_max_mb"] is None, "без --memory ограничения нет: max"


def test_eat_within_limit():
    build("hello")
    with DockerContainer("zhurnal-test-hello", args=LIMITS) as box:
        box.wait_http("/")
        response = httpx.get(box.url() + "/eat", params={"mb": 20}, timeout=30)
        assert response.status_code == 200, "в пределах лимита /eat занимает 20 МБ без ошибок"
        assert response.json()["eaten_mb"] == 20


def test_out_of_memory_kills_container():
    build("hello")
    with DockerContainer("zhurnal-test-hello", args=LIMITS) as box:
        box.wait_http("/")
        url = box.url()
        with pytest.raises(httpx.TransportError):
            httpx.get(url + "/eat", params={"mb": 300}, timeout=30)
        state = box.state()
        for _ in range(20):
            if not state["Running"]:
                break
            time.sleep(0.5)
            state = box.state()
        assert state["OOMKilled"] is True, "контейнер должен быть остановлен ядром из-за нехватки памяти"
        assert state["ExitCode"] == 137, "код 137 = 128 + 9: процесс завершен сигналом SIGKILL"
