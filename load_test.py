import asyncio
import json
import sys
import time

import websockets

URL = "ws://127.0.0.1:8000/ws/"


async def client(index, messages, total_clients, results):
    async with websockets.connect(f"{URL}load{index}") as ws:
        await asyncio.sleep(1)
        for i in range(messages):
            await ws.send(json.dumps({"text": f"{index}-{i}"}))
        expected = messages * total_clients
        received = 0
        while received < expected:
            await asyncio.wait_for(ws.recv(), timeout=30)
            received += 1
        results.append(received)


async def main(clients, messages):
    results = []
    start = time.perf_counter()
    await asyncio.gather(*(client(i, messages, clients, results) for i in range(clients)))
    elapsed = time.perf_counter() - start
    total = sum(results)
    print(f"clients={clients} sent={clients * messages} delivered={total} time={elapsed:.2f}s {total / elapsed:.0f} msg/s")


if __name__ == "__main__":
    clients = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    messages = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    asyncio.run(main(clients, messages))
