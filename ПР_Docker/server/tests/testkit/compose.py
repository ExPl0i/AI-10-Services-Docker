"""Тесты третьего вида: система поднимается командой docker compose up, тест обращается к ней по сети.

Если Docker на компьютере не установлен или не запущен, такие тесты пропускаются с понятным
сообщением (а не падают), остальные тесты работают. Все такие тесты помечаются меткой docker:
    pytest -m docker            только тесты работающей системы
    pytest -m "not docker"      все, кроме них (быстрая проверка без Docker)

Пример теста (файл tests/test_z1.py каркаса Т3.Б1.5):
    import pytest
    from testkit import ComposeProject

    pytestmark = pytest.mark.docker

    @pytest.fixture(scope="module")
    def system():
        project = ComposeProject(".", name="zhurnal_test")
        project.up()
        yield project
        project.down()

    def test_gateway(system):
        response = httpx.get(system.url("gateway", 8000) + "/api/health")
        assert response.status_code == 200
"""

import json
import pathlib
import shutil
import subprocess

import pytest

DOCKER_HINT = ("Docker не найден или не запущен: тест работающей системы пропущен. "
               "Запустите Docker Desktop и проверьте командой docker info.")


def docker_available() -> tuple[bool, str]:
    """(True, версия сервера) или (False, причина)."""
    if shutil.which("docker") is None:
        return False, "команда docker не найдена"
    try:
        result = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                                capture_output=True, text=True, timeout=20, encoding="utf-8")
    except (subprocess.TimeoutExpired, OSError) as error:
        return False, f"docker info не ответил: {error}"
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        return False, lines[-1] if lines else "docker info завершился с ошибкой"
    return True, result.stdout.strip()


def require_docker() -> None:
    """Пропускает тест, если Docker недоступен."""
    ok, reason = docker_available()
    if not ok:
        pytest.skip(f"{DOCKER_HINT} Причина: {reason}")


def _run(args: list[str], cwd=None, timeout: float = 600, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=timeout)
    if check and result.returncode != 0:
        raise RuntimeError(f"команда {' '.join(args)} завершилась с кодом {result.returncode}:\n"
                           f"{result.stdout}\n{result.stderr}")
    return result


def image_size_mb(image: str) -> float:
    """Размер образа в мегабайтах (как его показывает docker image inspect)."""
    require_docker()
    size = _run(["docker", "image", "inspect", "--format", "{{.Size}}", image]).stdout.strip()
    return int(size) / 1024 / 1024


def image_history(image: str) -> list[dict]:
    """Слои образа: команда Dockerfile, которая создала слой, и размер слоя в байтах (Т3.Б1.3, Т3.Б1.4)."""
    require_docker()
    out = _run(["docker", "image", "history", "--no-trunc", "--format", "{{json .}}", image]).stdout
    return [json.loads(line) for line in out.splitlines() if line.strip()]


class ComposeProject:
    """Система из файла compose.yaml в папке folder.

    name   имя проекта Compose; у тестов свое имя, чтобы не задеть систему, которую ученик запустил руками
    files  файлы Compose, если их несколько (например, compose.yaml и compose.test.yaml)
    """

    def __init__(self, folder=".", name: str = "zhurnal_test", files: list[str] | None = None,
                 env_file: str | None = None):
        self.folder = pathlib.Path(folder).resolve()
        self.name = name
        self.files = files or []
        self.env_file = env_file

    def command(self, *args: str) -> list[str]:
        """Полная команда docker compose с именем проекта и файлами (без запуска)."""
        cmd = ["docker", "compose", "-p", self.name]
        for f in self.files:
            cmd += ["-f", f]
        if self.env_file:
            cmd += ["--env-file", self.env_file]
        return cmd + list(args)

    def run(self, *args: str, timeout: float = 600, check: bool = True) -> subprocess.CompletedProcess:
        require_docker()
        return _run(self.command(*args), cwd=self.folder, timeout=timeout, check=check)

    def up(self, *services: str, build: bool = True, wait: bool = True, scale: dict | None = None,
           timeout: float = 600) -> None:
        """docker compose up -d [--build] [--wait]: --wait ждет, пока все проверки здоровья станут healthy."""
        args = ["up", "-d"]
        if build:
            args.append("--build")
        if wait:
            args += ["--wait", "--wait-timeout", str(int(timeout))]
        for service, n in (scale or {}).items():
            args += ["--scale", f"{service}={n}"]
        try:
            self.run(*args, *services, timeout=timeout + 60)
        except RuntimeError as error:
            raise RuntimeError(f"{error}\n--- журналы сервисов ---\n{self.logs()}") from None

    def down(self, volumes: bool = True) -> None:
        """Останавливает и удаляет контейнеры; volumes=True удаляет и тома (данные базы)."""
        self.run("down", "--remove-orphans", *(["-v"] if volumes else []))

    def stop(self, service: str) -> None:
        self.run("stop", service)

    def start(self, service: str) -> None:
        self.run("start", service)

    def kill(self, service: str) -> None:
        """Мгновенная остановка без завершения работы, как при падении (Т3.Б2.3, З5)."""
        self.run("kill", service)

    def port(self, service: str, inner: int, index: int = 1) -> int:
        """Порт на компьютере, на который проброшен порт inner контейнера (docker compose port)."""
        out = self.run("port", "--index", str(index), service, str(inner)).stdout.strip()
        if not out:
            raise RuntimeError(f"порт {inner} сервиса {service} не проброшен наружу")
        return int(out.rsplit(":", 1)[1])

    def url(self, service: str, inner: int = 8000) -> str:
        return f"http://127.0.0.1:{self.port(service, inner)}"

    def exec(self, service: str, *cmd: str, index: int = 1) -> str:
        """Выполняет команду внутри контейнера и возвращает ее вывод (например, exec("trips", "id", "-u"))."""
        return self.run("exec", "-T", "--index", str(index), service, *cmd).stdout.strip()

    def ps(self) -> list[dict]:
        out = self.run("ps", "--all", "--format", "json").stdout
        out = out.strip()
        if not out:
            return []
        if out.startswith("["):
            return json.loads(out)
        return [json.loads(line) for line in out.splitlines()]

    def logs(self, *services: str, tail: int = 50) -> str:
        result = self.run("logs", "--no-color", "--tail", str(tail), *services, check=False)
        return result.stdout + result.stderr
