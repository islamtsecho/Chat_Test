import time
from contextlib import ExitStack
from datetime import datetime

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from main import app, manager


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    manager.active_connections.clear()


def wait_until(condition, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_1_1_connect_adds_to_manager(client):
    with client.websocket_connect("/ws/Islam"):
        assert wait_until(lambda: "Islam" in manager.active_connections)


def test_1_2_disconnect_removes_from_manager(client):
    with client.websocket_connect("/ws/Islam"):
        assert wait_until(lambda: "Islam" in manager.active_connections)
    assert wait_until(lambda: "Islam" not in manager.active_connections)


def test_1_3_broadcast_reaches_all_clients(client):
    names = ["Islam", "Anna", "Oleg"]
    with ExitStack() as stack:
        sockets = [stack.enter_context(client.websocket_connect(f"/ws/{n}")) for n in names]
        assert wait_until(lambda: len(manager.active_connections) == 3)
        sockets[0].send_json({"text": "hello"})
        for ws in sockets:
            msg = ws.receive_json()
            assert msg["text"] == "hello"
            assert msg["username"] == "Islam"


def test_1_4_broadcast_after_one_disconnected(client):
    with client.websocket_connect("/ws/Islam") as a, client.websocket_connect("/ws/Anna") as b:
        with client.websocket_connect("/ws/Oleg"):
            assert wait_until(lambda: len(manager.active_connections) == 3)
        assert wait_until(lambda: "Oleg" not in manager.active_connections)
        a.send_json({"text": "still here"})
        assert a.receive_json()["text"] == "still here"
        assert b.receive_json()["text"] == "still here"


def test_1_5_duplicate_username_rejected(client):
    with client.websocket_connect("/ws/Islam") as first:
        assert wait_until(lambda: "Islam" in manager.active_connections)
        with client.websocket_connect("/ws/Islam") as second:
            with pytest.raises(WebSocketDisconnect) as exc:
                second.receive_json()
            assert exc.value.code == 1008
        first.send_json({"text": "alive"})
        assert first.receive_json()["text"] == "alive"
        assert list(manager.active_connections) == ["Islam"]


def test_2_1_message_structure(client):
    with client.websocket_connect("/ws/Islam") as sender, client.websocket_connect("/ws/Anna") as receiver:
        assert wait_until(lambda: len(manager.active_connections) == 2)
        sender.send_json({"text": "hi"})
        msg = receiver.receive_json()
        assert {"type", "username", "text", "timestamp"} <= set(msg)
        assert msg["type"] == "message"
        assert msg["username"] == "Islam"
        assert msg["text"] == "hi"


def test_2_2_timestamp_format(client):
    with client.websocket_connect("/ws/Islam") as ws:
        timestamps = []
        for i in range(3):
            ws.send_json({"text": f"m{i}"})
            timestamps.append(ws.receive_json()["timestamp"])
        parsed = [datetime.fromisoformat(t) for t in timestamps]
        assert all(p.tzinfo is not None for p in parsed)
        assert len({len(t) - len(t.split(".")[-1]) for t in timestamps}) == 1
        assert parsed == sorted(parsed)


def test_2_3_invalid_json_does_not_break_server(client):
    with client.websocket_connect("/ws/Islam") as bad, client.websocket_connect("/ws/Anna") as other:
        assert wait_until(lambda: len(manager.active_connections) == 2)
        bad.send_text("{not a json")
        assert bad.receive_json()["type"] == "error"
        bad.send_text('"just a string"')
        assert bad.receive_json()["type"] == "error"
        other.send_json({"text": "ok"})
        assert other.receive_json()["text"] == "ok"
        assert bad.receive_json()["text"] == "ok"
        assert "Islam" in manager.active_connections


def test_2_4_cyrillic_and_emoji(client):
    name = "Ислам"
    text = "Привет, мир! 😀🚀"
    with client.websocket_connect(f"/ws/{name}") as sender, client.websocket_connect("/ws/Anna") as receiver:
        assert wait_until(lambda: len(manager.active_connections) == 2)
        sender.send_json({"text": text})
        msg = receiver.receive_json()
        assert msg["username"] == name
        assert msg["text"] == text
