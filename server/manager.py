
import asyncio

from fastapi import WebSocket


class ConnectionManager:

    def __init__(self):
        self.active_connections = {}
        self.send_locks = {}
        self.connection_users = {}
        self.presence_locks = {}

    async def connect(
        self, websocket: WebSocket, room_id: int,
        user_id: int = None
    ):
        await websocket.accept()

        if room_id not in self.active_connections:
            self.active_connections[room_id] = set()

        self.active_connections[room_id].add(websocket)
        self.send_locks[websocket] = asyncio.Lock()
        self.connection_users[websocket] = user_id

    def disconnect(self, websocket: WebSocket, room_id: int):
        if room_id in self.active_connections:
            self.active_connections[room_id].discard(websocket)

            if not self.active_connections[room_id]:
                del self.active_connections[room_id]

        self.send_locks.pop(websocket, None)
        self.connection_users.pop(websocket, None)

    def is_connected(self, websocket: WebSocket, room_id: int):
        return websocket in self.active_connections.get(
            room_id, set()
        )

    async def close_connection(
        self, websocket: WebSocket, room_id: int
    ):
        self.disconnect(websocket, room_id)

        try:
            await asyncio.wait_for(
                websocket.close(code=1011),
                timeout=2.0
            )
        except Exception:
            pass

    async def send_personal_message(
        self, websocket: WebSocket, message: dict
    ):
        lock = self.send_locks.get(websocket)

        if lock is None:
            return

        async def send_with_lock():
            async with lock:

                if self.send_locks.get(websocket) is not lock:
                    return

                await websocket.send_json(message)

        await asyncio.wait_for(
            send_with_lock(),
            timeout=2.0
        )

    async def _broadcast_once(
        self, room_id: int, message: dict
    ):
        connections = list(
            self.active_connections.get(room_id, set())
        )

        async def send_to_client(websocket):
            try:
                await self.send_personal_message(
                    websocket, message
                )
            except Exception:
                await self.close_connection(
                    websocket, room_id
                )

        await asyncio.gather(
            *(send_to_client(ws) for ws in connections)
        )

    async def broadcast(self, room_id: int, message: dict):

        if message.get("type") == "presence":
            await self.broadcast_presence(room_id)
            return

        previous_count = self.online_user_count(room_id)

        await self._broadcast_once(room_id, message)

        current_count = self.online_user_count(room_id)

        if current_count != previous_count:
            await self.broadcast_presence(room_id)

    def connection_count(self):
        return sum(
            len(connections)
            for connections in self.active_connections.values()
        )

    def online_user_count(self, room_id: int = None):
        if room_id is None:
            connections = self.connection_users.keys()
        else:
            connections = self.active_connections.get(
                room_id, set()
            )

        users = {
            self.connection_users.get(ws)
            for ws in connections
            if self.connection_users.get(ws) is not None
        }

        return len(users)

    async def broadcast_presence(self, room_id: int):

        if room_id not in self.presence_locks:
            self.presence_locks[room_id] = asyncio.Lock()

        lock = self.presence_locks[room_id]

        async with lock:

            while True:
                previous_count = self.online_user_count(room_id)

                message = {
                    "type": "presence",
                    "room_id": room_id,
                    "online": previous_count
                }

                await self._broadcast_once(room_id, message)

                current_count = self.online_user_count(room_id)

                if current_count == previous_count:
                    break


manager = ConnectionManager()
