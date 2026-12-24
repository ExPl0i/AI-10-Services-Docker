"""Шлюз «Бортового журнала» (задание З5). Запуск из папки server:  uvicorn gateway.app:app --port 8000

Клиент знает один адрес – шлюз – и прежние адреса монолита /api/...: для него ничего не изменилось.
Шлюз по таблице ROUTES решает, какому сервису передать запрос, и превращает адрес шлюза в адрес сервиса:

    POST /api/trips/5/frames   ->  vision   POST /trips/5/frames
    GET  /api/trips/5/report   ->  reports  GET  /reports/5
    GET  /api/trips/5          ->  trips    GET  /trips/5

Правила вызова (таблица «Взаимодействие и отказы»): подключение 1 с, ответ REQUEST_TIMEOUT (5 с),
у /classify и /frames – 10 с; идемпотентные запросы – до 3 попыток с задержкой 0,1 × 2ⁿ с; у каждого
сервиса свой предохранитель: 5 отказов подряд – 10 с сервис не вызывается.
Если сервис недоступен – ответ 503 {"detail": "сервис reports недоступен", "service": "reports"}.
"""

import re

import httpx
from fastapi import HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from common.breaker import CircuitBreaker
from common.clients import ServiceClient
from common.request_id import REQUEST_ID_HEADER, current_request_id
from common.service import create_app
from config import settings

SERVICES = {"trips": settings.trips_url, "vision": settings.vision_url, "reports": settings.reports_url}

# (шаблон адреса шлюза, сервис, адрес в сервисе). Порядок важен: подходит первый совпавший шаблон,
# поэтому частные адреса (/api/trips/5/report) стоят раньше общих (/api/trips/...).
ROUTES = [
    (r"/api/trips/(?P<id>[^/]+)/report", "reports", "/reports/{id}"),
    (r"/api/reports", "reports", "/reports"),
    (r"/api/trips/(?P<id>[^/]+)/frames", "vision", "/trips/{id}/frames"),
    (r"/api/(?P<rest>classify|model|frames(/.*)?)", "vision", "/{rest}"),
    (r"/api/(?P<rest>(cars|trips)(/.*)?)", "trips", "/{rest}"),
]
SLOW_TIMEOUT = 10.0                                      # распознавание идет дольше обычного запроса
FORWARD_HEADERS = {"content-type", "accept", "idempotency-key"}
RETURN_HEADERS = {"content-type", "location", "retry-after"}

app = create_app(
    "gateway",
    title="Бортовой журнал: шлюз",
    description="Единая точка входа. Передает запросы /api/... сервисам trips, vision, reports.",
)

clients = {
    name: ServiceClient(name, url, timeout=settings.request_timeout, connect_timeout=1.0, attempts=3,
                        base_delay=0.1, breaker=CircuitBreaker(failure_threshold=5, reset_timeout=10.0, name=name))
    for name, url in SERVICES.items()
}


def find_route(path: str) -> tuple[str, str] | None:
    """Адрес шлюза -> (сервис, адрес в сервисе) или None, если такого адреса нет."""
    for pattern, service, target in ROUTES:
        match = re.fullmatch(pattern, path)
        if match:
            return service, target.format(**match.groupdict())
    return None


def timeout_for(target: str) -> float:
    return SLOW_TIMEOUT if target.endswith("/classify") or "/frames" in target else settings.request_timeout


@app.get("/api/health", tags=["Служебное"], summary="Сводка: состояние каждого сервиса")
def health_summary() -> dict:
    """Опрашивает /health каждого сервиса с коротким тайм-аутом, без повторов и предохранителя."""
    services, model_version = {}, None
    headers = {REQUEST_ID_HEADER: current_request_id.get() or ""}
    for name, url in SERVICES.items():
        try:
            response = httpx.get(url + "/health", timeout=1.0, headers=headers, trust_env=False)
            ok = response.status_code == 200
        except httpx.TransportError:
            ok = False
        services[name] = "ok" if ok else "unavailable"
        if name == "vision" and ok:
            model_version = response.json().get("model_version")
    status = "ok" if all(state == "ok" for state in services.values()) else "degraded"
    return {"status": status, "services": services, "model_version": model_version}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
async def proxy(path: str, request: Request):
    route = find_route(request.url.path)
    if route is None:
        raise HTTPException(status_code=404, detail=f"Адреса {request.url.path} нет")
    service, target = route
    body = await request.body()
    headers = {name: value for name, value in request.headers.items() if name.lower() in FORWARD_HEADERS}
    # httpx.Client работает синхронно: запрос к сервису выполняется в отдельном потоке, чтобы шлюз
    # тем временем принимал другие запросы (на Т3.Б2.2 его заменит асинхронный httpx.AsyncClient)
    response = await run_in_threadpool(
        clients[service].request, request.method, target, params=list(request.query_params.multi_items()),
        content=body, headers=headers, timeout=timeout_for(target))
    return Response(content=response.content, status_code=response.status_code,
                    headers={k: v for k, v in response.headers.items() if k.lower() in RETURN_HEADERS})
