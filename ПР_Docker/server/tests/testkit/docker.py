"""Тесты третьего вида без Compose: сборка образа и запуск одного контейнера (Т3.Б1.3, Т3.Б1.4).

    from testkit import DockerContainer, docker_build

    result = docker_build("hello", "zhurnal-test-hello")          # docker build --progress=plain
    result.cached("RUN pip install")                              # взят ли этот шаг из кэша
    with DockerContainer("zhurnal-test-hello") as box:             # docker run -d -p 127.0.0.1::8000
        box.wait_http("/")
        httpx.get(box.url() + "/")

Если Docker недоступен, тест пропускается (require_docker), как и тесты с ComposeProject.
Имена образов и контейнеров у тестов начинаются с zhurnal-test-, чтобы не задеть то, что ученик собрал руками.
"""

import json
import os
import pathlib
import re
import subprocess
import time
import uuid

import httpx

from testkit.compose import _run, require_docker

PIP_ARGS = ("PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_TRUSTED_HOST")
STEP = re.compile(r"^#(\d+) \[([^\]]*)\] (.+)$")


class BuildResult:
    """Итог docker build: вывод сборки (--progress=plain), время в секундах, имя образа."""

    def __init__(self, image: str, output: str, seconds: float):
        self.image, self.output, self.seconds = image, output, seconds

    def steps(self) -> list[tuple[str, bool]]:
        """Шаги Dockerfile в порядке файла: (инструкция, взята ли из кэша). Шаг FROM из кэша не берется
        (Docker только проверяет базовый образ), поэтому он всегда отмечен как выполненный."""
        lines = self.output.splitlines()
        cached = {m.group(1) for line in lines if (m := re.match(r"^#(\d+) CACHED$", line))}
        found, seen = [], set()
        for line in lines:
            m = STEP.match(line)
            if m and m.group(1) not in seen and not m.group(3).startswith(("load ", "internal ")):
                seen.add(m.group(1))
                place = re.search(r"(\d+)/\d+", m.group(2))     # [3/8] или [stage 3/8]: номер шага в файле
                found.append((int(place.group(1)) if place else 0, m.group(3), m.group(1) in cached))
        return [(step, was_cached) for _, step, was_cached in sorted(found, key=lambda item: item[0])]

    def cached(self, text: str) -> bool | None:
        """Взят ли из кэша шаг, в инструкции которого есть text; None – такого шага нет."""
        for instruction, was_cached in self.steps():
            if text in instruction:
                return was_cached
        return None

    def tail(self, n: int = 40) -> str:
        return "\n".join(self.output.splitlines()[-n:])


def docker_build(context, tag: str, dockerfile: str | None = None, *, build_args: dict | None = None,
                 dockerfile_text: str | None = None, no_cache: bool = False, timeout: float = 900) -> BuildResult:
    """docker build --progress=plain -t tag [-f dockerfile] context.

    dockerfile – путь к Dockerfile относительно context (как -f в команде, запущенной из папки context);
    dockerfile_text – текст Dockerfile вместо файла (передается через -f -).
    Если в окружении заданы PIP_INDEX_URL, PIP_EXTRA_INDEX_URL, PIP_TRUSTED_HOST, они передаются как --build-arg.
    Ошибка сборки – исключение AssertionError с последними строками вывода: тест краснеет с понятной причиной."""
    require_docker()
    context = pathlib.Path(context).resolve()
    args = ["docker", "build", "--progress=plain", "-t", tag]
    if dockerfile_text is not None:
        args += ["-f", "-"]
    elif dockerfile:
        args += ["-f", dockerfile]
    # школьное зеркало PyPI: переменные PIP_* из окружения передаются в Dockerfile, где объявлены строкой ARG
    args_map = {name: os.environ[name] for name in PIP_ARGS if os.environ.get(name)}
    args_map.update(build_args or {})
    for key, value in args_map.items():
        args += ["--build-arg", f"{key}={value}"]
    if no_cache:
        args.append("--no-cache")
    args.append(".")
    started = time.monotonic()
    result = subprocess.run(args, cwd=context, input=dockerfile_text, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=timeout)
    output = (result.stdout or "") + (result.stderr or "")
    built = BuildResult(tag, output, time.monotonic() - started)
    if result.returncode != 0:
        raise AssertionError(f"образ {tag} не собрался (docker build, код {result.returncode}). "
                             f"Последние строки сборки:\n{built.tail()}")
    return built


