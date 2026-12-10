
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


# Register API, WebSocket and statistics routes
app.include_router(ws_router)
app.include_router(rest_router)
app.include_router(stats_router)


# Server health endpoint
@app.get("/health")
def health():
    return {
        "status": "running",
        "message": "Campus Chat Room server is online"
    }


# Locate the frontend directory
BASE_DIR = Path(__file__).resolve().parent.parent
CLIENT_DIR = BASE_DIR / "client"


# Mount the frontend last to preserve API routing
if CLIENT_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(
            directory=str(CLIENT_DIR),
            html=True
        ),
        name="client"
    )
