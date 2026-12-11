# Testing and Performance Results

This document records the testing completed for Campus Chat Room: automated tests, manual multi-client tests and performance benchmarks. All results below come from the current `main` branch.

## 1. Automated tests (pytest)

Run from the repository root:

```powershell
python -m pytest -v
```

**Result: 55 passed, 0 failed.** `tests/latency_test.py` is excluded in `pytest.ini` because it is a benchmark, not a pass/fail test.

| File | Tests | What it covers |
| --- | ---: | --- |
| `tests/test_rest_api.py` | 19 | Register, login, wrong password, token required, rooms, direct chats (same room from both sides, outsiders rejected), group creation and validation, group messages stay in the group, retry with the same `client_id` is not duplicated, special characters and edge whitespace stored exactly |
| `tests/test_db.py` | 11 | Schema creation, users, rooms, saving messages, duplicate `client_id`, paging with `last_seen`, concurrent direct-chat creation gives one room, atomic group creation, many simultaneous saves of one `client_id` store one message |
| `tests/test_manager.py` | 11 | WebSocket connect/disconnect, multiple connections, broadcast, room isolation, slow-client timeout, unique online users, presence events, closed-socket handling |
| `tests/test_integration_checks.py` | 7 | Lost save race over REST and WebSocket, same `client_id` over WebSocket then REST stored once, WebSocket and REST history agree, non-members and bad tokens rejected by both protocols |
| `tests/test_concurrency.py` | 3 | Lock wait timeout, queued message to a removed client, concurrent presence updates |
| `tests/test_stats.py` | 2 | Metrics tracking and the `/api/stats` endpoints |
| `tests/test_cross_protocol.py` | 1 | A message sent over REST reaches a WebSocket client exactly once |
| `tests/test_ack_failure.py` | 1 | A failed ACK does not stop the message from being broadcast |

### Live-server scripts

These four scripts run against a running server (`python -m uvicorn server.main:app --port 8000 --ws-ping-interval 5 --ws-ping-timeout 5`) with users `wstest01` and `wstest02` (password `Test12345`) registered. Run each with `python -m tests.<name>`. All passed:

| Script | Checks passed |
| --- | --- |
| `tests/test_websocket.py` | Login, two WebSocket clients connect, ACK received, both users receive the message |
| `tests/test_reliability.py` | Arabic, emojis and whitespace preserved; duplicate prevention; invalid JSON handled; empty message rejected; simultaneous messaging |
| `tests/test_typing.py` | Typing event received with correct room ID and sender |
| `tests/test_heartbeat.py` | Unresponsive client detected after **10.0 s** (5 s ping + 5 s timeout); presence count updated |

## 2. Multi-client testing setup

- **Server:** the team laptop runs `python -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 5 --ws-ping-timeout 5`.
- **Network:** all devices on the same Wi-Fi hotspot (client isolation off, inbound TCP 8000 allowed in Windows Firewall).
- **Clients:** four team phones open `http://<laptop-ip>:8000` or scan the QR code on `/stats`. No code or configuration is changed on a phone.
- **Monitoring:** the `/stats` dashboard shows active connections, WebSocket/HTTP clients, peak, totals and throughput, updated every second.
- **Phones:** auto-lock set to 10 minutes or more, so a locked screen does not drop the connection.

The same scenarios were also run automatically with four separate browser sessions (separate storage, like four phones) against the server, once with all clients on WebSocket, once with all on HTTP polling, and once mixed.

## 3. Protocol tests: HTTP, WebSocket and mixed

| Scenario | WebSocket | HTTP polling | Mixed |
| --- | :---: | :---: | :---: |
| Message circle A→B→C→D→A; each message appears only in the intended chat | ✅ | ✅ | |
| Back-and-forth replies without reloading | ✅ | ✅ | ✅ |
| Special characters (Arabic, quotes, braces, pipe, backslash, literal `\n` and `\t`, multi-line) arrive identical | ✅ | ✅ | ✅ (Arabic, quotes, backslash) |
| 5 fast messages arrive in order; two messages sent at the same moment both arrive | ✅ | ✅ | |
| Switching protocol in the chat header (⚡ WebSocket / 🔁 HTTP polling) mid-conversation: no loss, no duplicates | | | ✅ |

