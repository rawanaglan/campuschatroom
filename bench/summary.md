# Performance Benchmark Results

- Samples per scenario: 20 messages
- HTTP polling interval: 500 ms
- Transport: TCP (localhost)

## 1. HTTP Polling vs. WebSocket

| Protocol | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| websocket | 20 | 34.46 | 34.98 | 36.87 | 37.06 |
| http_polling_500ms | 20 | 326.59 | 349.46 | 578.94 | 596.63 |

## 2. Scalability (WebSocket)

| Clients | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2_clients | 20 | 34.46 | 34.98 | 36.87 | 37.06 |
| 5_clients | 80 | 37.98 | 37.55 | 42.85 | 45.84 |
| 10_clients | 180 | 40.48 | 40.17 | 46.03 | 49.26 |
| 20_clients | 380 | 44.48 | 44.08 | 60.52 | 72.67 |

## 3. Private Chat vs. Group Chat (WebSocket)

| Chat Type | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| private_2_members | 20 | 37.2 | 33.5 | 56.22 | 113.59 |
| group_5_members | 80 | 32.83 | 30.08 | 46.88 | 58.64 |
