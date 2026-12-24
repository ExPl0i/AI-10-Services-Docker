"""Общие помощники тестов Темы 3 10 класса.

Папка testkit копируется в tests/ каждого каркаса, которому она нужна (в pytest.ini каркаса стоит
pythonpath = . tests, поэтому работает import testkit). Ученики этот код не пишут и не меняют.

    servers   запуск приложения FastAPI на свободном порту в фоновом потоке (run_app)
              и сервиса в отдельном процессе (run_process), поиск свободного порта
    stubs     подменный сервис: отвечает с задержкой или ошибкой по заданному правилу (Stub)
    compose   тесты работающей системы: docker compose up/down, порты, размер образа, команды в контейнере
    docker    сборка одного образа (docker_build, шаги из кэша) и запуск одного контейнера (DockerContainer)

Три вида тестов темы (план Темы 3, раздел 2.1) и метки pytest описаны в файле Правила_тестов.md.
"""

from testkit.compose import ComposeProject, docker_available, image_history, image_size_mb, require_docker
from testkit.docker import BuildResult, DockerContainer, docker_build, image_config, remove_image, run_once
from testkit.servers import free_port, run_app, run_process, wait_http
from testkit.stubs import Stub

__all__ = ["BuildResult", "ComposeProject", "DockerContainer", "Stub", "docker_available", "docker_build",
           "free_port", "image_config", "image_history", "image_size_mb", "remove_image", "require_docker",
           "run_app", "run_once", "run_process", "wait_http"]
