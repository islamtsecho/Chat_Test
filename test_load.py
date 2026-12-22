import time
from contextlib import ExitStack

import pytest
from starlette.testclient import TestClient

from main import app, manager


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    manager.active_connections.clear()


def wait_until(condition, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_load_many_clients_each_sends_one_message(client):
    n = 50
    with ExitStack() as stack:
        sockets = [stack.enter_context(client.websocket_connect(f"/ws/user{i}")) for i in range(n)]
        assert wait_until(lambda: len(manager.active_connections) == n)
        for i, ws in enumerate(sockets):
            ws.send_json({"text": f"msg{i}"})
        for ws in sockets:
            received = {ws.receive_json()["text"] for _ in range(n)}
            assert received == {f"msg{i}" for i in range(n)}


def test_load_message_burst_keeps_order_and_speed(client):
    count = 500
    with client.websocket_connect("/ws/Islam") as sender, client.websocket_connect("/ws/Anna") as receiver:
        assert wait_until(lambda: len(manager.active_connections) == 2)
        start = time.perf_counter()
        for i in range(count):
            sender.send_json({"text": str(i)})
        texts = [receiver.receive_json()["text"] for _ in range(count)]
        elapsed = time.perf_counter() - start
    assert texts == [str(i) for i in range(count)]
    assert elapsed < 10
    print(f"\n{count} messages in {elapsed:.2f}s, {count / elapsed:.0f} msg/s")


def test_load_connect_disconnect_cycles(client):
    for i in range(100):
        with client.websocket_connect(f"/ws/user{i}"):
            pass
    assert wait_until(lambda: len(manager.active_connections) == 0)
