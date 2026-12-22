import asyncio
import json
from datetime import datetime, timezone

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}

    async def connect(self, username: str, websocket: WebSocket) -> bool:
        await websocket.accept()
        if username in self.active_connections:
            await websocket.close(code=1008, reason="Username already taken")
            return False
        self.active_connections[username] = websocket
        return True

    def disconnect(self, username: str, websocket: WebSocket):
        if self.active_connections.get(username) is websocket:
            del self.active_connections[username]

    async def broadcast(self, message: dict):
        items = list(self.active_connections.items())
        results = await asyncio.gather(
            *(connection.send_json(message) for _, connection in items),
            return_exceptions=True,
        )
        for (username, connection), result in zip(items, results):
            if isinstance(result, Exception):
                self.disconnect(username, connection)


manager = ConnectionManager()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@app.websocket("/ws/{username}")
async def websocket_endpoint(websocket: WebSocket, username: str):
    if not await manager.connect(username, websocket):
        return
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
                text = data["text"]
            except (json.JSONDecodeError, KeyError, TypeError):
                await websocket.send_json(
                    {"type": "error", "text": "Invalid message", "timestamp": now_iso()}
                )
                continue
            await manager.broadcast(
                {
                    "type": "message",
                    "username": username,
                    "text": text,
                    "timestamp": now_iso(),
                }
            )
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(username, websocket)
