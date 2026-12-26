import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect

from app.database import Session
from app.services.events import bus
from app.services.matches import replay

log = logging.getLogger(__name__)


async def stream_match(socket: WebSocket, match_id: str, since: int):
    # Register before replay. The queue holds events committed during the query.
    queue = bus.subscribe(match_id)
    highest = since

    async def send(data):
        await asyncio.wait_for(socket.send_json(data), timeout=5)

    async def catch_up():
        nonlocal highest
        async with Session() as db:
            frames = await replay(db, match_id, highest)
        for frame in frames:
            await send(frame)
            highest = frame["seq"]

    async def sender():
        await catch_up()
        # With Redis Pub/Sub active, use a relaxed safety-net poll interval to avoid hammering Postgres.
        idle_timeout = 15 if bus.redis else 3
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=idle_timeout)
            except asyncio.TimeoutError:
                # Pub/Sub is ephemeral. Poll the durable log to recover missed events.
                await catch_up()
                continue
            if event["type"] == "resync":
                await socket.close(code=1013)
                return
            if event["type"] == "ball":
                if event["seq"] == highest + 1:
                    await send(event)
                    highest = event["seq"]
                elif event["seq"] > highest:
                    await catch_up()
            else:
                # Ensure the referenced ball is present before a commentary update.
                if event["type"] == "commentary_update" and event["seq"] > highest:
                    await catch_up()
                await send(event)

    async def receiver():
        while True:
            await socket.receive_text()

    tasks = []
    try:
        await socket.accept()
        tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        bus.unsubscribe(match_id, queue)
        try:
            await socket.close()
        except RuntimeError:
            pass
