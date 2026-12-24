"""З3. Порядок инструкций и кэш слоев: после правки кода библиотеки не переустанавливаются."""

import re
import uuid

from conftest import SERVER, copy_server
from testkit import docker_build


def instructions(path):
    """Инструкции Dockerfile без комментариев, по одной на строку (продолжения строк склеены)."""
    text = re.sub(r"\\\n", " ", path.read_text(encoding="utf-8"))
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def test_requirements_copied_before_code():
    lines = instructions(SERVER / "trips" / "Dockerfile")
    pip = next((i for i, line in enumerate(lines) if line.upper().startswith("RUN") and "pip install" in line), None)
    assert pip is not None, "в trips/Dockerfile нет RUN pip install"
    copies = [(i, line) for i, line in enumerate(lines) if line.upper().startswith("COPY")]
    before = [line for i, line in copies if i < pip]
    assert before and all("requirements" in line for line in before), \
        "до RUN pip install копируйте только trips/requirements.txt, код – после установки библиотек"
    assert any(i > pip for i, _ in copies), "код сервиса копируется после RUN pip install"


def test_code_change_keeps_pip_layer(tmp_path):
    server = copy_server(tmp_path)
    docker_build(server, "zhurnal-test-cache", "trips/Dockerfile")
    routes = server / "trips" / "routes.py"
    # строка каждый раз новая: иначе BuildKit возьмет из кэша слой, собранный при прошлом запуске теста
    routes.write_text(routes.read_text(encoding="utf-8") + f"\n# правка одной строки кода {uuid.uuid4().hex}\n",
                      encoding="utf-8")
    again = docker_build(server, "zhurnal-test-cache", "trips/Dockerfile")
    steps = "\n".join(f"{'из кэша' if cached else 'заново '}  {step}" for step, cached in again.steps())
    assert again.cached("pip install") is True, (
        "после правки кода слой RUN pip install пересобрался: значит, до него копируется код. "
        f"Шаги второй сборки:\n{steps}")
    rebuilt = [step for step, cached in again.steps() if not cached]
    assert any(step.startswith("COPY") for step in rebuilt), "правка кода должна пересобрать слой COPY с кодом"
