
"""
Integration checks between the REST API and the WebSocket endpoint.

They cover:
  1. REST-to-WebSocket message delivery.
  2. Duplicate client_id handling and simultaneous saves.
  3. Shared message history between both protocols.
  4. Room membership and authentication.

Everything runs in-process with a temporary database.
"""

import threading

import pytest
from fastapi.testclient import TestClient

import server.db as db
from server.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test_chatroom.db")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def register(client, username):
    data = client.post(
        "/api/register",
        json={"username": username, "password": "password123"}
    ).json()

    token = data["access_token"]

    return token, {"Authorization": f"Bearer {token}"}


def general_room(client, headers):
    return client.get(
        "/api/rooms", headers=headers
    ).json()["rooms"][0]["room_id"]


def receive_event(websocket, *expected_types):
    """
    Skip presence events while checking the expected
    application-level message or acknowledgement.
    """

    while True:
        frame = websocket.receive_json()

        if frame["type"] == "presence":
            continue

        assert frame["type"] in expected_types
        return frame


# ==========================================
# 2. DUPLICATE client_id IS SAFE
# ==========================================

def test_many_simultaneous_saves_of_one_client_id_store_one_message(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test_chatroom.db")
    db.init_db()

    user = db.register_user("alice", "hash")
    room_id = db.get_rooms()[0]["room_id"]

    results, errors = [], []
    start_together = threading.Barrier(8)

    def save():
        start_together.wait()

        try:
            results.append(
                db.save_message(
                    "dup-1", user["user_id"], room_id, "hello"
                )
            )
        except Exception as error:
            errors.append(repr(error))

    threads = [
        threading.Thread(target=save)
        for _ in range(8)
    ]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    assert errors == []
    assert sum(r["created"] for r in results) == 1
    assert len(db.get_messages(room_id)) == 1


def force_save_race(monkeypatch):
    """
    Reproduce a race where the initial duplicate check
    misses and the INSERT collides with the UNIQUE
    constraint.
    """

    real_get_connection = db.get_connection
    state = {"armed": True}

    class RacingConnection:
        def __init__(self, connection):
            self.connection = connection

        def execute(self, sql, params=()):
            if state["armed"] and "WHERE messages.client_id" in sql:
                state["armed"] = False

                return self.connection.execute(
                    "SELECT * FROM messages WHERE 0"
                )

            return self.connection.execute(sql, params)

        def __getattr__(self, name):
            return getattr(self.connection, name)

    monkeypatch.setattr(
        db,
        "get_connection",
        lambda: RacingConnection(real_get_connection())
    )


def test_rest_reports_a_lost_save_race_as_a_duplicate_not_an_error(
    client, monkeypatch
):
    _, headers = register(client, "alice")
    room_id = general_room(client, headers)

    body = {
        "client_id": "dup",
        "room_id": room_id,
        "content": "hi"
    }

    assert client.post(
        "/api/messages",
        headers=headers,
        json=body
    ).status_code == 201

    force_save_race(monkeypatch)

    response = client.post(
        "/api/messages",
        headers=headers,
        json=body
    )

    assert response.status_code == 201
    assert response.json()["created"] is False


def test_websocket_survives_a_lost_save_race(client, monkeypatch):
    token, headers = register(client, "alice")
    room_id = general_room(client, headers)

    client.post(
        "/api/messages",
        headers=headers,
        json={
            "client_id": "dup",
            "room_id": room_id,
            "content": "hi"
        }
    )

    force_save_race(monkeypatch)

    with client.websocket_connect(
        f"/ws/{room_id}?token={token}"
    ) as ws:

        ws.send_json({
            "client_id": "dup",
            "content": "hi"
        })

        # The duplicate still receives a normal ACK.
        ack = receive_event(ws, "ack")
        assert ack["client_id"] == "dup"

        # Verify that the socket remains usable.
        ws.send_json({
            "client_id": "next",
            "content": "still connected"
        })

        ack = receive_event(ws, "ack")
        assert ack["client_id"] == "next"


def test_same_client_id_over_websocket_then_rest_is_stored_once(client):
    token, headers = register(client, "alice")
    room_id = general_room(client, headers)

    with client.websocket_connect(
        f"/ws/{room_id}?token={token}"
    ) as ws:

        ws.send_json({
            "client_id": "same-1",
            "content": "once"
        })

        ack = receive_event(ws, "ack")
        assert ack["client_id"] == "same-1"

        message = receive_event(ws, "message")
        assert message["client_id"] == "same-1"
        assert message["content"] == "once"

    retry = client.post(
        "/api/messages",
        headers=headers,
        json={
            "client_id": "same-1",
            "room_id": room_id,
            "content": "once"
        }
    )

    assert retry.json()["created"] is False

    history = client.get(
        "/api/messages",
        params={"room_id": room_id},
        headers=headers
    ).json()["messages"]

    assert len(history) == 1


# ==========================================
# 3. WEBSOCKET <-> REST HISTORY
# ==========================================

def test_websocket_message_is_in_rest_history_and_rest_message_after_it(
    client
):
    alice_token, alice = register(client, "alice")
    _, bob = register(client, "bob")
    room_id = general_room(client, alice)

    with client.websocket_connect(
        f"/ws/{room_id}?token={alice_token}"
    ) as ws:

        ws.send_json({
            "client_id": "w-1",
            "content": "via websocket"
        })

        receive_event(ws, "ack", "message")

    history = client.get(
        "/api/messages",
        params={"room_id": room_id},
        headers=bob
    ).json()["messages"]

    assert [m["content"] for m in history] == ["via websocket"]
    assert history[0]["sender"] == "alice"

    client.post(
        "/api/messages",
        headers=bob,
        json={
            "client_id": "r-1",
            "room_id": room_id,
            "content": "via rest"
        }
    )

    newer = client.get(
        "/api/messages",
        params={
            "room_id": room_id,
            "last_seen": history[-1]["id"]
        },
        headers=alice
    ).json()["messages"]

    assert [m["content"] for m in newer] == ["via rest"]


# ==========================================
# 4. AUTHORIZATION IS THE SAME ON BOTH
# ==========================================

def test_non_member_is_rejected_by_rest_and_websocket(client):
    _, alice = register(client, "alice")
    bob_token, _ = register(client, "bob")
    carol_token, carol = register(client, "carol")

    dm_id = client.post(
        "/api/dm",
        headers=alice,
        json={"username": "bob"}
    ).json()["room"]["room_id"]

    # REST
    assert client.get(
        "/api/messages",
        params={"room_id": dm_id},
        headers=carol
    ).status_code == 403

    assert client.post(
        "/api/messages",
        headers=carol,
        json={
            "client_id": "c-1",
            "room_id": dm_id,
            "content": "x"
        }
    ).status_code == 403

    # WebSocket
    with pytest.raises(Exception):
        with client.websocket_connect(
            f"/ws/{dm_id}?token={carol_token}"
        ) as ws:
            ws.receive_json()

    # A real member can use the same room.
    with client.websocket_connect(
        f"/ws/{dm_id}?token={bob_token}"
    ) as ws:

        ws.send_json({
            "client_id": "b-1",
            "content": "hi"
        })

        receive_event(ws, "ack", "message")


def test_bad_tokens_and_unknown_rooms_are_rejected_by_both(client):
    token, headers = register(client, "alice")
    room_id = general_room(client, headers)

    assert client.get(
        "/api/rooms",
        headers={"Authorization": "Bearer junk"}
    ).status_code == 401

    for path in (
        f"/ws/{room_id}?token=junk",
        f"/ws/{room_id}",
        f"/ws/9999?token={token}",
    ):
        with pytest.raises(Exception):
            with client.websocket_connect(path) as ws:
                ws.receive_json()
