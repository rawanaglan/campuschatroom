
import asyncio

from server.manager import ConnectionManager
from tests.test_manager import FakeWebSocket


def test_lock_wait_timeout():

    async def run_test():
        manager = ConnectionManager()
        client = FakeWebSocket()

        await manager.connect(client, 1, 100)

        lock = manager.send_locks[client]

        await lock.acquire()

        try:
            await manager.broadcast(1, {
                "content": "Lock timeout test"
            })

            assert not manager.is_connected(client, 1)
            assert client.closed is True
            assert client.close_code == 1011
            assert client.messages == []
            assert manager.connection_count() == 0

        finally:
            lock.release()

    asyncio.run(run_test())


def test_removed_client_queued_message():

    async def run_test():
        manager = ConnectionManager()
        client = FakeWebSocket()

        await manager.connect(client, 1, 100)

        lock = manager.send_locks[client]

        await lock.acquire()

        task = asyncio.create_task(
            manager.send_personal_message(
                client,
                {"content": "Queued message"}
            )
        )

        await asyncio.sleep(0.05)

        manager.disconnect(client, 1)

        lock.release()

        await task

        assert client.messages == []
        assert not manager.is_connected(client, 1)
        assert client not in manager.send_locks
        assert client not in manager.connection_users

    asyncio.run(run_test())
def test_concurrent_presence_updates():

    async def run_test():
        manager = ConnectionManager()

        client1 = FakeWebSocket()
        client2 = FakeWebSocket()
        client3 = FakeWebSocket()

        await manager.connect(client1, 1, 100)

        await manager.broadcast_presence(1)

        await manager.connect(client2, 1, 200)
        await manager.connect(client3, 1, 300)

        await asyncio.gather(
            manager.broadcast_presence(1),
            manager.broadcast_presence(1),
            manager.broadcast_presence(1)
        )

        assert manager.online_user_count(1) == 3

        manager.disconnect(client2, 1)
        manager.disconnect(client3, 1)

        await asyncio.gather(
            manager.broadcast_presence(1),
            manager.broadcast_presence(1)
        )

        presence_counts = [
            message["online"]
            for message in client1.messages
            if message.get("type") == "presence"
        ]

        assert presence_counts == [1, 3, 3, 3, 1, 1]
        assert manager.online_user_count(1) == 1

    asyncio.run(run_test())
