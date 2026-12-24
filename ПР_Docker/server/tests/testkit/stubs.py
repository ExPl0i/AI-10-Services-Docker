"""Подменный сервис (заглушка) для тестов второго вида: соседний сервис заменяется программой,
которая отвечает так, как нужно тесту, – с задержкой, с ошибкой или с отказом через раз.

Правило ответов задается строкой pattern из букв, она повторяется по кругу:
    "o"     всегда успешно (o – ok)
    "x"     всегда ошибка с кодом status (x – отказ)
    "xxo"   отказ, отказ, успех, отказ, отказ, успех … («отказывает два раза из трех», Т3.Б1.2, З3)
Задержка delay (в секундах) применяется к каждому ответу; ожидание асинхронное, поэтому заглушка
отвечает на одновременные запросы параллельно (это нужно в Т3.Б2.2).

Пример:
    stub = Stub(pattern="xxo", status=503)
    with run_app(stub.app) as url:
        result = retry(lambda: call(url), attempts=3, base_delay=0.01)
    assert stub.count == 3
"""

import asyncio
import itertools
import threading
import time
from dataclasses import dataclass, field

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


@dataclass
class Call:
    """Один запрос к заглушке."""
    at: float                      # time.monotonic() в момент прихода запроса
    method: str
    path: str
    headers: dict = field(default_factory=dict)
    body: bytes = b""


class Stub:
    def __init__(self, name: str = "stub", delay: float = 0.0, pattern: str = "o", status: int = 503,
                 body: dict | None = None):
        self.name = name
        self.calls: list[Call] = []
        self._lock = threading.Lock()
        self.set(delay=delay, pattern=pattern, status=status, body=body)
        self.app = self._make_app()

    def set(self, delay: float | None = None, pattern: str | None = None, status: int | None = None,
            body: dict | None = None) -> None:
        """Меняет поведение заглушки прямо во время теста (например, «сервис починили»)."""
        with self._lock:
            if delay is not None:
                self.delay = delay
            if pattern is not None:
                if not pattern or set(pattern) - {"o", "x"}:
                    raise ValueError("pattern состоит из букв o (успех) и x (отказ)")
                self.pattern = pattern
                self._cycle = itertools.cycle(pattern)
            if status is not None:
                self.status = status
            if body is not None:
                self.body = body
            elif not hasattr(self, "body"):
                self.body = None

    @property
    def count(self) -> int:
        """Сколько запросов пришло."""
        return len(self.calls)

    def gaps(self) -> list[float]:
        """Промежутки между приходами запросов, с. По ним тест проверяет экспоненциальную задержку повторов."""
        times = [c.at for c in self.calls]
        return [b - a for a, b in zip(times, times[1:])]

    def max_concurrent(self) -> int:
        """Сколько запросов обрабатывалось одновременно в самый загруженный момент (Т3.Б2.1, Т3.Б2.2)."""
        return self._max_active

    def _make_app(self) -> FastAPI:
        app = FastAPI(title=f"Заглушка {self.name}")
        self._active = self._max_active = 0

        @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
        async def handle(path: str, request: Request):
            body = await request.body()
            with self._lock:
                self.calls.append(Call(time.monotonic(), request.method, "/" + path, dict(request.headers), body))
                ok = next(self._cycle) == "o"
                delay, status, answer = self.delay, self.status, self.body
                self._active += 1
                self._max_active = max(self._max_active, self._active)
            try:
                if delay:
                    await asyncio.sleep(delay)
            finally:
                with self._lock:
                    self._active -= 1
            headers = {"X-Stub": self.name}
            request_id = request.headers.get("x-request-id")
            if request_id:
                headers["X-Request-ID"] = request_id
            if not ok:
                return JSONResponse({"detail": f"{self.name}: отказ по правилу заглушки"}, status_code=status,
                                    headers=headers)
            return JSONResponse(answer if answer is not None else {"stub": self.name, "path": "/" + path},
                                headers=headers)

        return app
