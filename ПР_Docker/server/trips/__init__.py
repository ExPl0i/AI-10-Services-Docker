"""Сервис trips: автомобили и поездки (порт 8001).

Данные сервиса: таблицы cars, trips, idempotency_keys в схеме trips.
Части: app.py (приложение), routes.py (адреса /cars, /trips).

В Т3.Б1.1 интерфейсом модуля были функции из __all__. Теперь интерфейс сервиса – его адреса
и модели ответов: контракт виден на http://127.0.0.1:8001/docs. Другие сервисы этот пакет
не импортируют, они обращаются к нему по сети через TripsClient из common/clients.py.

Запуск из папки server:  uvicorn trips.app:app --port 8001
"""

from db import connect

TRIP_COLUMNS = """t.id, t.car_id, c.plate AS car_plate, t.status, t.started_at, t.finished_at,
                  t.distance_km::float AS distance_km, t.note"""


def get_trip(trip_id: int) -> dict | None:
    """Поездка с номером автомобиля или None, если такой поездки нет. Только для кода этого сервиса."""
    with connect("trips") as conn:
        return conn.execute(
            f"SELECT {TRIP_COLUMNS} FROM trips t JOIN cars c ON c.id = t.car_id WHERE t.id = %s", [trip_id]
        ).fetchone()
