
"""
Cross-protocol test: a message sent over HTTP (REST) must reach a phone
that is connected over WebSocket, live and exactly once.

Runs the real app in-process with a temporary database, so no server
needs to be started by hand.
"""

import pytest
from fastapi.testclient import TestClient

import server.db as db
from server.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test_chatroom.db")

    with TestClient(app) as test_client:
        yield test_client


def register(client, username):
    data = client.post(
        "/api/register",
        json={"username": username, "password": "password123"}
    ).json()

    return data["access_token"], {
        "Authorization": f"Bearer {data['access_token']}"
    }


def receive_message(websocket):
    while True:
        frame = websocket.receive_json()

        if frame["type"] == "presence":
            continue

        assert frame["type"] == "message"
        return frame


def test_rest_message_reaches_websocket_client_once(client):
    _, alice_headers = register(client, "alice")
    bob_token, _ = register(client, "bob")

    room_id = client.get(
        "/api/rooms", headers=alice_headers
    ).json()["rooms"][0]["room_id"]

    with client.websocket_connect(
        f"/ws/{room_id}?token={bob_token}"
    ) as bob_ws:

        def send(client_id, text):
            return client.post(
                "/api/messages",
                headers=alice_headers,
                json={
                    "client_id": client_id,
                    "room_id": room_id,
                    "content": text
                }
            )

        send("x-1", "first over HTTP")

        frame = receive_message(bob_ws)

        assert frame["type"] == "message"
        assert frame["content"] == "first over HTTP"
        assert frame["sender"] == "alice"

        # A retry must not be broadcast a second time.
        assert send(
            "x-1", "first over HTTP"
        ).json()["created"] is False

        send("x-2", "second over HTTP")

        # Verify that the retry was not broadcast.
        frame = receive_message(bob_ws)
        assert frame["content"] == "second over HTTP"
