# Performance Benchmark Results

- Samples per scenario: 20 messages
- HTTP polling interval: 500 ms
- Transport: TCP (localhost)

## 1. HTTP Polling vs. WebSocket

| Protocol | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| websocket | 20 | 15.99 | 15.92 | 17.56 | 18.22 |
| http_polling_500ms | 20 | 565.48 | 565.92 | 595.25 | 596.74 |

## 2. Scalability (WebSocket)

| Clients | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2_clients | 20 | 15.99 | 15.92 | 17.56 | 18.22 |
| 5_clients | 80 | 33.71 | 34.29 | 40.22 | 42.16 |
| 10_clients | 180 | 33.94 | 33.26 | 41.34 | 48.72 |
| 20_clients | 380 | 43.41 | 43.46 | 57.94 | 61.92 |

## 3. Private Chat vs. Group Chat (WebSocket)

| Chat Type | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| private_2_members | 20 | 15.99 | 15.92 | 17.56 | 18.22 |
| group_5_members | 80 | 33.71 | 34.29 | 40.22 | 42.16 |
