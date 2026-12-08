# Performance Benchmark Results

- Samples per scenario: 20 messages
- HTTP polling interval: 500 ms
- Transport: TCP (localhost)

## 1. HTTP Polling vs. WebSocket

| Protocol | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| websocket | 20 | 5.64 | 5.6 | 6.11 | 6.2 |
| http_polling_500ms | 20 | 258.05 | 228.42 | 516.87 | 517.44 |

## 2. Scalability (WebSocket)

| Clients | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2_clients | 20 | 5.64 | 5.6 | 6.11 | 6.2 |
| 5_clients | 80 | 6.07 | 6.02 | 7.27 | 7.61 |
| 10_clients | 180 | 6.44 | 6.48 | 7.39 | 8.38 |
| 20_clients | 380 | 6.8 | 6.82 | 8.29 | 9.09 |

## 3. Private Chat vs. Group Chat (WebSocket)

| Chat Type | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| private_2_members | 20 | 5.23 | 5.2 | 5.63 | 6.36 |
| group_5_members | 80 | 5.5 | 5.58 | 6.17 | 6.31 |
