# Campus Chat Room

Real-time client-server messaging system built for **CSEN 503** (Winter 2026) using Python, FastAPI, Uvicorn, and SQLite.

## Features

- **Dual Application-Layer Protocols:**
  - **HTTP REST + 500 ms Polling** (`POST /api/messages`, `GET /api/messages`)
  - **WebSocket** (`/ws/{room_id}?token=...`) with separate `ack` events, 5s heartbeat ping/timeout, and 2s send timeout.
- **User Registration & Persistent Storage:** `scrypt` + random salt password hashing, signed access tokens, and SQLite persistence across restarts and devices.
- **Private & Group Chat:** Isolated 1-to-1 rooms and multi-member group rooms with integer `room_id` routing.
- **Message Reliability:** Unique client-generated message identifiers, duplicate prevention, acknowledgements, and automatic offline synchronization.
- **Typing Indicators & Presence:** Real-time typing notifications and online user counts.
- **Live Server Statistics & QR Join:** Real-time metrics dashboard at `/stats` (`/api/stats`) and QR code SVG at `/api/qr.svg`.

## Project Structure

```text
campuschatroom/
├── server/
│   ├── main.py          # FastAPI application entrypoint
│   ├── db.py            # SQLite database and message storage
│   ├── common.py        # Password hashing and authentication
│   ├── rest_api.py      # HTTP REST endpoints
│   ├── manager.py       # WebSocket connection management
│   ├── ws_api.py        # WebSocket communication
│   └── stats.py         # Live statistics and QR code
├── client/
│   ├── index.html       # Mobile-friendly chat interface
│   ├── style.css        # Responsive styling
│   ├── app.js           # HTTP, WebSocket and synchronization
│   └── stats.html       # Live statistics dashboard
├── tests/               # Automated tests
│   └── latency_test.py  # Performance benchmarks
├── bench/
│   ├── results.json     # Raw benchmark results
│   └── summary.md       # Benchmark summary tables
├── docs/
│   ├── Campus_Chat_Room_Final_Report.pdf
│   ├── protocol.md
│   ├── report.md
│   └── student4_report.md
├── pytest.ini
├── README.md
└── requirements.txt
```

## Setup & Running the Server

### 1. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 2. Start the server

```powershell
python -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 5 --ws-ping-timeout 5
```

### 3. Access the application

On the server laptop:

- Chat interface: http://127.0.0.1:8000/
- Statistics dashboard: http://127.0.0.1:8000/stats
- API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

On mobile phones:

- Connect all devices to the same Wi-Fi network or hotspot.
- Scan the QR code displayed on the statistics dashboard.
- Alternatively, open `http://<SERVER_LAN_IP>:8000`.

### 4. Windows Firewall

If phones cannot connect, allow inbound TCP traffic on port 8000 in Windows Defender Firewall and ensure the Wi-Fi network does not have client isolation enabled.

## Running Tests & Benchmarks

Run the full automated test suite:

```powershell
python -m pytest -v
```

Stop the application server before running the performance benchmarks:

```powershell
python -m tests.latency_test
```

The benchmark generates:

- `bench/results.json`
- `bench/summary.md`

## Performance Evaluation

Three performance comparisons are implemented:

1. HTTP polling versus WebSocket latency.
2. WebSocket scalability with 2, 5, 10 and 20 clients.
3. Private chat versus group chat performance.

The benchmarks use TCP over localhost, with 20 messages sent per scenario and a 500 ms HTTP polling interval.

## Documentation

- `docs/protocol.md`: Shared communication protocol specification.
- `docs/Campus_Chat_Room_Final_Report.pdf`: Final design and performance evaluation report.
- `bench/summary.md`: Measured performance results.