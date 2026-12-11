
import asyncio
import json
import uuid

import httpx
import websockets


BASE_URL = "http://127.0.0.1:8000"
WS_URL = "ws://127.0.0.1:8000"


def login(username):
    response = httpx.post(
        f"{BASE_URL}/api/login",
        json={
            "username": username,
            "password": "Test12345"
        }
    )

    response.raise_for_status()
    return response.json()["access_token"]


async def receive(ws):

    async def receive_non_presence():
        while True:
            event = json.loads(await ws.recv())

            if event.get("type") == "presence":
                continue

            return event

    return await asyncio.wait_for(
        receive_non_presence(), timeout=5
    )


async def check_websocket():

    token1 = login("wstest01")
    token2 = login("wstest02")

    print("Both users logged in successfully.")

    async with websockets.connect(
        f"{WS_URL}/ws/1?token={token1}"
    ) as ws1:

        async with websockets.connect(
            f"{WS_URL}/ws/1?token={token2}"
        ) as ws2:

            print("Both WebSocket clients connected.")

            client_id = str(uuid.uuid4())
            content = "Hello from User 1!"

            await ws1.send(json.dumps({
                "client_id": client_id,
                "content": content
            }))

            print("User 1 sent a message.")

            ack = await receive(ws1)

            assert ack["type"] == "ack"
            assert ack["client_id"] == client_id

            print("Acknowledgment received.")

            message1 = await receive(ws1)
            message2 = await receive(ws2)

            assert message1["type"] == "message"
            assert message2["type"] == "message"

            assert message1["content"] == content
            assert message2["content"] == content

            assert message1["id"] == ack["id"]
            assert message2["id"] == ack["id"]

            print("User 1 received the message.")
            print("User 2 received the message.")

            print("ALL WEBSOCKET CHECKS PASSED!")


if __name__ == "__main__":
    asyncio.run(check_websocket())
