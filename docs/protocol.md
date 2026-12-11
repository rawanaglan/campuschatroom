
# Campus Chat Room - Shared Communication Protocol Specification

## 1. Transport and Addressing

- Transport Protocol: TCP
- Server Port: 8000
- Data Format: JSON (UTF-8)
- Authentication: Signed access tokens issued by /api/login
- Room Identifier: Integer room_id
- Backend: FastAPI
- Database: SQLite

Messages are designed to preserve whitespace, newlines,
Arabic text, and special characters.

---

## 2. Protocol 1: HTTP REST + 500 ms Polling

### Endpoints

- `POST /api/register` - Register a new user (`username`, `password`).
- `POST /api/login` - Authenticate and receive `{ access_token, user }`.
- `GET /api/users` - List registered users.
- `GET /api/rooms` - List rooms the authenticated user belongs to.
- `POST /api/dm` - Create or return a private room (`{ username }`).
- `POST /api/rooms` - Create a group room (`{ room_name, members }`).
- `POST /api/messages` - Send a message.
- `GET /api/messages` - Retrieve message history and missed messages.
- `GET /health` - Server health check.
- `GET /api/stats` - Retrieve live server metrics in JSON format.
- `GET /stats` - Live statistics dashboard.
- `GET /api/qr.svg` - QR code for the server LAN URL.

### Message Format

```json
{
    "client_id": "unique-message-id",
    "room_id": 2,
    "content": "Hello"
}
```

- client_id: Client-generated unique message identifier.
- room_id: Integer identifying the destination room.
- content: Message text.

### Polling and Synchronization

GET /api/messages?room_id={id}&last_seen={cursor}&limit={n}

The client polls every 500 ms to retrieve new messages.

The last_seen cursor identifies the latest received
database message ID.

The limit parameter controls the number of messages
returned.

### Rules

- Authenticated requests include an Authorization
  Bearer token.
- Messages are stored in SQLite before the server
  confirms successful storage.
- Duplicate client_id values return the existing
  message without creating another copy.
- Missed messages can be retrieved using last_seen.

---

## 3. Protocol 2: WebSocket

### Connection

ws://SERVER_IP:8000/ws/{room_id}?token=ACCESS_TOKEN

The access token is obtained through the REST login endpoint.

The server validates the token, user identity, and room
membership before accepting the connection.

### Client-to-Server Message

```json
{
    "client_id": "unique-message-id",
    "content": "Hello everyone"
}
```

- client_id: Client-generated unique message identifier.
- content: Non-empty message text.
- room_id: Obtained from the WebSocket connection URL.

The client_id supports duplicate prevention during retries.

### Server Acknowledgement

```json
{
    "type": "ack",
    "client_id": "unique-message-id",
    "id": 123
}
```

The acknowledgement confirms that the message has been
stored or recognized as an existing message.

### Server Message Broadcast

```json
{
    "type": "message",
    "id": 123,
    "client_id": "unique-message-id",
    "sender_id": 1,
    "sender": "username",
    "room_id": 2,
    "content": "Hello everyone",
    "timestamp": "2026-12-08T19:00:00+00:00"
}
```

New messages are broadcast to connected room members,
including the sender.

Duplicate messages are acknowledged without being
broadcast again.

### Error Message

```json
{
    "type": "error",
    "detail": "Error description"
}
```

The server validates JSON, message identifiers, content,
authentication, and room access.

Unauthorized connections are rejected.

---

## 4. Presence Events

```json
{
    "type": "presence",
    "room_id": 2,
    "online": 3
}
```

Presence events report the number of unique connected
WebSocket users in a room.

Multiple connections belonging to the same user are
counted as one online user.

Presence updates are serialized using a room-level lock.

---

## 5. Typing Indicator

Client request:

```json
{
    "type": "typing"
}
```

Server broadcast:

```json
{
    "type": "typing",
    "room_id": 2,
    "sender": "username"
}
```

Typing events are temporary and are not stored in SQLite.

