
import asyncio
from server.manager import ConnectionManager


class FakeWebSocket:

    def __init__(self):
        self.accepted = False
        self.messages = []
        self.closed = False
        self.close_code = None

    async def accept(self):
        self.accepted = True

    async def send_json(self, message):
        self.messages.append(message)

    async def close(self, code=1000):
        self.closed = True
        self.close_code = code


def test_connect():
    manager = ConnectionManager()
    client = FakeWebSocket()

    asyncio.run(manager.connect(client, 1))

    assert client.accepted
    assert manager.connection_count() == 1


def test_disconnect():
    manager = ConnectionManager()
    client = FakeWebSocket()

    asyncio.run(manager.connect(client, 1))
    manager.disconnect(client, 1)

    assert manager.connection_count() == 0


def test_multiple_connections():
    manager = ConnectionManager()
    client1 = FakeWebSocket()
    client2 = FakeWebSocket()

    asyncio.run(manager.connect(client1, 1))
    asyncio.run(manager.connect(client2, 1))

    assert manager.connection_count() == 2


def test_broadcast():
    manager = ConnectionManager()
    client1 = FakeWebSocket()
    client2 = FakeWebSocket()

    asyncio.run(manager.connect(client1, 1))
    asyncio.run(manager.connect(client2, 1))

    message = {"content": "Hello"}

    asyncio.run(manager.broadcast(1, message))

    assert client1.messages == [message]
    assert client2.messages == [message]


def test_room_isolation():
    manager = ConnectionManager()
    client1 = FakeWebSocket()
    client2 = FakeWebSocket()

    asyncio.run(manager.connect(client1, 1))
    asyncio.run(manager.connect(client2, 2))

    message = {"content": "Private message"}

    asyncio.run(manager.broadcast(1, message))

    assert client1.messages == [message]
    assert client2.messages == []


def test_slow_client_timeout():

    class SlowWebSocket(FakeWebSocket):
        async def send_json(self, message):
            await asyncio.sleep(10)

    async def run_test():
        manager = ConnectionManager()

        slow_client = SlowWebSocket()
        normal_client = FakeWebSocket()

        await manager.connect(slow_client, 1)
        await manager.connect(normal_client, 1)

        message = {"content": "Timeout test"}

        await manager.broadcast(1, message)

        assert normal_client.messages == [message]
        assert manager.connection_count() == 1
        assert slow_client not in manager.send_locks

    asyncio.run(run_test())


def test_unique_online_users():

    async def run_test():
        manager = ConnectionManager()

        client1 = FakeWebSocket()
        client2 = FakeWebSocket()
        client3 = FakeWebSocket()

        await manager.connect(client1, 1, 100)
        await manager.connect(client2, 1, 100)
        await manager.connect(client3, 1, 200)

        assert manager.connection_count() == 3
        assert manager.online_user_count(1) == 2
        assert manager.online_user_count() == 2

        manager.disconnect(client1, 1)
        assert manager.online_user_count(1) == 2

        manager.disconnect(client2, 1)
        assert manager.online_user_count(1) == 1

        manager.disconnect(client3, 1)
        assert manager.online_user_count(1) == 0

    asyncio.run(run_test())


def test_presence_events():

    async def run_test():
        manager = ConnectionManager()

        client1 = FakeWebSocket()
        client2 = FakeWebSocket()
        client3 = FakeWebSocket()

        await manager.connect(client1, 1, 100)
        await manager.connect(client2, 1, 200)
        await manager.connect(client3, 2, 300)

        await manager.broadcast_presence(1)

        expected = {
            "type": "presence",
            "room_id": 1,
            "online": 2
        }

        assert client1.messages[-1] == expected
        assert client2.messages[-1] == expected
        assert client3.messages == []

        manager.disconnect(client2, 1)
        await manager.broadcast_presence(1)

        assert client1.messages[-1] == {
            "type": "presence",
            "room_id": 1,
            "online": 1
        }

    asyncio.run(run_test())


def test_presence_after_slow_client_timeout():

    class SlowWebSocket(FakeWebSocket):
        async def send_json(self, message):
            await asyncio.sleep(10)

    async def run_test():
        manager = ConnectionManager()

        slow_client = SlowWebSocket()
        normal_client = FakeWebSocket()

        await manager.connect(slow_client, 1, 100)
        await manager.connect(normal_client, 1, 200)

        assert manager.online_user_count(1) == 2

        message = {"content": "Timeout test"}

        await manager.broadcast(1, message)

        assert manager.connection_count() == 1
        assert manager.online_user_count(1) == 1
        assert normal_client.messages[0] == message

        assert normal_client.messages[-1] == {
            "type": "presence",
            "room_id": 1,
            "online": 1
        }

    asyncio.run(run_test())


def test_physical_socket_closure():

    class FailingWebSocket(FakeWebSocket):
        async def send_json(self, message):
            raise RuntimeError("Simulated send failure")

    async def run_test():
        manager = ConnectionManager()

        client = FailingWebSocket()

        await manager.connect(client, 1, 100)

        await manager.broadcast(1, {
            "content": "Test closure"
        })

        assert client.closed is True
        assert client.close_code == 1011
        assert manager.connection_count() == 0
        assert manager.online_user_count() == 0
        assert client not in manager.send_locks
        assert client not in manager.connection_users
        assert 1 not in manager.active_connections

    asyncio.run(run_test())


def test_removed_client_connection_status():

    async def run_test():
        manager = ConnectionManager()

        client = FakeWebSocket()

        await manager.connect(client, 1, 100)

        assert manager.is_connected(client, 1)
        assert not manager.is_connected(client, 2)

        manager.disconnect(client, 1)

        assert not manager.is_connected(client, 1)
        assert client not in manager.send_locks
        assert client not in manager.connection_users
        assert manager.connection_count() == 0

    asyncio.run(run_test())
