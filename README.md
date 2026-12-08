# Campus Chat Room

Real-time client-server messaging system built for **CSEN 503** (Winter 2026) using Python, FastAPI, Uvicorn, and SQLite.

## Features

- **Dual Application-Layer Protocols:**
  - **HTTP REST + 500 ms Polling** (`POST /api/messages`, `GET /api/messages`)
  - **WebSocket** (`/ws/{room_id}?token=...`) with separate `ack` events, 5s heartbeat ping/timeout, and 2s send timeout
- **User Registration & Persistent Storage:** `scrypt` + random salt password hashing, signed access tokens, and SQLite persistence across restarts and devices.
- **Private & Group Chat:** Isolated 1-to-1 rooms and multi-member group rooms (3+ members) with integer `room_id` routing.
- **Live Server Statistics & QR Join:** Real-time metrics dashboard at `/stats` (`/api/stats`) and QR code SVG at `/api/qr.svg`.

## Project Structure

```text
campuschatroom/
├── server/
│   ├── main.py          # FastAPI app entrypoint, router mounting, LAN URL banner
│   ├── db.py            # SQLite schema, users, rooms, messages, duplicate prevention
│   ├── common.py        # Password hashing (scrypt) and signed token helpers
│   ├── rest_api.py      # HTTP REST endpoints (/api/register, /login, /rooms, /messages)
│   ├── manager.py       # Room-based WebSocket ConnectionManager with per-socket locks
│   ├── ws_api.py        # WebSocket endpoint (/ws/{room_id}?token=...)
│   └── stats.py         # Live metrics tracker, /api/stats, /stats, /api/qr.svg
├── client/
│   ├── index.html       # Mobile-friendly chat web interface
│   ├── style.css        # Responsive styling
│   ├── app.js           # HTTP polling, WebSocket, outbox, and cursor sync
│   └── stats.html       # Live server statistics & QR join dashboard
├── tests/
│   ├── test_db.py
│   ├── test_rest_api.py
│   ├── test_manager.py
│   ├── test_websocket.py
│   ├── test_reliability.py
│   ├── test_stats.py
│   ├── test_cross_protocol.py
│   ├── test_integration_checks.py
│   └── latency_test.py  # HTTP vs WS, scalability (2/5/10/20), private vs group benchmarks
├── bench/               # Raw benchmark JSON and summary tables
├── docs/
│   ├── CSEN503_Design_Report.pdf  # Final 2-page design & evaluation report
│   ├── protocol.md                # Shared communication protocol specification
│   ├── report.md                  # Markdown source for the design report
│   └── student4_report.md
└── requirements.txt
```

## Setup & Running the Server

1. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

2. **Start the server (accessible on LAN / hotspot):**
   ```powershell
   python -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 5 --ws-ping-timeout 5
   ```

3. **Open the live stats dashboard & QR code:**
   - On the server laptop: `http://127.0.0.1:8000/stats`
   - On phones (same Wi-Fi / hotspot): scan the QR code or open `http://<SERVER_LAN_IP>:8000`

4. **Windows Firewall (if phones cannot connect):**
   Allow inbound TCP traffic on port `8000` in Windows Defender Firewall, and ensure the Wi-Fi hotspot does not have client isolation enabled.

## Running Tests & Benchmarks

```powershell
# Unit tests
python -m pytest tests/test_db.py tests/test_manager.py tests/test_stats.py tests/test_cross_protocol.py tests/test_integration_checks.py

# Performance benchmarks (writes bench/results.json and bench/summary.md)
python -m tests.latency_test
```
