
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
        },
        timeout=10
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


async def check_reliability():

    token1 = login("wstest01")
    token2 = login("wstest02")

    async with websockets.connect(
        f"{WS_URL}/ws/1?token={token1}"
    ) as ws1:

        async with websockets.connect(
            f"{WS_URL}/ws/1?token={token2}"
        ) as ws2:

            print("Both clients connected.")

            # TEST 1: Exact content preservation

            message = {
                "client_id": str(uuid.uuid4()),
                "content": "  Hello مرحبا 😊 @#$%!\nNew line  "
            }

            await ws1.send(json.dumps(message))

            ack = await receive(ws1)
            received1 = await receive(ws1)
            received2 = await receive(ws2)

            assert ack["type"] == "ack"
            assert received1["content"] == message["content"]
            assert received2["content"] == message["content"]

            print("PASS: Arabic, emojis and whitespace.")

            # TEST 2: Duplicate message prevention

            await ws1.send(json.dumps(message))

            duplicate_ack = await receive(ws1)

            assert duplicate_ack["type"] == "ack"
            assert duplicate_ack["id"] == ack["id"]

            for ws in (ws1, ws2):
                try:
                    await asyncio.wait_for(
                        ws.recv(), timeout=1
                    )
                    raise AssertionError(
                        "Duplicate broadcast detected."
                    )
                except asyncio.TimeoutError:
                    pass

            print("PASS: Duplicate message prevention.")

            # TEST 3: Invalid JSON

            await ws1.send("{invalid json")

            error = await receive(ws1)

            assert error["type"] == "error"

            print("PASS: Invalid JSON handling.")

            # TEST 4: Empty message

            await ws1.send(json.dumps({
                "client_id": str(uuid.uuid4()),
                "content": "   "
            }))

            error = await receive(ws1)

            assert error["type"] == "error"

            print("PASS: Empty message rejection.")

            # TEST 5: Simultaneous messaging

            message1 = {
                "client_id": str(uuid.uuid4()),
                "content": "Message from User 1"
            }

            message2 = {
                "client_id": str(uuid.uuid4()),
                "content": "Message from User 2"
            }

            await asyncio.gather(
                ws1.send(json.dumps(message1)),
                ws2.send(json.dumps(message2))
            )

            results1 = [
                await receive(ws1) for _ in range(3)
            ]

            results2 = [
                await receive(ws2) for _ in range(3)
            ]

            expected = {
                message1["content"],
                message2["content"]
            }

            for results, own_message in (
                (results1, message1),
                (results2, message2)
            ):
                messages = [
                    item for item in results
                    if item["type"] == "message"
                ]

                acknowledgments = [
                    item for item in results
                    if item["type"] == "ack"
                ]

                assert len(messages) == 2
                assert len(acknowledgments) == 1

                assert {
                    item["content"] for item in messages
                } == expected

                assert (
                    acknowledgments[0]["client_id"]
                    == own_message["client_id"]
                )

            print("PASS: Simultaneous messaging.")

            print("\nALL RELIABILITY CHECKS PASSED!")


if __name__ == "__main__":
    asyncio.run(check_reliability())
