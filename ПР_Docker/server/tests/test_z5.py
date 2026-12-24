"""З5. Сервис в контейнере работает от имени обычного пользователя."""

from conftest import build
from testkit import image_config, run_once


def test_user_in_image():
    build("trips")
    user = image_config("zhurnal-test-trips").get("User", "")
    assert user not in ("", "root", "0", "0:0"), "в trips/Dockerfile нет инструкции USER: сервис работает как root"


def test_uid_is_not_zero():
    build("trips")
    uid = run_once("zhurnal-test-trips", "id", "-u").stdout.strip()
    assert uid and uid != "0", f"id -u в контейнере дает {uid}: процесс работает с правами администратора"


def test_running_service_is_not_root(system, trips_api):
    result = system.run("exec", "-T", "trips", "id", "-u")
    assert result.stdout.strip() != "0", "запущенный сервис работает как root"
    assert trips_api.get("/health").status_code == 200, "от имени обычного пользователя сервис тоже должен работать"


def test_code_belongs_to_root():
    build("trips")
    owner = run_once("zhurnal-test-trips", "stat", "-c", "%U", "/app/trips/routes.py").stdout.strip()
    assert owner == "root", (f"код сервиса принадлежит пользователю {owner}: копируйте код без --chown, "
                             "пусть файлы принадлежат root, а сервис их только читает")