def remove_image(tag: str) -> None:
    """Удаляет образ, если он есть (ошибки не важны)."""
    require_docker()
    _run(["docker", "image", "rm", "-f", tag], check=False)


def run_once(image: str, *cmd: str, args: tuple = (), timeout: float = 120) -> subprocess.CompletedProcess:
    """docker run --rm [args] image cmd...: выполнить команду в новом контейнере и вернуть результат."""
    require_docker()
    return _run(["docker", "run", "--rm", *args, image, *cmd], timeout=timeout, check=False)


class DockerContainer:
    """Один контейнер из образа image, запущенный в фоне (docker run -d).

    ports    порты контейнера, которые пробросить на случайные свободные порты компьютера (127.0.0.1)
    env      переменные окружения (-e)
    args     другие параметры docker run: ["--memory", "128m"], ["--network", "zhurnal_test"]
    command  команда вместо CMD образа
    """

    def __init__(self, image: str, *, ports=(8000,), env: dict | None = None, args=(), command=(),
                 name: str | None = None):
        self.image, self.ports, self.env = image, tuple(ports), dict(env or {})
        self.args, self.command = list(args), list(command)
        self.name = name or f"zhurnal-test-{uuid.uuid4().hex[:8]}"

    def start(self) -> "DockerContainer":
        require_docker()
        cmd = ["docker", "run", "-d", "--name", self.name]
        for port in self.ports:
            cmd += ["-p", f"127.0.0.1::{port}"]
        for key, value in self.env.items():
            cmd += ["-e", f"{key}={value}"]
        _run(cmd + self.args + [self.image] + self.command, timeout=120)
        return self

    def __enter__(self) -> "DockerContainer":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.remove()

    def remove(self) -> None:
        _run(["docker", "rm", "-f", self.name], check=False)

    def port(self, inner: int = 8000) -> int:
        out = _run(["docker", "port", self.name, str(inner)], check=False).stdout.strip().splitlines()
        if not out:
            raise AssertionError(f"порт {inner} контейнера не проброшен наружу (контейнер остановлен?)\n{self.logs()}")
        return int(out[0].rsplit(":", 1)[1])

    def url(self, inner: int = 8000) -> str:
        return f"http://127.0.0.1:{self.port(inner)}"

    def inspect(self) -> dict:
        out = _run(["docker", "inspect", self.name]).stdout
        return json.loads(out)[0]

    def state(self) -> dict:
        """Состояние контейнера: Running, ExitCode, OOMKilled и другие поля docker inspect."""
        return self.inspect()["State"]

    def logs(self, tail: int = 60) -> str:
        result = _run(["docker", "logs", "--tail", str(tail), self.name], check=False)
        return (result.stdout or "") + (result.stderr or "")

    def exec(self, *cmd: str) -> subprocess.CompletedProcess:
        return _run(["docker", "exec", self.name, *cmd], check=False)

    def wait_http(self, path: str = "/", timeout: float = 30, inner: int = 8000) -> httpx.Response:
        """Ждет, пока сервис в контейнере ответит на path (любым кодом). Не дождался – AssertionError с журналом."""
        deadline, last = time.monotonic() + timeout, "нет ответа"
        while time.monotonic() < deadline:
            if not self.state().get("Running"):
                raise AssertionError(f"контейнер завершился с кодом {self.state().get('ExitCode')}. "
                                     f"Журнал контейнера:\n{self.logs()}")
            try:
                return httpx.get(self.url(inner) + path, timeout=3)
            except (httpx.TransportError, AssertionError) as error:
                last = f"{type(error).__name__}: {error}"
            time.sleep(0.5)
        raise AssertionError(f"сервис в контейнере не ответил на {path} за {timeout} с ({last}). "
                             f"Журнал контейнера:\n{self.logs()}")


def image_config(image: str) -> dict:
    """Раздел Config образа: User, Env, Cmd, ExposedPorts, WorkingDir."""
    require_docker()
    out = _run(["docker", "image", "inspect", image]).stdout
    return json.loads(out)[0]["Config"]
