import threading
import time
import httpx
import uvicorn

from server.stats import ServerStats


def test_stats_tracking():
    s = ServerStats()
    s.ws_connected(1)
    s.ws_connected(1)
    s.ws_connected(2)
    s.record_http_poll(3)
    s.record_message("ws", 10)
    s.record_message("http", 20)

    snap = s.snapshot()
    assert snap["active_ws_connections"] == 3
    assert snap["active_ws_users"] == 2
    assert snap["active_http_pollers"] == 1
    assert snap["active_users"] == 3
    assert snap["active_connections"] == 3
    assert snap["peak_connections"] == 3
    assert snap["total_messages"] == 2
    assert snap["ws_messages"] == 1
    assert snap["http_messages"] == 1
    assert snap["total_bytes"] == 30

    # Closing one of user 1's two sockets should keep active_connections at 3
    s.ws_disconnected(1)
    assert s.snapshot()["active_ws_connections"] == 2
    assert s.snapshot()["active_connections"] == 3

    # Closing user 1's last socket drops active_connections by 1
    s.ws_disconnected(1)
    assert s.snapshot()["active_ws_connections"] == 1
    assert s.snapshot()["active_connections"] == 2


def test_stats_endpoints():
    from server.main import app

    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=8767, log_level="error")
    )
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    try:
        time.sleep(0.8)
        r1 = httpx.get("http://127.0.0.1:8767/api/stats", timeout=5.0)
        assert r1.status_code == 200
        data = r1.json()
        assert "active_connections" in data
        assert "throughput_msgs_per_sec" in data

        r2 = httpx.get("http://127.0.0.1:8767/stats", timeout=5.0)
        assert r2.status_code == 200
        assert "Live Server Stats" in r2.text

        r3 = httpx.get("http://127.0.0.1:8767/api/qr.svg", timeout=5.0)
        assert r3.status_code == 200
        assert "image/svg+xml" in r3.headers["content-type"]
        assert "<svg" in r3.text
    finally:
        server.should_exit = True
        t.join(timeout=3.0)
