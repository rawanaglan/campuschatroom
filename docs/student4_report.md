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
  - WebSocket: `5.75 ms` mean, `5.77 ms` median, `6.24 ms` p95, `6.24 ms` max.
  - HTTP Polling (500 ms): `519.47 ms` mean, `519.13 ms` median, `525.46 ms` p95, `528.70 ms` max.
  - **Explanation:** WebSocket pushes frames immediately over an open TCP socket, whereas HTTP polling waits up to the 500 ms poll interval plus HTTP request/response overhead.
- **Metric 2 — Scalability (WebSocket across 2, 5, 10, 20 clients):**
  - 2 clients: `5.75 ms` mean | 5 clients: `6.28 ms` mean | 10 clients: `6.33 ms` mean | 20 clients: `7.63 ms` mean (`10.56 ms` max).
  - **Explanation:** Concurrent `asyncio.gather` broadcasting keeps mean latency under `8 ms` even at 20 clients with minimal fan-out overhead.
- **Metric 3 — Chat Type (Private 2-member vs. Group 5-member over WebSocket):**
  - Private (2 members): `5.75 ms` mean (`6.24 ms` max).
  - Group (5 members): `6.28 ms` mean (`9.43 ms` max).
  - **Explanation:** Group chat fans out to 4 receivers instead of 1, adding ~`0.5 ms` average overhead while maintaining sub-10 ms delivery.
