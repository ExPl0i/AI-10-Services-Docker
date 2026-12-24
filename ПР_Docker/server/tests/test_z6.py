"""З6. Настройки из окружения: образ без паролей, одна сборка – разные настройки при запуске."""

import time

import pytest

from conftest import SERVER, build, driver_path, service_image
from testkit import DockerContainer, image_config, run_once

SECRET_WORDS = ("PASSWORD", "DATABASE_URL", "change_me", "zhurnal:")


@pytest.mark.parametrize("service", ["trips", "reports", "gateway"])
def test_image_without_secrets(service):
    service_image(service)
    env = " ".join(image_config(f"zhurnal-test-{service}").get("Env") or [])
    for word in SECRET_WORDS:
        assert word not in env, f"в образе {service} есть настройка с {word}: пароль передают при запуске, а не в ENV"
    text = (SERVER / service / "Dockerfile").read_text(encoding="utf-8")
    assert "change_me" not in text and ".env" not in text.replace(".env.docker", ""), \
        f"{service}/Dockerfile не должен копировать .env или содержать пароль"


@pytest.mark.parametrize("service", ["reports", "gateway"])
def test_reports_and_gateway_not_root(service):
    build(service)
    assert run_once(f"zhurnal-test-{service}", "id", "-u").stdout.strip() != "0", f"{service} работает как root"


def test_gateway_without_database_library():
    build("gateway")
    assert run_once("zhurnal-test-gateway", "python", "-c", "import psycopg").returncode != 0, \
        "шлюзу база не нужна: уберите psycopg из gateway/requirements.txt"


def test_log_level_from_environment():
    build("trips")
    with DockerContainer("zhurnal-test-trips", env={"LOG_LEVEL": "WARNING"}) as quiet, \
            DockerContainer("zhurnal-test-trips", env={"LOG_LEVEL": "INFO"}) as loud:
        quiet.wait_http("/health")
        loud.wait_http("/health")
        time.sleep(0.5)
        assert "GET /health 200" in loud.logs(), "при LOG_LEVEL=INFO в журнале есть строка о каждом запросе"
        assert "GET /health 200" not in quiet.logs(), "при LOG_LEVEL=WARNING строк уровня INFO в журнале нет"


def test_database_url_from_environment():
    build("trips")
    env = {"DATABASE_URL": "postgresql://zhurnal:nothing@127.0.0.1:5999/zhurnal"}    # на этом порту никого нет
    with DockerContainer("zhurnal-test-trips", env=env) as box:
        assert box.wait_http("/health").status_code == 200, "процесс жив и без базы"
        assert box.wait_http("/ready").status_code == 503, "база по адресу из DATABASE_URL недоступна: /ready – 503"


def test_system_through_gateway(gateway_api):
    health = gateway_api.get("/api/health").json()
    assert health["services"]["trips"] == "ok" and health["services"]["reports"] == "ok", health
    assert health["services"]["vision"] == "unavailable", "сервиса vision в тестовой системе нет"
    trip = driver_path(gateway_api, "/api", "Ш001ШШ42")
    assert trip["status"] == "finished"
