"""片场连续性工作系统 —— FastAPI 入口。

开发：uvicorn app.main:app --reload（在 backend/ 目录）
生产/容器：构建前端到 frontend/dist 后，本应用自动托管静态文件与 /images 示意图。
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .models import User
from .routers import adr, auth, board, demo, meta, takes
from .seed import ensure_seed_users, init_db, seed_all

app = FastAPI(
    title="片场连续性工作系统 API",
    description=(
        "React+TypeScript 前端对应的 FastAPI 后端。管理虚构剧本场次/剧情状态、镜头计划、"
        "拍摄日、部门逐项确认、变化传播、有限例外、独立条次与故事顺序衔接回看。"
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(meta.router)
app.include_router(board.router)
app.include_router(takes.router)
app.include_router(demo.router)
app.include_router(adr.router)


@app.get("/api/health", tags=["meta"])
def health():
    db_ok = True
    try:
        with SessionLocal() as db:
            db.execute(select(1))
    except Exception:  # pragma: no cover
        db_ok = False
    return {"ok": db_ok, "service": "continuity-system", "version": "1.0.0"}


@app.on_event("startup")
def _startup_seed() -> None:
    init_db()
    if settings.seed_on_start:
        with SessionLocal() as db:
            if not db.scalar(select(User).where(User.username == "ad")):
                seed_all(db)
            else:
                # 老库升级：幂等补齐新增的演示账号（演员/录音师/剪辑师）
                ensure_seed_users(db)
            db.commit()


# ---------------- 前端静态托管（生产/Docker 单端口） ----------------
_static_dir = Path(settings.static_dir)
if _static_dir.is_dir():
    # 图片等 public 资源由 vite 复制到 dist；挂载整个 dist（html=True 处理 / 与静态文件）
    app.mount(
        "/",
        StaticFiles(directory=str(_static_dir), html=True),
        name="frontend",
    )
else:  # 本地仅跑后端时给出明确提示，不影响 API
    @app.get("/")
    def _root_hint():
        return JSONResponse({
            "service": "continuity-system API",
            "hint": "前端构建产物不存在；开发模式请运行 frontend 的 npm run dev（5173，已代理 /api）。",
            "docs": "/docs",
        })
