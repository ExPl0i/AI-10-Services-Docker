@echo off
rem Запуск всей системы «Бортовой журнал» без Docker: четыре окна, в каждом свой процесс uvicorn.
rem Запускать из папки server. PostgreSQL должен быть запущен (db\db_start.bat или docker compose up -d).
rem Остановить сервис – закрыть его окно или нажать в нем Ctrl+C. Так удобно проверять отказы: закройте
rem окно reports и посмотрите, что ответит шлюз.
rem   --reload   сервис перезапускается сам, когда меняется его код
chcp 65001 > nul
start "trips 8001"   cmd /k python -m uvicorn trips.app:app   --port 8001 --reload
start "vision 8002"  cmd /k python -m uvicorn vision.app:app  --port 8002 --reload
start "reports 8003" cmd /k python -m uvicorn reports.app:app --port 8003 --reload
start "gateway 8000" cmd /k python -m uvicorn gateway.app:app --port 8000 --reload
echo Запущены trips (8001), vision (8002), reports (8003) и шлюз (8000).
echo Шлюз: http://127.0.0.1:8000/api/health   Описание сервиса: http://127.0.0.1:8001/docs
