-- Сервис reports: схема reports и права роли reports_svc. Выполняется командой python db.py init-db.

CREATE SCHEMA IF NOT EXISTS reports;

-- Отчеты по завершенным поездкам: один на поездку. trip_id без внешнего ключа (поездки в схеме trips);
-- номер автомобиля и расстояние – копии: отчет строится и показывается без обращения к поездкам.
CREATE TABLE IF NOT EXISTS reports.reports (
    id                integer     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trip_id           integer     NOT NULL UNIQUE,
    car_plate         text        NOT NULL,
    distance_km       numeric     NOT NULL,
    duration_s        double precision NOT NULL,
    frames            integer     NOT NULL,
    signs             jsonb       NOT NULL,                   -- {"Стоп": 2, "Главная дорога": 5}
    stop_signs        integer     NOT NULL,
    avg_confidence    real,                                   -- null, если снимков не было
    uncertain_frames  integer     NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);

GRANT USAGE ON SCHEMA reports TO reports_svc;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA reports TO reports_svc;
