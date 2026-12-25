"""Run a 50-client replay check, optionally spread across API instances."""
import argparse
import asyncio
import json
import os
from time import perf_counter

import httpx
from websockets.asyncio.client import connect


async def wait_for_seq(socket, seq):
    while True:
        event = json.loads(await socket.recv())
        if event.get("type") == "ball" and event["seq"] == seq:
            return event["seq"]


def distribute(bases, count):
    """Assign clients evenly across the configured WebSocket endpoints."""
    return [bases[index % len(bases)] for index in range(count)]


async def run(base, ws_bases):
    email = os.environ["ADMIN_SEED_EMAIL"]
    password = os.environ["ADMIN_SEED_PASSWORD"]
    sockets = []
    async with httpx.AsyncClient(base_url=base, timeout=10) as client:
        login = await client.post("/api/auth/login", json={"email": email, "password": password})
        login.raise_for_status()
        headers = {"Authorization": "Bearer " + login.json()["token"]}
        match = (await client.get("/api/matches/demo")).json()
        since = match["last_seq"]

        async def emit():
            response = await client.post("/api/matches/demo/simulate", headers=headers)
            response.raise_for_status()
            return response.json()["seq"]

        try:
            sockets = await asyncio.gather(*[
                connect(f"{ws_base}/ws?matchId=demo&since={since}")
                for ws_base in distribute(ws_bases, 50)
            ])
            start = perf_counter()
            seq = await emit()
            await asyncio.wait_for(asyncio.gather(*(wait_for_seq(s, seq) for s in sockets)), timeout=1)
            elapsed = (perf_counter() - start) * 1000
            assert elapsed < 1000, f"Fan-out took {elapsed:.1f} ms"
            await asyncio.gather(*(s.close() for s in sockets[:10]))
            missed = [await emit() for _ in range(3)]
            reconnect = await asyncio.gather(*[
                connect(f"{ws_base}/ws?matchId=demo&since={seq}")
                for ws_base in distribute(ws_bases, 10)
            ])
            sockets[:10] = reconnect

            async def verify(socket):
                received = []
                while len(received) < 3:
                    event = json.loads(await socket.recv())
                    if event.get("type") == "ball":
                        received.append(event["seq"])
                assert received == missed, (received, missed)

            await asyncio.wait_for(asyncio.gather(*(verify(s) for s in reconnect)), timeout=10)
            print(f"50 clients across {len(ws_bases)} API instance(s) received seq "
                  f"{seq} in {elapsed:.1f} ms; 10 clients replayed {missed}")
        finally:
            await asyncio.gather(*(s.close() for s in sockets), return_exceptions=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:8000")
    parser.add_argument(
        "--ws-bases", default="ws://localhost:8000",
        help="Comma-separated WebSocket base URLs, for example ws://localhost:8000,ws://localhost:8001",
    )
    args = parser.parse_args()
    ws_bases = [value.strip().rstrip("/") for value in args.ws_bases.split(",") if value.strip()]
    if not ws_bases:
        parser.error("--ws-bases must include at least one URL")
    asyncio.run(run(args.base.rstrip("/"), ws_bases))
