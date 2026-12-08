# Shared Communication Protocol Specification

## Transport & Addressing
- **Transport Protocol:** TCP
- **Server Port:** `8000`
- **Data Format:** JSON (UTF-8, preserving whitespace, newlines, Arabic, and special characters)
- **Authentication:** Signed access tokens issued by `/api/login`
- **Room Identifier:** Integer `room_id`

---

## Protocol 1: HTTP REST + 500 ms Polling

### Endpoints
- `POST /api/register` — Register a new user (`username`, `password`)
- `POST /api/login` — Authenticate and receive `{ access_token, user }`
- `GET /api/users` — List registered users
- `GET /api/rooms` — List rooms the authenticated user belongs to
- `POST /api/dm` — Create or return a 1-to-1 private room (`{ username }`)
- `POST /api/rooms` — Create a group room (`{ room_name, members }`)
- `POST /api/messages` — Send `{ client_id, room_id, content }`
- `GET /api/messages?room_id={id}&last_seen={cursor}&limit={n}` — Poll/sync missed messages after message ID `last_seen` (client polls every **500 ms**)
- `GET /health` — Server health check
- `GET /api/stats` — Live server metrics JSON
- `GET /stats` — Live server statistics dashboard (HTML)
- `GET /api/qr.svg` — SVG QR code for the server LAN URL

### Rules
- Clients include `Authorization: Bearer <token>` on authenticated requests.
- Messages are stored in SQLite before returning `201 Created`.
- Duplicate `client_id` values return the existing message without creating a duplicate.

---

## Protocol 2: WebSocket

### Connection
`ws://<SERVER_IP>:8000/ws/{room_id}?token=<TOKEN>`

- Server validates `token` and checks room membership before accepting.
- Heartbeat: `ping_interval = 5s`, `ping_timeout = 5s`.
- Send timeout: `2s` per connection.

### Message Types

1. **Client -> Server (Send Message):**
   ```json
   {
     "client_id": "unique-message-id",
     "content": "Hello"
   }
   ```
   - `client_id`: Client-generated unique string used for idempotency/retries.
   - `content`: Non-empty message text (exact characters preserved).

2. **Server -> Client (Storage Acknowledgment):**
   ```json
   {
     "type": "ack",
     "client_id": "unique-message-id",
     "id": 42
   }
   ```
   - Sent only after the message is committed to SQLite.

3. **Server -> Room Clients (Broadcast Message):**
   ```json
   {
     "type": "message",
     "id": 42,
     "client_id": "unique-message-id",
     "sender_id": 1,
     "sender": "username",
     "room_id": 2,
     "content": "Hello",
     "timestamp": "2026-12-08T19:00:00+00:00"
   }
   ```
   - Broadcast only when `created == true` (retried `client_id` messages are ACKed without re-broadcasting).

4. **Server -> Client (Error):**
   ```json
   {
     "type": "error",
     "detail": "Error description"
   }
   ```

5. **Server -> Room Clients (Presence):**
   ```json
   {
     "type": "presence",
     "room_id": 2,
     "online": 3
   }
   ```

---

## Protocol Comparison: HTTP Polling vs. WebSocket

| Aspect | HTTP REST (500 ms Polling) | WebSocket |
| --- | --- | --- |
| **Connection Model** | Stateless request/response per call | Persistent full-duplex TCP connection |
| **Delivery Latency** | Bounded by polling interval (0–500 ms + RTT) | Immediate server push (< few ms on LAN) |
| **Overhead** | Repeated HTTP headers & queries every 500 ms | Minimal 2–14 byte framing after handshake |
| **Offline Recovery** | Uses `last_seen` cursor on `GET /api/messages` | Reconnects and drains outbox with original `client_id` |
