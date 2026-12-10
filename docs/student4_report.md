# Student 4 Report Contribution (Draft — Bullet Points for 3-Page PDF)

## 1. Network, Link & Transport Layer Decisions
- **Local Network & Discovery:** Server binds to `0.0.0.0:8000` on the demo laptop's Wi-Fi hotspot; LAN IP is auto-detected at startup and exposed via `/api/qr.svg` so all four mobile clients join without manual code/config changes.
- **Transport Protocol:** Both HTTP REST and WebSocket run over **TCP** (port `8000`) to guarantee ordered, lossless byte delivery.
- **Firewall & Isolation:** Inbound TCP port `8000` is opened in Windows Defender Firewall, and hotspot client isolation is disabled so all phones reach the server.

## 2. Live Server Metrics & Monitoring (`server/stats.py`, `client/stats.html`)
- **Thread-Safe Tracking:** `ServerStats` uses a `threading.Lock()` to safely aggregate events from synchronous REST threadpool workers and asynchronous WebSocket coroutines.
- **Tracked Metrics:** Active WebSocket connections, active HTTP pollers (5 s TTL), unique active users, peak connections, total messages/bytes, rolling 10 s throughput (`msg/s` and `B/s`), and uptime.
- **Live Dashboard:** `/stats` polls `/api/stats` every `1000 ms` without page reloads, reflecting connects, disconnects (within ~5–10 s), and message bursts in real time.

## 3. Performance Evaluation (`tests/latency_test.py`, `bench/summary.md`)
- **Methodology:** 20 messages per scenario over localhost TCP using a clean SQLite DB; recorded mean, median, p95, and max end-to-end delivery latency.
- **Metric 1 — Protocol Comparison (HTTP 500 ms Polling vs. WebSocket, 2 clients):**
  - WebSocket: `5.64 ms` mean, `5.60 ms` median, `6.11 ms` p95, `6.20 ms` max.
  - HTTP Polling (500 ms): `258.05 ms` mean, `228.42 ms` median, `516.87 ms` p95, `517.44 ms` max.
  - **Explanation:** WebSocket pushes frames immediately over an open TCP socket, whereas a 500 ms fixed-interval HTTP poller averages ~half the polling interval (~250 ms) plus request/response overhead.
- **Metric 2 — Scalability (WebSocket across 2, 5, 10, 20 clients):**
  - 2 clients: `5.64 ms` mean | 5 clients: `6.07 ms` mean | 10 clients: `6.44 ms` mean | 20 clients: `6.80 ms` mean (`9.09 ms` max).
  - **Explanation:** Concurrent `asyncio.gather` broadcasting keeps mean latency under `7 ms` even at 20 clients with minimal fan-out overhead.
- **Metric 3 — Chat Type (Private 2-member vs. Group 5-member over WebSocket):**
  - Private (2 members): `5.23 ms` mean (`6.36 ms` max).
  - Group (5 members): `5.50 ms` mean (`6.31 ms` max).
  - **Explanation:** Group chat fans out to 4 receivers instead of 1, adding ~`0.27 ms` average overhead while maintaining sub-7 ms delivery.
