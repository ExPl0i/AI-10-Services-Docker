#!/usr/bin/env bash
# Подготовка машины GitHub Codespaces для занятия «Т3.Б1.3 Контейнеры и Docker».
# Запускается один раз при создании машины (postCreateCommand в devcontainer.json).
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT="ПР_Docker/server"

echo "Установка библиотек из $PROJECT/requirements.txt (PyTorch – версия для процессора)..."
python -m pip install --upgrade pip
python -m pip install -r "$PROJECT/requirements.txt" ipykernel

# Файлы .env и .env.docker с паролем базы: создаются из образцов, если их еще нет.
# Пароль случайный, из латинских букв и цифр; один и тот же во всех файлах.
PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(12))')"
for example in "$PROJECT"/.env*.example; do
  [ -e "$example" ] || continue
  target="${example%.example}"
  if [ ! -e "$target" ]; then
    sed "s/change_me/$PASSWORD/g" "$example" > "$target"
    echo "Создан $target со случайным паролем базы."
  fi
done

echo
echo "Готово. Перейдите в папку проекта: cd \"$PROJECT\" и выполняйте шаги из ЗАДАНИЯ.md."
