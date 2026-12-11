
import asyncio
import json

import websockets

from tests.test_reliability import login


WS_URL = "ws://localhost:8000"


async def receive_typing(websocket):

    while True:
        raw = await websocket.recv()
        data = json.loads(raw)

        if data.get("type") == "typing":
            return data


async def check_typing():

    token1 = login("wstest01")
    token2 = login("wstest02")

    async with websockets.connect(
        f"{WS_URL}/ws/1?token={token1}"
    ) as ws1:

        async with websockets.connect(
            f"{WS_URL}/ws/1?token={token2}"
        ) as ws2:

            await ws1.send(json.dumps({
                "type": "typing"
            }))

            event = await asyncio.wait_for(
                receive_typing(ws2),
                timeout=5
            )

            assert event["type"] == "typing"
            assert event["room_id"] == 1
            assert event["sender"] == "wstest01"

            print("PASS: Typing event received")
            print("PASS: Correct room ID")
            print("PASS: Correct sender username")

            event2 = await asyncio.wait_for(
                receive_typing(ws1),
                timeout=5
            )

            assert event2 == event

            print("PASS: Typing broadcast to sender")
            print("All typing checks passed!")


if __name__ == "__main__":
    asyncio.run(check_typing())
