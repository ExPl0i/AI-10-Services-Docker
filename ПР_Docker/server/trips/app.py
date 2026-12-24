"""Сервис trips: приложение. Запуск из папки server:  uvicorn trips.app:app --port 8001"""

from common.service import create_app
from trips.routes import router

app = create_app(
    "trips",
    title="Бортовой журнал: сервис поездок",
    description="Автомобили и поездки. Снимки поездки знает сервис vision, отчеты – сервис reports.",
)
app.include_router(router)
