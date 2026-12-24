# Образ сервиса поездок (задания З2–З5). Сборка из папки server: точка в конце – папка server целиком,
# из нее Docker берет файлы для COPY, а рецепт – из trips/Dockerfile:
#   docker build -f trips/Dockerfile -t zhurnal-trips .
# Запуск в сети zhurnal рядом с базой (сначала docker compose up -d), настройки – из файла .env.docker:
#   docker run --rm --network zhurnal --name trips --env-file .env.docker -p 127.0.0.1:8001:8000 zhurnal-trips
FROM python:3.12.16-slim

# Откуда pip берет библиотеки: PyPI или школьное зеркало. Меняется при сборке без правки файла:
#   docker build --build-arg PIP_INDEX_URL=http://зеркало/simple --build-arg PIP_TRUSTED_HOST=зеркало ...
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_EXTRA_INDEX_URL=
ARG PIP_TRUSTED_HOST=
ENV PIP_INDEX_URL=${PIP_INDEX_URL} PIP_EXTRA_INDEX_URL=${PIP_EXTRA_INDEX_URL} \
    PIP_TRUSTED_HOST=${PIP_TRUSTED_HOST} PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# З2. Первая версия – самая прямолинейная, строго в таком порядке (в З3 вы ее улучшите):
#   1) рабочая папка /app                                  WORKDIR
#   2) вся папка server в образ                            COPY . .
#   3) библиотеки сервиса из trips/requirements.txt        RUN pip install -r ...
#   4) порт 8000 и команда запуска uvicorn trips.app:app   EXPOSE, CMD (адрес 0.0.0.0, порт 8000)
