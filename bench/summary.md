# Performance Benchmark Results

- Samples per scenario: 20 messages
- HTTP polling interval: 500 ms
- Transport: TCP (localhost)

## 1. HTTP Polling vs. WebSocket

| Protocol | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| websocket | 20 | 5.75 | 5.77 | 6.24 | 6.24 |
| http_polling_500ms | 20 | 519.47 | 519.13 | 525.46 | 528.7 |

## 2. Scalability (WebSocket)

| Clients | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2_clients | 20 | 5.75 | 5.77 | 6.24 | 6.24 |
| 5_clients | 80 | 6.28 | 6.01 | 7.76 | 9.43 |
| 10_clients | 180 | 6.33 | 6.35 | 7.18 | 7.59 |
| 20_clients | 380 | 7.63 | 7.65 | 9.28 | 10.56 |

## 3. Private Chat vs. Group Chat (WebSocket)

| Chat Type | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| private_2_members | 20 | 5.75 | 5.77 | 6.24 | 6.24 |
| group_5_members | 80 | 6.28 | 6.01 | 7.76 | 9.43 |
