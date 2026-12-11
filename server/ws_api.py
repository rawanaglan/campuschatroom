
import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from server.manager import manager
from server.common import decode_access_token
from server.db import get_user_by_id, get_rooms, save_message
from server.stats import stats


router = APIRouter()


@router.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: int):

    # Authenticate the user
    token = websocket.query_params.get("token")

    if not token:
        await websocket.close(code=1008)
        return

    payload = decode_access_token(token)

    if payload is None:
        await websocket.close(code=1008)
        return

    user_id = payload["user_id"]

    user = await asyncio.to_thread(get_user_by_id, user_id)

    if user is None:
        await websocket.close(code=1008)
        return

    # Check room membership
    rooms = await asyncio.to_thread(get_rooms, user_id)

    if not any(room["room_id"] == room_id for room in rooms):
        await websocket.close(code=1008)
        return

    # Register the connection and update statistics
    await manager.connect(websocket, room_id, user_id)
    stats.ws_connected(user_id)

    try:
        await manager.broadcast_presence(room_id)

        while True:

            if not manager.is_connected(websocket, room_id):
                break

            # Receive and validate JSON
            try:
                data = await websocket.receive_json()

                if not manager.is_connected(websocket, room_id):
                    break

            except (json.JSONDecodeError, UnicodeDecodeError):
                await manager.send_personal_message(websocket, {
                    "type": "error",
                    "detail": "Invalid JSON format."
                })
                continue

            if not isinstance(data, dict):
                await manager.send_personal_message(websocket, {
                    "type": "error",
                    "detail": "Invalid message format."
                })
                continue

            # Forward typing events without storing them
            if data.get("type") == "typing":
                await manager.broadcast(room_id, {
                    "type": "typing",
                    "room_id": room_id,
                    "sender": user["username"]
                })
                continue

            client_id = data.get("client_id")
            content = data.get("content")

            # Validate message fields
            if (
                not isinstance(client_id, str)
                or not client_id.strip()
                or len(client_id) > 100
                or not isinstance(content, str)
                or not content.strip()
                or len(content) > 5000
            ):
                await manager.send_personal_message(websocket, {
                    "type": "error",
                    "detail": "Invalid message ID or content."
                })
                continue

            # Save the message
            try:
                result = await asyncio.to_thread(
                    save_message,
                    client_id,
                    user_id,
                    room_id,
                    content
                )

            except ValueError as error:
                await manager.send_personal_message(websocket, {
                    "type": "error",
                    "detail": str(error)
                })
                continue

            message = result["message"]

            # A failed ACK must not prevent message delivery
            try:
                await manager.send_personal_message(websocket, {
                    "type": "ack",
                    "client_id": client_id,
                    "id": message["id"]
                })

            except Exception:
                await manager.close_connection(
                    websocket, room_id
                )
                await manager.broadcast_presence(room_id)

            # Broadcast only newly created messages
            if result["created"]:
                stats.record_message("ws", len(content.encode("utf-8")))
                await manager.broadcast(room_id, {
                    "type": "message",
                    **message,
                    "sender": user["username"]
                })

    except WebSocketDisconnect:
        pass

    finally:
        manager.disconnect(websocket, room_id)
        stats.ws_disconnected(user_id)
        await manager.broadcast_presence(room_id)
