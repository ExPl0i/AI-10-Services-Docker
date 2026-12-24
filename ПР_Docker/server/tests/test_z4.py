"""З4. Файл .dockerignore и размер образа."""

from conftest import BASE_IMAGE, SERVER, copy_server, service_image
from testkit import docker_build, image_size_mb, run_once

LIMIT_MB = 60          # решение добавляет к базовому образу около 46 МБ
MUST_NOT_GET_IN = [".env", ".env.docker", ".venv", ".git", "model", "tests", "hello"]
SECRET = "postgresql://zhurnal:secret@db:5432/zhurnal"


def test_dockerignore_exists():
    assert (SERVER / ".dockerignore").is_file(), "создайте файл .dockerignore в папке server"


def test_context_without_secrets_and_junk(tmp_path):
    server = copy_server(tmp_path)
    (server / ".env").write_text(f"DATABASE_URL={SECRET}\n", encoding="utf-8")
    (server / ".env.docker").write_text(f"DATABASE_URL={SECRET}\n", encoding="utf-8")
    (server / ".venv" / "Lib").mkdir(parents=True)
    (server / ".venv" / "Lib" / "big.bin").write_bytes(b"0" * 1000)
    (server / ".git").mkdir()
    (server / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (server / "trips" / "__pycache__").mkdir(exist_ok=True)
    (server / "trips" / "__pycache__" / "routes.cpython-312.pyc").write_bytes(b"cache")
    docker_build(server, "zhurnal-test-context", dockerfile_text=f"FROM {BASE_IMAGE}\nCOPY . /context\n")
    listing = run_once("zhurnal-test-context", "sh", "-c", "cd /context && find . | sort").stdout.splitlines()
    names = {line[2:] for line in listing if line.startswith("./")}
    for name in MUST_NOT_GET_IN:
        assert name not in names, f"в контекст сборки попадает {name}: добавьте его в .dockerignore"
    assert not [n for n in names if "__pycache__" in n], \
        "в контекст попадает __pycache__ из вложенных папок: шаблон без **/ работает только в корне контекста"
    for needed in ("trips/Dockerfile", "trips/requirements.txt", "config.py", "db.py", "common/clients.py"):
        assert needed in names, f"{needed} нужен для сборки, а .dockerignore его исключает"


def test_trips_image_size():
    service_image("trips")
    added = image_size_mb("zhurnal-test-trips") - image_size_mb(BASE_IMAGE)
    assert added < LIMIT_MB, (
        f"образ trips больше базового на {added:.0f} МБ, нужно меньше {LIMIT_MB} МБ. Проверьте: в "
        "trips/requirements.txt только нужные библиотеки, pip устанавливает без кэша (--no-cache-dir "
        "или PIP_NO_CACHE_DIR=1), в образ не копируется лишнее")


def test_no_pip_cache_in_image():
    service_image("trips")
    result = run_once("zhurnal-test-trips", "sh", "-c", "du -sm /root/.cache/pip 2>/dev/null | cut -f1",
                      args=("--user", "0"))
    size = int(result.stdout.strip() or 0)
    assert size == 0, f"в образе остался кэш pip ({size} МБ в /root/.cache/pip): pip install --no-cache-dir"
