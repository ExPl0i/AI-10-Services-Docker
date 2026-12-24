"""З2. Dockerfile сервиса поездок: сервис в контейнере работает с базой в соседнем контейнере."""

import re

from conftest import SERVER, build, driver_path, service_image
from testkit import run_once

NEEDED = ("fastapi", "uvicorn", "httpx", "pydantic-settings", "psycopg")
NOT_NEEDED = ("torch", "numpy", "pillow")


def requirement_names(path):
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.append(re.split(r"[\[=<>~! ]", line, maxsplit=1)[0].lower())
    return names


def test_requirements_of_trips():
    path = SERVER / "trips" / "requirements.txt"
    assert path.is_file(), "создайте trips/requirements.txt – библиотеки только сервиса поездок"
    names = requirement_names(path)
    for name in NEEDED:
        assert name in names, f"сервису поездок нужна библиотека {name}: добавьте ее в trips/requirements.txt"
    for name in NOT_NEEDED:
        assert name not in names, f"{name} сервису поездок не нужна: она только увеличит образ"


def test_image_builds():
    service_image("trips")


def test_image_has_only_trips_libraries():
    build("trips")
    assert run_once("zhurnal-test-trips", "python", "-c", "import psycopg, fastapi").returncode == 0, \
        "в образе нет psycopg или fastapi: проверьте RUN pip install -r trips/requirements.txt"
    assert run_once("zhurnal-test-trips", "python", "-c", "import torch").returncode != 0, \
        "в образе сервиса поездок оказался PyTorch: устанавливайте trips/requirements.txt, а не общий requirements.txt"


def test_health_in_container(trips_api):
    response = trips_api.get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "trips"


def test_ready_database_in_neighbour_container(trips_api):
    response = trips_api.get("/ready")
    assert response.status_code == 200, f"сервис не достучался до базы в контейнере db: {response.text}"


def test_driver_path(trips_api):
    trip = driver_path(trips_api, "", "Т001ТТ42")
    assert trip["status"] == "finished", "поездка завершается, даже если сервиса отчетов нет"
