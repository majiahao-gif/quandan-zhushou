# 生产环境 FastAPI 镜像
# 多阶段构建：先用 uv 安装依赖得到 .venv,再拷到运行时镜像,体积更小

# ============================================================
# 阶段 1:builder - 安装依赖并生成 .venv
# ============================================================
FROM python:3.11-slim AS builder

# uv 官方二进制
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

# Python 不写 .pyc,日志直出
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv

# ====================== 镜像源配置 ======================
# 默认 PyPI 在国内/某些网络下访问慢或超时,改用清华镜像
# 这样 uv sync 拉包会从清华源下载,速度快很多
ENV UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple

WORKDIR /app

# 先只拷 pyproject + uv.lock,装依赖(缓存友好)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev

# 再拷源码,装项目本体
COPY app ./app
COPY run.py ./
RUN uv sync --frozen --no-dev

# ============================================================
# 阶段 2:runtime - 运行时镜像,只含必要文件
# ============================================================
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# 从 builder 拷 .venv(已经包含所有依赖)
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/app /app/app
COPY --from=builder /app/run.py /app/run.py

# 日志目录(挂载到 volume 也行)
RUN mkdir -p /app/logs

EXPOSE 8081

# 启动命令(可被 compose 覆盖)
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8081", "--workers", "2"]