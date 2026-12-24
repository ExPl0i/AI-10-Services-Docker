"""Замер для задания З3: сколько идет пересборка образа trips после правки одной строки кода.

Запуск из папки server (Docker должен быть запущен):
    python tools/build_time.py            первая сборка – как получится (может взять слои из кэша)
    python tools/build_time.py --fresh    первая сборка без кэша (--no-cache), честное «время с нуля»

Что делает программа:
  1. копирует папку server во временную папку (ваши файлы не меняются);
  2. собирает образ zhurnal-buildtime по trips/Dockerfile и засекает время;
  3. дописывает в копию trips/routes.py одну строку-комментарий;
  4. собирает образ еще раз, засекает время и печатает, какие шаги взяты из кэша, а какие выполнены заново;
  5. удаляет образ zhurnal-buildtime и временную папку.
Запустите ее до перестановки инструкций в Dockerfile и после, а оба времени запишите в ответы.md.
"""

import pathlib
import shutil
import sys
import tempfile
import uuid

SERVER = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVER / "tests"))

from testkit import docker_build, remove_image  # noqa: E402

TAG = "zhurnal-buildtime"


def label(step: str, cached: bool) -> str:
    if step.startswith("FROM"):
        return "основа "        # базовый образ скачивается один раз, дальше Docker только проверяет его
    return "из кэша" if cached else "заново "


def show(title: str, result) -> None:
    print(f"\n{title}: {result.seconds:.1f} с".replace(".", ","))
    for step, cached in result.steps():
        print(f"  {label(step, cached)}   {step[:90]}")


def main() -> None:
    fresh = "--fresh" in sys.argv[1:]
    if not (SERVER / "trips" / "Dockerfile").is_file():
        sys.exit("нет файла trips/Dockerfile: сначала выполните задание З2")
    with tempfile.TemporaryDirectory(prefix="zhurnal-buildtime-") as tmp:
        ignore = shutil.ignore_patterns(".venv", "venv", "__pycache__", ".pytest_cache", ".git", "*.log")
        copy = pathlib.Path(shutil.copytree(SERVER, pathlib.Path(tmp) / "server", ignore=ignore))
        try:
            print("Первая сборка" + (" без кэша" if fresh else "") + ", ждите (библиотеки ставятся из сети)...")
            first = docker_build(copy, TAG, "trips/Dockerfile", no_cache=fresh)
            show("Первая сборка", first)
            routes = copy / "trips" / "routes.py"
            # строка каждый раз новая, иначе Docker возьмет из кэша слой, собранный при прошлом запуске
            routes.write_text(routes.read_text(encoding="utf-8") + f"\n# правка одной строки {uuid.uuid4().hex}\n",
                              encoding="utf-8")
            second = docker_build(copy, TAG, "trips/Dockerfile")
            show("Сборка после правки одной строки кода", second)
            pip = second.cached("pip install")
            if pip is True:
                print("\nСлой с установкой библиотек взят из кэша: порядок инструкций удачный.")
            elif pip is False:
                print("\nСлой с установкой библиотек выполнен заново: до него копируется код, который вы правили.")
        finally:
            remove_image(TAG)


if __name__ == "__main__":
    main()