**Mixed** means one client on WebSocket and the other on HTTP polling, chatting with each other, then both switching protocol and continuing.

## 4. Private and group chat

| Check | Result |
| --- | :---: |
| Direct chats are private: a bystander client never sees another pair's messages | ✅ |
| Group of 3 created; every member receives the message | ✅ |
| Group member offline while others send; on reconnect, all missed group messages appear exactly once | ✅ |
| Group messages never appear in one-to-one chats | ✅ |
| Non-members are rejected by REST and WebSocket (automated) | ✅ |

## 5. Offline recovery and persistence

| Check | Result |
| --- | :---: |
| Client B goes offline; A sends 1, 2, 3; B comes back online without touching the screen: 1, 2, 3 appear once each, in order (both protocols) | ✅ |
| Message sent while offline shows "sending...", then is delivered exactly once after reconnect | ✅ |
| Closing a client's tab: the active-connection count drops from 4 to 3 within 10 s; other clients keep chatting | ✅ |
| Server restarted: users, chats and full message history are still there | ✅ |
| Wrong password rejected (HTTP 401); passwords stored as scrypt hashes | ✅ |

**How no loss and no duplicates are achieved:** every message is saved in the client's outbox (`localStorage`) with a unique `client_id` before sending. The server stores each `client_id` once (UNIQUE constraint). The client ignores message IDs it has already shown (`seen`). On reconnect, the client fetches every message after its last seen ID in each chat.

## 6. Performance benchmark methodology

- **Script:** `python -m tests.latency_test`, with the application server stopped. It starts its own server and writes `bench/results.json` (raw samples) and `bench/summary.md`.
- **Setup:** server laptop, TCP loopback (`127.0.0.1`), temporary SQLite database, 20 messages per scenario, short text payloads (5–7 bytes plus JSON overhead).
- **HTTP:** sends are spaced randomly 80–420 ms apart; the receiver polls every 500 ms.
- **Latency:** measured with `time.perf_counter()` from just before sending until the recipient receives the message, in one process (one clock).
- **Statistics:** mean, median, 95th percentile and maximum, in milliseconds.
- **Limit:** loopback only, so Wi-Fi distance and radio conditions are not included.

## 7. Performance results (`bench/summary.md`, 10 December 2026)

### Protocol comparison (2 clients)

| Protocol | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| WebSocket | 20 | **34.46** | 34.98 | 36.87 | 37.06 |
| HTTP polling (500 ms) | 20 | **326.59** | 349.46 | 578.94 | 596.63 |

WebSocket mean latency is 89.45% lower: the server pushes each message immediately, while HTTP has to wait for the next poll.

### WebSocket scalability

| Clients | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 20 | 34.46 | 34.98 | 36.87 | 37.06 |
| 5 | 80 | 37.98 | 37.55 | 42.85 | 45.84 |
| 10 | 180 | 40.48 | 40.17 | 46.03 | 49.26 |
| 20 | 380 | 44.48 | 44.08 | 60.52 | 72.67 |

Mean latency rises 29.1% from 2 to 20 clients. Broadcasts are sent concurrently (`asyncio.gather`), so more receivers add little delay.

### Private vs group chat (WebSocket, separate runs)

| Chat type | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Private (2 members) | 20 | 37.20 | 33.50 | 56.22 | 113.59 |
| Group (5 members) | 80 | 32.83 | 30.08 | 46.88 | 58.64 |

The private mean is raised by one 113.59 ms outlier. The medians (33.50 vs 30.08 ms) are close, so this run does not show that groups are faster.