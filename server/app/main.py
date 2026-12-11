"""商贸工作台后端入口。

启动：uv run uvicorn app.main:app --port 8010
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .api import ai_chat, ai_tools, customers, dashboard, intake, orders, products, system

if getattr(sys, "frozen", False):
    # PyInstaller 单文件：--add-data 的资源解压到 _MEIPASS
    FRONTEND_DIST = Path(getattr(sys, "_MEIPASS", ".")) / "web" / "dist"
else:
    FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="BizDesk 商贸工作台", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (system.router, customers.router, products.router, orders.router, dashboard.router, ai_chat.router, ai_tools.router, intake.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True, "db": str(db.config.DB_PATH)}


# 打包后由后端托管前端静态文件；开发时走 vite
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = FRONTEND_DIST / path
        return FileResponse(f if f.is_file() else FRONTEND_DIST / "index.html")
