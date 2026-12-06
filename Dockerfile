# =====================================================================
# 片场连续性工作系统 · 一键镜像（多阶段构建）
#   stage 1: Node 构建 React+TypeScript 前端 → /web/dist
#   stage 2: Python 3.12 + FastAPI 托管 API 与前端静态文件（单端口 8000）
# 构建上下文为仓库根目录：docker build -t continuity-system .
# 或直接：docker compose up --build
# =====================================================================

# ---------- Stage 1: 前端构建 ----------
FROM node:22-alpine AS web-build
WORKDIR /web

# 优先利用层缓存：先拷贝依赖清单
COPY frontend/package.json frontend/package-lock.json* ./
# 容器内使用国内镜像源（与题目环境一致）
RUN npm config set registry https://registry.npmmirror.com && \
    if [ -f package-lock.json ]; then npm ci || npm install; else npm install; fi

COPY frontend/ ./
RUN npm run build

# ---------- Stage 2: 后端 + 静态托管 ----------
FROM python:3.12-slim AS runtime
WORKDIR /app/backend

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DATABASE_URL=sqlite:////app/data/continuity.db \
    CONTINUITY_STATIC_DIR=/app/frontend/dist \
    CONTINUITY_SEED=1

# 先装依赖（利用缓存）
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# 后端代码
COPY backend/app ./app

# 前端构建产物（含 /images 示意图）
COPY --from=web-build /web/dist /app/frontend/dist

# SQLite 数据目录（Compose 挂载卷持久化）
RUN mkdir -p /app/data
VOLUME ["/app/data"]

EXPOSE 8000

# 容器健康检查（FastAPI 健康端点）
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
