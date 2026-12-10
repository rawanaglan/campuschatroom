import asyncio
import json
import math
import os
from pathlib import Path
import random
import statistics
import tempfile
import threading
import time
import uuid

import httpx
import uvicorn
import websockets


ROOT_DIR = Path(__file__).resolve().parent.parent
BENCH_DIR = ROOT_DIR / "bench"

HOST = "127.0.0.1"
PORT = 8765
BASE_URL = f"http://{HOST}:{PORT}"
WS_URL = f"ws://{HOST}:{PORT}"

NUM_MESSAGES = 20
POLL_SECONDS = 0.5


def get_percentile(sorted_list, pct):
    if not sorted_list:
        return 0.0
    pos = (len(sorted_list) - 1) * (pct / 100.0)
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return sorted_list[int(pos)]
    return sorted_list[low] * (high - pos) + sorted_list[high] * (pos - low)


def summarize(latencies):
    ordered = sorted(latencies)
    return {
        "samples": len(ordered),
        "mean_ms": round(statistics.mean(ordered), 2),
        "median_ms": round(statistics.median(ordered), 2),
        "p95_ms": round(get_percentile(ordered, 95), 2),
        "max_ms": round(max(ordered), 2),
        "min_ms": round(min(ordered), 2),
    }


def start_server(db_path):
    os.environ["DATABASE_PATH"] = db_path
    from server.main import app

    config = uvicorn.Config(
        app,
        host=HOST,
        port=PORT,
        log_level="warning",
        ws_ping_interval=5,
        ws_ping_timeout=5,
    )
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()

    for _ in range(100):
        try:
            if httpx.get(f"{BASE_URL}/api/stats", timeout=1.0).status_code == 200:
                return server, t
        except Exception:
            time.sleep(0.1)
    raise RuntimeError("Server did not start")


def setup_user(client, username, password="BenchPass123!"):
    r = client.post(f"{BASE_URL}/api/register", json={"username": username, "password": password})
    if r.status_code not in (201, 409):
        r.raise_for_status()
    login = client.post(f"{BASE_URL}/api/login", json={"username": username, "password": password})
    login.raise_for_status()
    data = login.json()
    return data["user"]["user_id"], data["access_token"]


def make_room(name, member_ids):
    from server.db import create_room, add_room_member

    room = create_room(name, member_ids[0])
    rid = room["room_id"]
    for uid in member_ids[1:]:
        add_room_member(rid, uid)
    return rid


async def benchmark_ws(room_id, tokens, count):
    latencies = []
    sockets = [await websockets.connect(f"{WS_URL}/ws/{room_id}?token={t}") for t in tokens]
    try:
        sender = sockets[0]
        receivers = sockets[1:]

        for i in range(count):
            cid = f"ws-{uuid.uuid4()}"
            t0 = time.perf_counter()
            await sender.send(json.dumps({"client_id": cid, "content": f"msg {i}"}))

            async def wait_sender():
                ack = False
                msg = False
                while not (ack and msg):
                    data = json.loads(await sender.recv())
                    if data.get("type") == "ack" and data.get("client_id") == cid:
                        ack = True
                    elif data.get("type") == "message" and data.get("client_id") == cid:
                        msg = True

            async def wait_recv(ws):
                while True:
                    data = json.loads(await ws.recv())
                    if data.get("type") == "message" and data.get("client_id") == cid:
                        return time.perf_counter()

            _, *times = await asyncio.gather(wait_sender(), *(wait_recv(r) for r in receivers))
            for t1 in times:
                latencies.append((t1 - t0) * 1000.0)
    finally:
        await asyncio.gather(*(ws.close() for ws in sockets), return_exceptions=True)

    return latencies


