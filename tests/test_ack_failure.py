
import asyncio
from unittest.mock import AsyncMock, patch

from server import ws_api


def test_ack_failure_does_not_prevent_broadcast():

    async def run_test():

        websocket = AsyncMock()
        websocket.query_params = {"token": "test-token"}

        websocket.receive_json.return_value = {
            "client_id": "ack-failure-test",
            "content": "Message must still be delivered"
        }

        stored_message = {
            "id": 123,
            "client_id": "ack-failure-test",
            "room_id": 1,
            "content": "Message must still be delivered"
        }

        with (
            patch.object(
                ws_api, "decode_access_token",
                return_value={"user_id": 100}
            ),
            patch.object(
                ws_api, "get_user_by_id",
                return_value={
                    "user_id": 100,
                    "username": "testuser"
                }
            ),
            patch.object(
                ws_api, "get_rooms",
                return_value=[{"room_id": 1}]
            ),
            patch.object(
                ws_api, "save_message",
                return_value={
                    "created": True,
                    "message": stored_message
                }
            ) as save_message,
            patch.object(
                ws_api.manager, "connect",
                new_callable=AsyncMock
            ),
            patch.object(
                ws_api.manager, "is_connected",
                side_effect=[True, True, False]
            ),
            patch.object(
                ws_api.manager, "send_personal_message",
                new_callable=AsyncMock
            ) as send_message,
            patch.object(
                ws_api.manager, "close_connection",
                new_callable=AsyncMock
            ) as close_connection,
            patch.object(
                ws_api.manager, "broadcast",
                new_callable=AsyncMock
            ) as broadcast,
            patch.object(
                ws_api.manager, "broadcast_presence",
                new_callable=AsyncMock
            ),
            patch.object(
                ws_api.manager, "disconnect"
            )
        ):

            send_message.side_effect = RuntimeError(
                "Simulated ACK failure"
            )

            await ws_api.websocket_endpoint(websocket, 1)

            save_message.assert_called_once()

            close_connection.assert_awaited_once_with(
                websocket, 1
            )

            broadcast.assert_awaited_once_with(1, {
                "type": "message",
                **stored_message,
                "sender": "testuser"
            })

    asyncio.run(run_test())
