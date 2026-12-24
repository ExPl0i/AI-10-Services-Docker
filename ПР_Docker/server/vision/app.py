"""Сервис vision: приложение. Запуск из папки server:  uvicorn vision.app:app --port 8002

Модель загружается один раз при старте (функция lifespan): uvicorn начинает принимать запросы
только после этого. Адрес /health отвечает «процесс жив», /ready – «модель загружена, можно работать»;
на Т3.Б1.4 по этим двум адресам Docker будет отличать «запустился» от «готов».
"""

from contextlib import asynccontextmanager

import vision
from common.service import create_app
from config import settings
from vision.routes import router


@asynccontextmanager
async def lifespan(app):
    vision.load_model(settings.model_path)
    yield


def health_extra() -> dict:
    return {"model_version": vision.model_version() if vision.model_loaded() else None}


app = create_app(
    "vision",
    title="Бортовой журнал: сервис распознавания",
    description="Снимки с камеры и распознавание дорожных знаков моделью PyTorch.",
    lifespan=lifespan,
    health_extra=health_extra,
)
app.include_router(router)
