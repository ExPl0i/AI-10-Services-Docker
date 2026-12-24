"""Готовый модуль: сборка приложения FastAPI для сервиса. Менять его не нужно.

    from common.service import create_app
    app = create_app("trips", title="Сервис поездок", description="...")
    app.include_router(router)

create_app делает то, что одинаково у всех сервисов:
    журнал         строки «время уровень имя сообщение» в окно терминала, подробность – LOG_LEVEL
    X-Request-ID   обработка сквозного идентификатора (request_id.install, задание З6)
    ответ 503      исключение ServiceUnavailable в любом маршруте превращается в ответ
                   503 {"detail": "сервис vision недоступен", "service": "vision"}
    GET /health    «процесс жив»: {"status": "ok", "service": "trips", ...}
"""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from common import request_id
from common.clients import ServiceUnavailable
from config import settings

VERSION = "1.3.0"


def setup_logging() -> None:
    logging.basicConfig(level=settings.log_level.upper(),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s", force=True)


def create_app(service: str, *, title: str, description: str, lifespan=None, health_extra=None) -> FastAPI:
    """Приложение сервиса service. health_extra – функция, которая добавляет поля в ответ /health."""
    setup_logging()
    logger = logging.getLogger(f"zhurnal.{service}")
    app = FastAPI(title=title, version=VERSION, description=description, lifespan=lifespan)
    request_id.install(app, service)

    @app.exception_handler(ServiceUnavailable)
    async def service_unavailable(request: Request, error: ServiceUnavailable):
        logger.warning("%s %s: %s", request.method, request.url.path, error)
        return JSONResponse(status_code=503, content={"detail": error.detail, "service": error.service})

    @app.get("/health", tags=["Служебное"], summary="Процесс жив")
    def health() -> dict:
        return {"status": "ok", "service": service, **(health_extra() if health_extra else {})}

    return app