async def benchmark_http(room_id, sender_tok, recv_tok, count):
    latencies = []
    sent_times = {}
    stop_polling = asyncio.Event()
    all_received = asyncio.Event()
    rng = random.Random(42)

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        sh = {"Authorization": f"Bearer {sender_tok}"}
        rh = {"Authorization": f"Bearer {recv_tok}"}

        r0 = await client.get(f"/api/messages?room_id={room_id}&last_seen=0&limit=100", headers=rh)
        r0.raise_for_status()
        old = r0.json()["messages"]
        last_seen = old[-1]["id"] if old else 0

        async def background_poller():
            nonlocal last_seen
            while not stop_polling.is_set():
                poll = await client.get(
                    f"/api/messages?room_id={room_id}&last_seen={last_seen}&limit=100",
                    headers=rh,
                )
                poll.raise_for_status()
                t_recv = time.perf_counter()
                msgs = poll.json()["messages"]
                if msgs:
                    last_seen = msgs[-1]["id"]
                for m in msgs:
                    cid = m.get("client_id")
                    if cid in sent_times:
                        t_send = sent_times.pop(cid)
                        latencies.append((t_recv - t_send) * 1000.0)
                if len(latencies) >= count:
                    all_received.set()
                    break
                await asyncio.sleep(POLL_SECONDS)

        poller_task = asyncio.create_task(background_poller())
        try:
            for i in range(count):
                await asyncio.sleep(rng.uniform(0.08, 0.42))
                cid = f"http-{uuid.uuid4()}"
                sent_times[cid] = time.perf_counter()
                post = await client.post(
                    "/api/messages",
                    json={"client_id": cid, "room_id": room_id, "content": f"http {i}"},
                    headers=sh,
                )
                post.raise_for_status()
            await asyncio.wait_for(all_received.wait(), timeout=20.0)
        finally:
            stop_polling.set()
            await poller_task

    return latencies


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        server, thread = start_server(str(Path(tmp) / "bench.db"))
        try:
            with httpx.Client(timeout=10.0) as client:
                users = [setup_user(client, f"bench_user_{i:02d}") for i in range(1, 21)]

            ids = [u[0] for u in users]
            toks = [u[1] for u in users]

            r2 = make_room("Private Bench", ids[:2])
            r5 = make_room("Group 5 Bench", ids[:5])
            r10 = make_room("Scale 10 Bench", ids[:10])
            r20 = make_room("Scale 20 Bench", ids[:20])

            ws2 = await benchmark_ws(r2, toks[:2], NUM_MESSAGES)
            http2 = await benchmark_http(r2, toks[0], toks[1], NUM_MESSAGES)
            ws5 = await benchmark_ws(r5, toks[:5], NUM_MESSAGES)
            ws10 = await benchmark_ws(r10, toks[:10], NUM_MESSAGES)
            ws20 = await benchmark_ws(r20, toks[:20], NUM_MESSAGES)

            # Separate runs for Private (2 members) vs Group (5 members)
            ws_private = await benchmark_ws(r2, toks[:2], NUM_MESSAGES)
            ws_group = await benchmark_ws(r5, toks[:5], NUM_MESSAGES)

            results = {
                "config": {
                    "samples_per_scenario": NUM_MESSAGES,
                    "http_poll_interval_ms": int(POLL_SECONDS * 1000),
                    "transport": "TCP (localhost)",
                },
                "protocol_comparison": {
                    "websocket": summarize(ws2),
                    "http_polling_500ms": summarize(http2),
                },
                "scalability_ws": {
                    "2_clients": summarize(ws2),
                    "5_clients": summarize(ws5),
                    "10_clients": summarize(ws10),
                    "20_clients": summarize(ws20),
                },
                "chat_type_ws": {
                    "private_2_members": summarize(ws_private),
                    "group_5_members": summarize(ws_group),
                },
                "raw_latencies_ms": {
                    "ws_2_clients": [round(x, 3) for x in ws2],
                    "http_2_clients": [round(x, 3) for x in http2],
                    "ws_5_clients": [round(x, 3) for x in ws5],
                    "ws_10_clients": [round(x, 3) for x in ws10],
                    "ws_20_clients": [round(x, 3) for x in ws20],
                    "ws_private_2_members": [round(x, 3) for x in ws_private],
                    "ws_group_5_members": [round(x, 3) for x in ws_group],
                },
            }
            save_results(results)
        finally:
            server.should_exit = True
            thread.join(timeout=5.0)


def save_results(results):
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    (BENCH_DIR / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    lines = [
        "# Performance Benchmark Results",
        "",
        f"- Samples per scenario: {results['config']['samples_per_scenario']} messages",
        f"- HTTP polling interval: {results['config']['http_poll_interval_ms']} ms",
        f"- Transport: {results['config']['transport']}",
        "",
        "## 1. HTTP Polling vs. WebSocket",
        "",
        "| Protocol | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for k, s in results["protocol_comparison"].items():
        lines.append(f"| {k} | {s['samples']} | {s['mean_ms']} | {s['median_ms']} | {s['p95_ms']} | {s['max_ms']} |")

    lines += [
        "",
        "## 2. Scalability (WebSocket)",
        "",
        "| Clients | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for k, s in results["scalability_ws"].items():
        lines.append(f"| {k} | {s['samples']} | {s['mean_ms']} | {s['median_ms']} | {s['p95_ms']} | {s['max_ms']} |")

    lines += [
        "",
        "## 3. Private Chat vs. Group Chat (WebSocket)",
        "",
        "| Chat Type | Samples | Mean (ms) | Median (ms) | p95 (ms) | Max (ms) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for k, s in results["chat_type_ws"].items():
        lines.append(f"| {k} | {s['samples']} | {s['mean_ms']} | {s['median_ms']} | {s['p95_ms']} | {s['max_ms']} |")

    (BENCH_DIR / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
    print((BENCH_DIR / "summary.md").read_text(encoding="utf-8"))
