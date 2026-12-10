from collections import deque
from pathlib import Path
import io
import socket
import threading
import time

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, Response
import qrcode
import qrcode.image.svg


CLIENT_DIR = Path(__file__).resolve().parent.parent / "client"
STATS_HTML = CLIENT_DIR / "stats.html"

HTTP_TTL = 5.0
RATE_WINDOW = 10.0


def get_all_lan_ips():
    ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def get_lan_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        ips = get_all_lan_ips()
        return ips[0] if ips else "127.0.0.1"
    finally:
        sock.close()


def get_server_url(port=8000):
    return f"http://{get_lan_ip()}:{port}/"


def resolve_server_url(request: Request):
    host = request.url.hostname or ""
    if host not in ("", "127.0.0.1", "localhost", "testserver"):
        return f"{request.url.scheme}://{request.url.netloc}/"
    return get_server_url()


class ServerStats:
    def __init__(self):
        self.lock = threading.Lock()
        self.start_time = time.monotonic()
        self.ws_connections = 0
        self.ws_users = {}
        self.http_pollers = {}
        self.peak_connections = 0
        self.total_messages = 0
        self.ws_messages = 0
        self.http_messages = 0
        self.total_bytes = 0
        self.recent_msgs = deque()

    def _cleanup(self, now):
        expired = [uid for uid, t in self.http_pollers.items() if now - t > HTTP_TTL]
        for uid in expired:
            del self.http_pollers[uid]

        while self.recent_msgs and now - self.recent_msgs[0][0] > RATE_WINDOW:
            self.recent_msgs.popleft()

    def _update_peak(self):
        ws_set = set(self.ws_users.keys())
        http_set = set(self.http_pollers.keys())
        total = len(ws_set | http_set)
        if total > self.peak_connections:
            self.peak_connections = total

    def ws_connected(self, user_id):
        now = time.monotonic()
        with self.lock:
            self._cleanup(now)
            self.ws_connections += 1
            self.ws_users[user_id] = self.ws_users.get(user_id, 0) + 1
            self._update_peak()

    def ws_disconnected(self, user_id):
        now = time.monotonic()
        with self.lock:
            self._cleanup(now)
            if self.ws_connections > 0:
                self.ws_connections -= 1
            count = self.ws_users.get(user_id, 0)
            if count <= 1:
                self.ws_users.pop(user_id, None)
            else:
                self.ws_users[user_id] = count - 1

    def record_http_poll(self, user_id):
        now = time.monotonic()
        with self.lock:
            self._cleanup(now)
            self.http_pollers[user_id] = now
            self._update_peak()

    def record_message(self, protocol, byte_len):
        now = time.monotonic()
        size = max(0, int(byte_len))
        with self.lock:
            self._cleanup(now)
            self.total_messages += 1
            self.total_bytes += size
            if protocol == "ws":
                self.ws_messages += 1
            elif protocol == "http":
                self.http_messages += 1
            self.recent_msgs.append((now, size))

    def snapshot(self, server_url=None):
        now = time.monotonic()
        with self.lock:
            self._cleanup(now)
            ws_set = set(self.ws_users.keys())
            http_set = set(self.http_pollers.keys())
            active_users = len(ws_set | http_set)
            active_connections = active_users

            msg_count = len(self.recent_msgs)
            byte_count = sum(b for _, b in self.recent_msgs)

            return {
                "uptime_seconds": round(now - self.start_time, 1),
                "active_connections": active_connections,
                "active_ws_users": len(ws_set),
                "active_ws_connections": self.ws_connections,
                "active_http_pollers": len(http_set),
                "active_users": active_users,
                "peak_connections": self.peak_connections,
                "total_messages": self.total_messages,
                "ws_messages": self.ws_messages,
                "http_messages": self.http_messages,
                "total_bytes": self.total_bytes,
                "throughput_msgs_per_sec": round(msg_count / RATE_WINDOW, 2),
                "throughput_bytes_per_sec": round(byte_count / RATE_WINDOW, 2),
                "server_url": server_url or get_server_url(),
            }


stats = ServerStats()
router = APIRouter()


@router.get("/api/stats")
def get_stats(request: Request):
    return stats.snapshot(server_url=resolve_server_url(request))


@router.get("/stats")
def stats_page():
    return FileResponse(STATS_HTML)


@router.get("/api/qr.svg")
def qr_code(request: Request, url: str = Query(default=None)):
    target = url or resolve_server_url(request)
    img = qrcode.make(target, image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return Response(content=buf.getvalue(), media_type="image/svg+xml")
