"""Сквозной идентификатор запроса X-Request-ID – задание З6.

Один запрос клиента проходит через несколько сервисов: шлюз → trips → vision. Чтобы найти его следы
в журналах всех трех, у запроса есть идентификатор – 32 шестнадцатеричных знака (uuid4().hex).

1. Промежуточный обработчик (middleware) берет идентификатор из заголовка X-Request-ID входящего запроса,
   а если заголовка нет – создает новый. Так поступает и шлюз, и каждый сервис.
2. Идентификатор кладется в переменную контекста current_request_id: ее видит код этого запроса,
   и только этого, даже когда сервер обрабатывает много запросов одновременно.
3. Клиенты из clients.py добавляют заголовок X-Request-ID к каждому вызову соседнего сервиса.
4. Ответ получает тот же заголовок, а журнал – строку «<идентификатор> GET /trips/1 200 12 мс».
"""

import logging
import time
import uuid
from contextvars import ContextVar

from fastapi import FastAPI, Request

REQUEST_ID_HEADER = "X-Request-ID"

current_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def new_request_id() -> str:
    return uuid.uuid4().hex


def valid(request_id: str | None) -> bool:
    """Чужой идентификатор принимается, если он не пустой, не длиннее 64 знаков и состоит из букв, цифр и «-»."""
    return bool(request_id) and len(request_id) <= 64 and all(c.isascii() and (c.isalnum() or c == "-")
                                                              for c in request_id)


def install(app: FastAPI, service: str) -> None:
    """Подключает к приложению обработку X-Request-ID и строку журнала на каждый запрос."""
    logger = logging.getLogger(f"zhurnal.{service}")

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        incoming = request.headers.get(REQUEST_ID_HEADER)
        request_id = incoming if valid(incoming) else new_request_id()
        token = current_request_id.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            current_request_id.reset(token)
        response.headers[REQUEST_ID_HEADER] = request_id
        logger.info("%s %s %s %d %.0f мс", request_id, request.method, request.url.path, response.status_code,
                    (time.perf_counter() - started) * 1000)
        return response
