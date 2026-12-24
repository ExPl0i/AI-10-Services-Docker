-- Сервис vision: схема vision и права роли vision_svc. Выполняется командой python db.py init-db.

CREATE SCHEMA IF NOT EXISTS vision;

-- Снимки с камеры автомобиля. trip_id – обычное число, а не внешний ключ: таблица поездок
-- в другой схеме, и за то, что поездка существует, отвечает код (vision спрашивает сервис trips: GET /trips/{id}).
CREATE TABLE IF NOT EXISTS vision.frames (
    id        integer     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trip_id   integer     NOT NULL,
    taken_at  timestamptz NOT NULL DEFAULT now(),
    image     bytea       NOT NULL                            -- файл PNG целиком
);
CREATE INDEX IF NOT EXISTS frames_trip_id ON vision.frames (trip_id);

-- Результаты распознавания: один на снимок. Внешний ключ внутри схемы остается.
CREATE TABLE IF NOT EXISTS vision.detections (
    id             integer     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    frame_id       integer     NOT NULL UNIQUE REFERENCES vision.frames (id) ON DELETE CASCADE,
    label          integer     NOT NULL,                      -- номер класса знака
    label_name     text        NOT NULL,                      -- название знака
    confidence     real        NOT NULL,                      -- вероятность ответа модели
    model_version  text        NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);

GRANT USAGE ON SCHEMA vision TO vision_svc;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA vision TO vision_svc;
