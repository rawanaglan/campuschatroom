# Campus Chat Room — CSEN 503 Design & Evaluation Report

**Team:** Rawan Aglan (Student 1), Maya Lokma (Student 2), Fatma Sabry (Student 3), Assem Zohir (Student 4) | **Winter 2026**

## 1. IP Stack Design Decisions
- **Network & Link Layer:** Server binds `0.0.0.0:8000` on the demo laptop's Wi-Fi hotspot; LAN IPv4 is auto-detected (`server/stats.py`) and served via `/api/qr.svg` so all 4 phones join without editing code or config. Inbound TCP port `8000` is allowed in Windows Firewall.
- **Transport Layer:** Both HTTP REST and WebSocket run over **TCP** (port `8000`) for ordered, lossless delivery. WebSocket uses 5 s ping/timeout heartbeats and a **2 s per-socket send timeout** (`server/manager.py`) so a silent or closed phone never stalls other clients.
- **Application Layer:** FastAPI + Uvicorn serves the web client (`/`), live metrics dashboard (`/stats`), REST endpoints (`/api/*`), and WebSocket endpoint (`/ws/{room_id}`) from a single origin.

## 2. Application-Layer Protocols
- **Protocol A — HTTP REST + 500 ms Polling (`server/rest_api.py`, `client/app.js`):**
  - **Endpoints:** `POST /api/register`, `POST /api/login`, `GET /api/users`, `GET /api/rooms`, `POST /api/dm`, `POST /api/rooms`, `POST /api/messages`, `GET /api/messages?room_id=&last_seen=&limit=`, `GET /health`, `GET /api/stats`, `GET /api/qr.svg`.
  - **Fields & Rules:** Authenticated requests carry `Authorization: Bearer <token>`. Sending uses `{ client_id, room_id, content }`, where `client_id` is a client-generated unique string for idempotency, `room_id` is an integer, and `content` preserves exact UTF-8 characters (Arabic, newlines, tabs, quotes). Polling uses `last_seen` (highest received message `id`) every **500 ms**.
- **Protocol B — WebSocket (`/ws/{room_id}?token=...`, `server/ws_api.py`):**
  - **Message Types:** Client sends `{"client_id", "content"}` (or `{"type": "typing"}`). Server replies with `ack` (`{"type": "ack", "client_id", "id"}`), broadcasts `message` (`{"type": "message", "id", "client_id", "sender_id", "sender", "room_id", "content", "timestamp"}`), or sends `error` (`{"type": "error", "detail"}`).
  - **Rules:** Validates token and room membership before accepting; commits to SQLite before sending `ack` and broadcasting; retried `client_id` receives `ack` without duplicate broadcast.
- **How They Differ:** WebSocket keeps a persistent full-duplex TCP socket for immediate server push (`5.64 ms` mean) with minimal framing overhead. HTTP REST is stateless, uses request/response polling every 500 ms (`258.05 ms` mean, repeated headers), and uses `last_seen` cursors for synchronization and offline recovery.

## 3. Additional Functionalities
- **User Registration & Persistent Storage (`server/db.py`, `server/common.py`):**
  - **What it does:** Registers accounts, rejects wrong passwords, loads full chat history across devices, and preserves all accepted messages across server restarts.
  - **Main design decision:** Passwords are hashed with `scrypt` + random per-user salt; sessions use HMAC-signed tokens; SQLite enforces `client_id` uniqueness so concurrent retries never duplicate messages.
  - **Known limits:** Single-file SQLite limits high concurrent write throughput compared to a dedicated DB server; signed tokens have a fixed expiry without refresh tokens.
- **Group Chat (`server/db.py`, `server/rest_api.py`, `server/manager.py`):**
  - **What it does:** Supports multi-user rooms (3+ members) isolated from 1-to-1 chats, recovering missed group messages exactly once after offline periods.
  - **Main design decision:** DMs and groups share the `rooms` and `room_members` tables keyed by integer `room_id`; `ConnectionManager` maps each `room_id` to active sockets and broadcasts concurrently with `asyncio.gather`.
  - **Known limits:** Client opens one WebSocket per room rather than multiplexing all rooms on one socket; typing indicators work in WebSocket mode only.

## 4. Performance Evaluation (`tests/latency_test.py`, `bench/summary.md`)
- **Setup & Method:** Automated benchmark (`tests/latency_test.py`) over localhost TCP (`127.0.0.1:8000`, 0 m distance, clean SQLite DB per run), **20 messages per scenario** (~12–20 byte UTF-8 payloads). HTTP polling used a fixed 500 ms background poller with randomized send offsets.

| Metric 1: Protocol Comparison (2 clients) | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| WebSocket | 20 | 5.64 | 5.60 | 6.11 | 6.20 |
| HTTP REST (500 ms polling) | 20 | 258.05 | 228.42 | 516.87 | 517.44 |

- **Explanation:** WebSocket delivers frames immediately over an open TCP connection, while a 500 ms fixed-interval HTTP poller averages roughly half the poll period (~250 ms) plus HTTP request overhead.

| Metric 2: Scalability (WebSocket) | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 clients | 20 | 5.64 | 5.60 | 6.11 | 6.20 |
| 5 clients | 80 | 6.07 | 6.02 | 7.27 | 7.61 |
| 10 clients | 180 | 6.44 | 6.48 | 7.39 | 8.38 |
| 20 clients | 380 | 6.80 | 6.82 | 8.29 | 9.09 |

- **Explanation:** Concurrent `asyncio.gather` broadcasting keeps mean latency under `7 ms` up to 20 simultaneous clients with minimal fan-out overhead.

| Metric 3: Private vs. Group Chat (WebSocket) | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Private (2 members) | 20 | 5.23 | 5.20 | 5.63 | 6.36 |
| Group (5 members) | 80 | 5.50 | 5.58 | 6.17 | 6.31 |

- **Explanation:** Broadcasting to 4 receivers in a 5-member group adds only ~`0.27 ms` mean overhead compared to a 1-to-1 private chat.
