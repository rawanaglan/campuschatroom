
import asyncio

from fastapi import WebSocket


class ConnectionManager:

    def __init__(self):
        self.active_connections = {}
        self.send_locks = {}

    async def connect(self, websocket: WebSocket, room_id: int):
        await websocket.accept()

        if room_id not in self.active_connections:
            self.active_connections[room_id] = set()

        self.active_connections[room_id].add(websocket)
        self.send_locks[websocket] = asyncio.Lock()

    def disconnect(self, websocket: WebSocket, room_id: int):
        if room_id in self.active_connections:
            self.active_connections[room_id].discard(websocket)

            if not self.active_connections[room_id]:
                del self.active_connections[room_id]

        self.send_locks.pop(websocket, None)

    async def send_personal_message(
        self, websocket: WebSocket, message: dict
    ):
        lock = self.send_locks.get(websocket)

        if lock is None:
            return

        async with lock:
            await asyncio.wait_for(
                websocket.send_json(message),
                timeout=2.0
            )

    async def broadcast(self, room_id: int, message: dict):
        connections = list(
            self.active_connections.get(room_id, set())
        )

        async def send_to_client(websocket):
            try:
                await self.send_personal_message(
                    websocket, message
                )
            except Exception:
                self.disconnect(websocket, room_id)

        await asyncio.gather(
            *(send_to_client(ws) for ws in connections)
        )

    def connection_count(self):
        return sum(
            len(connections)
            for connections in self.active_connections.values()
        )


manager = ConnectionManager()
