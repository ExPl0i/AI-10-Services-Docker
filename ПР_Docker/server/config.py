"""Готовый модуль: настройки всех сервисов «Бортового журнала». Менять его не нужно.

Настройки читаются из файла .env (образец – .env.example); переменные окружения важнее файла.
Так один и тот же код работает и на компьютере ученика (адреса 127.0.0.1:8001…8003), и в Docker
на следующих занятиях (адреса http://trips:8000 и т. д. задаются переменными окружения).

    from config import settings
    settings.trips_url          # "http://127.0.0.1:8001"
"""

import pathlib

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = pathlib.Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(description="Строка подключения к рабочей базе zhurnal")
    test_database_url: str = Field(default="", description="Строка подключения к тестовой базе zhurnal_test")
    model_path: pathlib.Path = Field(default=BASE_DIR / "model" / "sign_cnn.pt", description="Файл весов модели")

    trips_url: str = Field(default="http://127.0.0.1:8001", description="Адрес сервиса поездок")
    vision_url: str = Field(default="http://127.0.0.1:8002", description="Адрес сервиса распознавания")
    reports_url: str = Field(default="http://127.0.0.1:8003", description="Адрес сервиса отчетов")
    request_timeout: float = Field(default=5.0, gt=0, description="Тайм-аут ответа сервиса для шлюза, с")
    log_level: str = Field(default="INFO", description="Подробность журнала: DEBUG, INFO, WARNING")


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        missing = ", ".join(str(e["loc"][0]).upper() for e in error.errors())
        raise RuntimeError(f"Не заданы настройки {missing}. Скопируйте .env.example в .env "
                           "и впишите в строки подключения свой пароль.") from None


settings = load_settings()
