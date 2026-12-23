"""HTTP requests in the metrics (``downtify/web/metrics.py``): what a
request is filed under, and that nothing a caller sends can invent a
series of its own."""

from __future__ import annotations

import uuid

import pytest
from fastapi import APIRouter, FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient

from downtify.core import metrics
from downtify.web.metrics import HttpMetricsMiddleware


def value(name: str, **labels: str) -> float:
    return metrics.REGISTRY.get_sample_value(name, labels) or 0.0


def count(method: str, route: str, status: str) -> float:
    return value(
        'http_server_request_duration_seconds_count',
        http_request_method=method,
        http_route=route,
        http_response_status_code=status,
    )


def answered(method: str) -> float:
    """Requests with this method label, whatever route and status."""

    return sum(
        sample.value
        for family in metrics.REGISTRY.collect()
        for sample in family.samples
        if sample.name == 'http_server_request_duration_seconds_count'
        and sample.labels['http_request_method'] == method
    )


def in_flight(method: str) -> float:
    return value('http_server_active_requests', http_request_method=method)


@pytest.fixture
def client(tmp_path):
    (tmp_path / 'a.txt').write_text('hello')
    router = APIRouter(prefix='/api/x')

    @router.get('/items/{item_id}')
    def item(item_id: int) -> dict:
        return {'id': item_id}

    app = FastAPI()
    app.include_router(router)

    @app.get('/boom')
    def boom() -> None:
        raise RuntimeError('boom')

    app.mount('/files', StaticFiles(directory=tmp_path), name='files')
    app.add_middleware(HttpMetricsMiddleware)
    return TestClient(app, raise_server_exceptions=False)


def test_a_request_is_filed_under_its_route_template(client):
    before = count('GET', '/api/x/items/{item_id}', '200')

    assert client.get('/api/x/items/5').status_code == 200
    assert client.get('/api/x/items/6').status_code == 200

    assert count('GET', '/api/x/items/{item_id}', '200') == before + 2


def test_a_rejected_request_keeps_its_route_and_status(client):
    before = count('GET', '/api/x/items/{item_id}', '422')

    assert client.get('/api/x/items/abc').status_code == 422

    assert count('GET', '/api/x/items/{item_id}', '422') == before + 1


def test_a_mounted_folder_is_one_route(client):
    found = count('GET', '/files/*', '200')
    missing = count('GET', '/files/*', '404')

    assert client.get('/files/a.txt').status_code == 200
    assert client.get('/files/nope.txt').status_code == 404

    assert count('GET', '/files/*', '200') == found + 1
    assert count('GET', '/files/*', '404') == missing + 1


def test_an_unrouted_path_never_becomes_a_label(client):
    stray = uuid.uuid4().hex
    before = count('GET', '/*', '404')

    assert client.get(f'/x/{stray}').status_code == 404

    assert count('GET', '/*', '404') == before + 1
    assert stray not in metrics.render()[0].decode()


def test_an_unknown_method_is_other(client):
    before = answered('_OTHER')

    assert client.request('BREW', '/api/x/items/5').status_code == 405

    assert answered('_OTHER') == before + 1
    assert 'BREW' not in metrics.render()[0].decode()


def test_a_handler_that_raises_counts_as_500(client):
    before = count('GET', '/boom', '500')

    assert client.get('/boom').status_code == 500

    assert count('GET', '/boom', '500') == before + 1


def test_no_request_stays_in_flight(client):
    before = in_flight('GET')

    client.get('/boom')
    client.get('/api/x/items/5')

    assert in_flight('GET') == before


def test_a_request_counts_as_in_flight_while_it_is_answered():
    seen: list[float] = []
    app = FastAPI()

    @app.get('/peek')
    def peek() -> dict:
        seen.append(in_flight('GET'))
        return {}

    app.add_middleware(HttpMetricsMiddleware)
    before = in_flight('GET')

    TestClient(app).get('/peek')

    assert seen == [before + 1]


def test_a_websocket_is_not_a_request_being_answered():
    """Open connections of the web app have their own value
    (``downtify_websocket_clients``); they are no HTTP requests."""

    app = FastAPI()

    @app.websocket('/ws')
    async def ws(socket: WebSocket) -> None:
        await socket.accept()
        await socket.send_json({'in_flight': in_flight('GET')})
        await socket.close()

    app.add_middleware(HttpMetricsMiddleware)
    before = answered('GET')

    with TestClient(app).websocket_connect('/ws') as socket:
        assert socket.receive_json() == {'in_flight': in_flight('GET')}

    assert answered('GET') == before
