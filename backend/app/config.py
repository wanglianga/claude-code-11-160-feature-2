"""应用配置：全部可通过环境变量覆盖，便于 Docker 与本地开发。"""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "continuity.db"


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{DEFAULT_DB_PATH}"


class Settings:
    database_url: str = _database_url()
    # 前端构建产物目录（Docker 镜像内为 /app/static；本地为 ../frontend/dist）
    static_dir: str = os.environ.get(
        "CONTINUITY_STATIC_DIR", str(REPO_ROOT / "frontend" / "dist")
    )
    seed_on_start: bool = os.environ.get("CONTINUITY_SEED", "1") == "1"
    token_ttl_days: int = 30


settings = Settings()
