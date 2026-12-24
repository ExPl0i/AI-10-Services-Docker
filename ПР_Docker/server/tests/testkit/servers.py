"""Запуск сервисов для тестов: в фоновом потоке этого же процесса или отдельным процессом.

run_app(app)              приложение ASGI (FastAPI) на свободном порту в фоновом потоке; удобно для подменных
                          сервисов и для шлюза, которому нужны настоящие сетевые вызовы
run_process("main:app")   сервис отдельным процессом uvicorn, как его запускает ученик (Т3.Б1.2, З1);
                          процесс можно остановить посреди теста, чтобы проверить поведение соседей
free_port()               номер свободного порта; если на нем никого не запускать, получится «остановленный сервис»
"""

import contextlib
import os
import pathlib
import socket
import subprocess
import sys
import threading
import time

import httpx
import uvicorn


def free_port() -> int:
    """Свободный порт TCP на 127.0.0.1 (система выдает его сама при привязке к порту 0)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_http(url: str, timeout: float = 20.0, expect: int | None = 200) -> httpx.Response:
    """Ждет, пока адрес начнет отвечать (и, если задано, отвечать кодом expect). Возвращает последний ответ."""
    deadline = time.monotonic() + timeout
    last_error = "нет ответа"
    while time.monotonic() < deadline:
        try:
            response = httpx.get(url, timeout=2.0)
            if expect is None or response.status_code == expect:
                return response
            last_error = f"код ответа {response.status_code}"
        except httpx.HTTPError as error:
            last_error = type(error).__name__
        time.sleep(0.1)
    raise TimeoutError(f"{url} не ответил за {timeout:.0f} с ({last_error})")


@contextlib.contextmanager
def run_app(app, port: int | None = None, host: str = "127.0.0.1"):
    """Запускает приложение в фоновом потоке и возвращает базовый адрес вида http://127.0.0.1:порт.

    Пример:
        with run_app(Stub(delay=5).app) as url:
            ...  # клиент сервиса обращается к url
    """
    port = port or free_port()
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            raise RuntimeError(f"приложение не запустилось на порту {port}")
        time.sleep(0.02)
    try:
        yield f"http://{host}:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)


class ServiceProcess:
    """Сервис, запущенный отдельным процессом uvicorn. Создается функцией run_process."""

    def __init__(self, process: subprocess.Popen, url: str, log_path: pathlib.Path):
        self.process, self.url, self.log_path = process, url, log_path

    def stop(self) -> None:
        """Останавливает процесс, как будто сервис упал (на Windows и Linux одинаково).
        На Windows python.exe виртуального окружения запускает настоящий Python дочерним процессом,
        поэтому останавливается все дерево процессов (taskkill /T), а не только первый."""
        if self.process.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True)
            else:
                self.process.kill()
            self.process.wait(timeout=10)

    def log(self) -> str:
        """Все, что сервис напечатал (пригодится в сообщении об ошибке теста)."""
        return self.log_path.read_text(encoding="utf-8", errors="replace") if self.log_path.exists() else ""


@contextlib.contextmanager
def run_process(target: str, cwd=".", port: int | None = None, env: dict | None = None,
                health: str = "/health", timeout: float = 30.0):
    """Запускает «python -m uvicorn target --port …» в папке cwd и ждет ответа 200 на адрес health.

    target   приложение в виде «модуль:объект», например «trips.main:app»
    env      дополнительные переменные окружения (адреса соседних сервисов, строка подключения к базе)
    Возвращает ServiceProcess: у него есть url, stop() и log().
    """
    port = port or free_port()
    cwd = pathlib.Path(cwd).resolve()
    log_path = cwd / f".service_{port}.log"
    environment = {**os.environ, "PYTHONUTF8": "1", **(env or {})}
    with open(log_path, "w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", target, "--host", "127.0.0.1", "--port", str(port)],
            cwd=cwd, env=environment, stdout=log, stderr=subprocess.STDOUT,
        )
    service = ServiceProcess(process, f"http://127.0.0.1:{port}", log_path)
    try:
        wait_started(service, target, health, timeout)
        yield service
    finally:
        service.stop()
        remove_log(log_path)


def wait_started(service: ServiceProcess, target: str, health: str, timeout: float) -> None:
    """Ждет ответа 200 на адрес health. Если процесс завершился сам (ошибка в коде, занят порт),
    сразу сообщает об этом и показывает вывод сервиса, а не ждет до конца тайм-аута."""
    deadline = time.monotonic() + timeout
    while True:
        if service.process.poll() is not None:
            raise RuntimeError(f"сервис {target} не запустился: процесс завершился с кодом "
                               f"{service.process.returncode}\n--- вывод сервиса ---\n{service.log()}")
        try:
            wait_http(service.url + health, timeout=1.0)
            return
        except TimeoutError as error:
            if time.monotonic() >= deadline:
                service.stop()
                raise RuntimeError(f"сервис {target} не запустился за {timeout:.0f} с: {error}\n"
                                   f"--- вывод сервиса ---\n{service.log()}") from None


def remove_log(log_path: pathlib.Path) -> None:
    """Удаляет журнал процесса. На Windows файл бывает занят еще долю секунды после остановки процесса."""
    for _ in range(20):
        try:
            log_path.unlink(missing_ok=True)
            return
        except PermissionError:
            time.sleep(0.1)