The client is responsible for limiting typing requests
and ignoring its own typing notifications.

---

## 6. Connection Management

The connection manager maintains:

- Active WebSocket connections grouped by room.
- Individual sending locks for each connection.
- User identities associated with connections.
- Presence locks for individual rooms.

Messages are sent concurrently to room members.

Each connection has a two-second sending timeout,
including time spent waiting for its sending lock.

Failed connections are removed from the connection
manager, and socket closure is attempted.

Removed connections are checked before queued messages
are sent.

---

## 7. Heartbeat and Offline Recovery

Recommended Uvicorn configuration:

- Ping interval: 5 seconds.
- Ping timeout: 5 seconds.
- Sending timeout: 2 seconds.

WebSocket protocol-level heartbeat frames help detect
unresponsive clients.

Disconnected clients are removed from the active
connection registry.

Clients can reconnect and retrieve missed message
history through the REST API.

Pending messages can be retried using their original
client_id to prevent duplicate storage.

---

## 8. Message Reliability

- Messages are stored before acknowledgements are sent.
- Unique client identifiers prevent duplicate storage.
- Only newly stored messages are broadcast.
- Message history supports offline synchronization.
- If acknowledgement delivery fails after storage,
  the server still attempts to broadcast the stored
  message to the remaining connected users.

---

## 9. Server Statistics

The statistics module provides live server monitoring.

WebSocket connection and disconnection events update
connection statistics.

Newly stored messages contribute to message throughput
statistics.

Available monitoring endpoints:

- /api/stats - Statistics in JSON format.
- /stats - Live statistics dashboard.
- /api/qr.svg - Server LAN URL QR code.

---

## 10. Protocol Comparison

| Aspect | HTTP REST Polling | WebSocket |
| --- | --- | --- |
| Connection model | Request-response | Persistent full-duplex |
| Message delivery | Client polling | Server push |
| Polling interval | 500 ms | Not required |
| Latency | Depends on polling and network delay | Depends on network and server processing |
| Overhead | Repeated HTTP requests and headers | Smaller frames after handshake |
| Offline recovery | last_seen cursor | Reconnection and REST history retrieval |
| Duplicate prevention | client_id | client_id |
| Transport | TCP | TCP |

---

## 11. Frontend Integration

The frontend is served from the client directory.

Available endpoints:

- / - Chat frontend.
- /health - Server health status.
- /docs - Swagger API documentation.
- /api/... - REST API endpoints.
- /ws/{room_id} - WebSocket endpoint.
- /stats - Statistics dashboard.

API, statistics, and WebSocket routes are registered
before the frontend static file mount.

---

## 12. Running the Server

From the project root:

```bash
python -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 5 --ws-ping-timeout 5
```

Devices connected to the same local network can access
the server using the host computer's IPv4 address
and port 8000.

The host firewall must permit the required connection.

---

## 13. Testing

Implemented tests and integration checks cover:

- Registration and authentication.
- Database storage and message history.
- Connection registration and removal.
- Room broadcasting and isolation.
- Unique online user counting.
- Slow client handling.
- Sending lock timeouts.
- Queued message protection.
- Concurrent presence updates.
- Live WebSocket communication.
- Message acknowledgements.
- Message reliability.
- Duplicate prevention.
- Heartbeat timeout detection.
- Typing event delivery.
- Simulated acknowledgement failure recovery.
- Static frontend file serving.
- Local network accessibility.
- Performance measurements.

---

## 14. Integration Notes

The final integrated application must be tested using
both HTTP polling and WebSocket communication.

Cross-device testing must verify:

- Private and group conversations.
- Offline message synchronization.
- Message loss and duplication prevention.
- Simultaneous client connections.
- Graceful disconnection.
- Live server statistics.
- Persistent message history.

Acknowledgement failure recovery was previously
verified using a simulated failure.

Actual failed-send behavior under physical network
failure requires further integration testing.

All documented features must be verified against the
final integrated version before evaluation.
