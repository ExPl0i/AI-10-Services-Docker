"""Общие помощники тестов Т3.Б1.3. Ученику менять этот файл не нужно.

Все тесты занятия – тесты работающей системы (метка docker): они собирают образы и запускают контейнеры.
Если Docker не запущен, тесты пропускаются с подсказкой. Имена образов и контейнеров у тестов начинаются
с zhurnal-test-, проект Compose называется zhurnal_test: то, что ученик собрал и запустил руками, тесты не трогают.
"""

import pathlib
import shutil

import httpx
import pytest

from testkit import ComposeProject, docker_build, image_config, run_once

SERVER = pathlib.Path(__file__).resolve().parents[1]
BASE_IMAGE = "python:3.12.16-slim"
SERVICES = ("trips", "reports", "gateway")

_built: dict[str, object] = {}


def pytest_collection_modifyitems(items):
    for item in items:
        item.add_marker(pytest.mark.docker)


def build(name: str):
    """Образ zhurnal-test-<name> из Dockerfile ученика; собирается один раз за запуск pytest.
    hello – из папки hello, сервисы – из папки server с -f <сервис>/Dockerfile."""
    if name not in _built:
        if name == "hello":
            dockerfile = SERVER / "hello" / "Dockerfile"
            assert dockerfile.is_file(), "нет файла hello/Dockerfile (задание З1)"
            _built[name] = docker_build(SERVER / "hello", "zhurnal-test-hello")
        else:
            dockerfile = SERVER / name / "Dockerfile"
            assert dockerfile.is_file(), f"нет файла {name}/Dockerfile"
            _built[name] = docker_build(SERVER, f"zhurnal-test-{name}", f"{name}/Dockerfile")
    return _built[name]


_checked: set[str] = set()


def service_image(name: str):
    """Образ сервиса, который действительно запускает сервис: в нем есть FastAPI и Uvicorn, а CMD запускает uvicorn.
    Без этой проверки пустой образ «проходил» бы тесты размера и секретов, ничего не делая."""
    result = build(name)
    if name not in _checked:
        cmd = " ".join(image_config(f"zhurnal-test-{name}").get("Cmd") or [])
        assert "uvicorn" in cmd, f"образ {name} не запускает сервис: допишите {name}/Dockerfile до CMD с uvicorn"
        libraries = run_once(f"zhurnal-test-{name}", "python", "-c", "import fastapi, uvicorn")
        assert libraries.returncode == 0, f"в образе {name} нет FastAPI или Uvicorn: допишите RUN pip install"
        _checked.add(name)
    return result


def copy_server(target: pathlib.Path) -> pathlib.Path:
    """Копия папки server без виртуального окружения и кэшей: на ней тесты меняют файлы, не трогая работу ученика."""
    ignore = shutil.ignore_patterns(".venv", "venv", "__pycache__", ".pytest_cache", ".git", "*.log")
    return pathlib.Path(shutil.copytree(SERVER, target / "server", ignore=ignore))


@pytest.fixture(scope="session")
def system():
    """Тестовая система из tests/compose.test.yaml: база в памяти и контейнеры сервисов. Сервисы поднимаются
    по мере надобности (system.up("trips")), в конце запуска pytest все удаляется (down -v)."""
    project = ComposeProject(SERVER, name="zhurnal_test", files=["tests/compose.test.yaml"])
    project.run("down", "-v", "--remove-orphans", check=False)
    yield project
    project.down()


@pytest.fixture(scope="session")
def trips_api(system):
    """Сервис поездок в контейнере с пустыми таблицами. Таблицы создает сам контейнер: python db.py reset-db."""
    system.up("db", "vision", "trips")
    result = system.run("exec", "-T", "trips", "python", "db.py", "reset-db", check=False)
    assert result.returncode == 0, f"контейнер trips не смог создать таблицы:\n{result.stdout}\n{result.stderr}"
    return httpx.Client(base_url=system.url("trips"), timeout=30)


@pytest.fixture(scope="session")
def gateway_api(system, trips_api):
    """Шлюз, поездки и отчеты в контейнерах."""
    system.up("reports", "gateway")
    result = system.run("exec", "-T", "reports", "python", "db.py", "init-db", check=False)
    assert result.returncode == 0, f"контейнер reports не смог создать таблицы:\n{result.stdout}\n{result.stderr}"
    return httpx.Client(base_url=system.url("gateway"), timeout=30)


def driver_path(api: httpx.Client, prefix: str, plate: str) -> dict:
    """Путь водителя: автомобиль, поездка, завершение. Возвращает завершенную поездку."""
    car = api.post(f"{prefix}/cars", json={"plate": plate})
    assert car.status_code == 201, car.text
    trip = api.post(f"{prefix}/trips", json={"car_id": car.json()["id"]})
    assert trip.status_code == 201, trip.text
    shown = api.get(f"{prefix}/trips/{trip.json()['id']}")
    assert shown.status_code == 200, shown.text
    assert shown.json()["car_plate"] == plate
    assert shown.json()["frames_count"] is None, "сервиса vision в тестовой системе нет: frames_count = null"
    finished = api.post(f"{prefix}/trips/{trip.json()['id']}/finish", json={"distance_km": 12.5})
    assert finished.status_code == 200, finished.text
    return finished.json()
