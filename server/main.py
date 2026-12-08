from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from server.db import init_db
from server.ws_api import router as ws_router
from server.rest_api import router as rest_router
from server.stats import router as stats_router, get_server_url, get_all_lan_ips


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    server_url = get_server_url()
    print(f"Campus Chat Room LAN URL: {server_url}")
    print(f"Live Stats Dashboard: {server_url}stats")
    for ip in get_all_lan_ips():
        print(f"Available Adapter URL: http://{ip}:8000/")
    yield


app = FastAPI(
    title="Campus Chat Room",
    lifespan=lifespan
)

app.include_router(ws_router)
app.include_router(rest_router)
app.include_router(stats_router)


@app.get("/health")
def health():
    return {
        "status": "running",
        "message": "Campus Chat Room server is online"
    }


# Serve the web client (index.html, app.js, style.css, stats.html) from the
# same origin as the API, so phones only need to open http://<laptop-ip>:8000
# and the page's relative /api and /ws URLs reach this server.
#
# This mount must stay LAST: it matches every path, so the API, WebSocket and
# /stats routes registered above must be tried first.
CLIENT_DIR = Path(__file__).resolve().parent.parent / "client"

app.mount(
    "/",
    StaticFiles(directory=CLIENT_DIR, html=True),
    name="client"
)