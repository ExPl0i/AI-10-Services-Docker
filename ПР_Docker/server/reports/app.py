"""Сервис reports: приложение. Запуск из папки server:  uvicorn reports.app:app --port 8003"""

from common.service import create_app
from reports.routes import router

app = create_app(
    "reports",
    title="Бортовой журнал: сервис отчетов",
    description="Отчеты по завершенным поездкам. Данные для отчета – от сервисов trips и vision.",
)
app.include_router(router)
