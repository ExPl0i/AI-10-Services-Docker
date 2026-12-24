"""З1. Первый образ: сервис «Привет» в контейнере."""

from conftest import SERVER, build
from testkit import DockerContainer, image_config


def test_dockerfile_exists():
    assert (SERVER / "hello" / "Dockerfile").is_file(), "создайте файл hello/Dockerfile (имя без расширения)"


def test_image_builds():
    result = build("hello")
    assert result.steps(), "в выводе сборки нет шагов Dockerfile"


def test_image_has_cmd_and_port():
    build("hello")
    config = image_config("zhurnal-test-hello")
    assert config.get("Cmd") and "uvicorn" in " ".join(config["Cmd"]), \
        'в Dockerfile нет команды запуска CMD ["uvicorn", "app:app", ...]'
    assert "8000/tcp" in (config.get("ExposedPorts") or {}), "объявите порт сервиса: EXPOSE 8000"


def test_answers_on_published_port():
    build("hello")
    with DockerContainer("zhurnal-test-hello") as box:
        response = box.wait_http("/")
        assert response.status_code == 200
        assert response.json()["message"] == "Привет из контейнера!"


def test_container_is_linux_with_python_312():
    build("hello")
    with DockerContainer("zhurnal-test-hello") as box:
        body = box.wait_http("/").json()
    assert body["system"] == "Linux", "внутри контейнера всегда Linux, даже на компьютере с Windows"
    assert body["python"].startswith("3.12."), "Python в контейнере берется из базового образа python:3.12.16-slim"


def test_hostname_is_container_id():
    build("hello")
    with DockerContainer("zhurnal-test-hello") as box:
        body = box.wait_http("/").json()
        container_id = box.inspect()["Id"]
    assert container_id.startswith(body["hostname"]), \
        "имя компьютера внутри контейнера – начало номера контейнера: у контейнера своя изоляция"


def test_two_containers_from_one_image():
    build("hello")
    with DockerContainer("zhurnal-test-hello") as first, DockerContainer("zhurnal-test-hello") as second:
        a, b = first.wait_http("/").json(), second.wait_http("/").json()
        assert first.port() != second.port()
    assert a["hostname"] != b["hostname"], "один образ – много контейнеров, у каждого свое имя и свой порт"
