
import asyncio
import json
import time

import websockets
from websockets.frames import Opcode
from websockets.client import ClientProtocol

from tests.test_reliability import login


async def check_heartbeat():

    token1 = login("wstest01")
    token2 = login("wstest02")

    original_recv_frame = ClientProtocol.recv_frame

    def ignore_ping(self, frame):
        if frame.opcode == Opcode.PING:
            return
        return original_recv_frame(self, frame)

    async with websockets.connect(
        f"ws://127.0.0.1:8000/ws/1?token={token1}"
    ) as normal_client:

        ClientProtocol.recv_frame = ignore_ping

        try:
            async with websockets.connect(
                f"ws://127.0.0.1:8000/ws/1?token={token2}",
                ping_interval=None
            ) as unresponsive_client:

                print("Both clients connected.")

                # Restore heartbeat responses for the normal client.
                normal_client.protocol.recv_frame = (
                    original_recv_frame.__get__(
                        normal_client.protocol, ClientProtocol
                    )
                )

                while True:
                    event = json.loads(
                        await asyncio.wait_for(
                            normal_client.recv(), timeout=5
                        )
                    )

                    if (
                        event.get("type") == "presence"
                        and event.get("online") == 2
                    ):
                        break

                print("PASS: Two users online.")
                print("Waiting for heartbeat timeout...")

                start = time.monotonic()

                while True:
                    event = json.loads(
                        await asyncio.wait_for(
                            normal_client.recv(), timeout=15
                        )
                    )

                    if (
                        event.get("type") == "presence"
                        and event.get("online") == 1
                    ):
                        break

                elapsed = time.monotonic() - start

                print(f"Disconnection detected after {elapsed:.2f} seconds.")

                assert elapsed <= 12

                print("PASS: Unresponsive client detected.")
                print("PASS: Presence count updated.")
                print("ALL HEARTBEAT CHECKS PASSED!")

        finally:
            ClientProtocol.recv_frame = original_recv_frame


if __name__ == "__main__":
    asyncio.run(check_heartbeat())
