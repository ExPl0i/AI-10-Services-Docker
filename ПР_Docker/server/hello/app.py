"""Сервис «Привет» – первый образ (задание З1). Код готов, писать нужно Dockerfile (и /limits в повышенной сложности).

Сервис рассказывает, где он запущен: имя компьютера (в контейнере это начало номера контейнера),
версия Python, операционная система и номер пользователя. Запуск без контейнера, из папки server/hello:
    python -m uvicorn app:app --port 8010
В контейнере:
    docker build -t zhurnal-hello .
    docker run --rm -p 127.0.0.1:8010:8000 zhurnal-hello
"""

import os
import platform
import socket

from fastapi import FastAPI, HTTPException, Query

app = FastAPI(title="Привет из контейнера", version="1.0.0")


@app.get("/", summary="Где я запущен")
def hello() -> dict:
    return {
        "message": "Привет из контейнера!",
        "hostname": socket.gethostname(),
        "python": platform.python_version(),
        "system": platform.system(),
        "release": platform.release(),
        "uid": os.getuid() if hasattr(os, "getuid") else None,   # на Windows номера пользователя нет
    }


# ================================================================ Повышенная сложность

def read_limit(path: str) -> str | None:
    try:
        with open(path, encoding="ascii") as f:
            return f.read().strip()
    except OSError:
        return None


@app.get("/limits", summary="Ограничения контейнера (повышенная сложность)")
def limits() -> dict:
    """Ограничения памяти и процессора, которые видит процесс. В контейнере их задает docker run --memory
    и --cpus, а ядро Linux хранит в файлах контрольной группы (cgroup v2):
        /sys/fs/cgroup/memory.max   байты или слово max (без ограничения)
        /sys/fs/cgroup/cpu.max      «квота период» в микросекундах: «50000 100000» – половина ядра, или «max 100000»
    Ответ: {"memory_max_mb": 128.0, "cpus": 0.5}; если ограничения нет (или файла нет, как на Windows) – None.
    Файлы читает готовая функция read_limit.
    """
    raise HTTPException(status_code=501, detail="не реализовано (повышенная сложность)")


EATEN: list[bytearray] = []


@app.get("/eat", summary="Занять память (повышенная сложность)")
def eat(mb: int = Query(gt=0, le=4096, description="Сколько мегабайт занять")) -> dict:
    """Занимает mb мегабайт и держит их до перезапуска. Каждая страница памяти заполняется,
    иначе система выделит ее только на словах. Если памяти не хватает лимиту контейнера,
    ядро завершит процесс (OOM killer), а Docker отметит у контейнера OOMKilled = true и код 137."""
    try:
        block = bytearray(mb * 1024 * 1024)
        for i in range(0, len(block), 4096):
            block[i] = 1
    except MemoryError:
        raise HTTPException(status_code=507, detail="Python не смог получить столько памяти") from None
    EATEN.append(block)
    return {"eaten_mb": sum(len(b) for b in EATEN) // (1024 * 1024)}
