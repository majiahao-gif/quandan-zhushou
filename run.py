"""启动入口(自适应开发/生产)。

设计:
  - 开发环境(Windows 或 ENV=dev):uvicorn --reload,自动重载,阻塞前台
  - 生产环境(Linux + ENV=prod):uvicorn.run + 多 worker

可通过环境变量切换:
  APP_ENV=dev  → 开发模式(默认 Windows 自动检测)
  APP_ENV=prod → 生产模式(默认 Linux 自动检测)
"""

import os
import platform

import uvicorn

from app.config.config import ServerConfig
from app.core.logger import logger


# ============================================================
# 环境检测
# ============================================================
def detect_env() -> str:
    """检测当前环境:dev(开发) / prod(生产)。

    优先级:
      1. 环境变量 APP_ENV 显式指定
      2. 平台自动检测:Windows → dev,Linux → prod
    """
    explicit = os.getenv("APP_ENV", "").strip().lower()
    if explicit in ("dev", "prod"):
        return explicit
    # Windows 一律 dev(本地开发)
    # Linux/Mac 一律 prod(服务器部署)
    return "dev" if platform.system() == "Windows" else "prod"


ENV = detect_env()
IS_DEV = ENV == "dev"

# ============================================================
# 常量配置
# ============================================================
# worker 数量:生产默认 2,可通过 WEB_WORKERS 环境变量覆盖
WORKERS = int(os.getenv("WEB_WORKERS", "2"))
# HTTP keep-alive 空闲连接超时（秒）
TIMEOUT_KEEP_ALIVE = int(os.getenv("WEB_TIMEOUT", "60"))


def run_dev() -> None:
    """开发模式:uvicorn.run() + reload,阻塞前台。

    - 代码改动自动重启
    - 详细错误信息
    - Ctrl+C 直接退出
    """
    logger.info("检测到开发环境(Windows),启动 reload 模式 ...")
    uvicorn.run(
        "app:app",
        host=ServerConfig.host,
        port=ServerConfig.port,
        reload=True,
        reload_dirs=["app"],
        log_level="debug",
    )


def run_prod() -> None:
    # uvicorn.run starts its multiprocess supervisor when workers > 1.
    uvicorn.run(
        "app:app",
        host=ServerConfig.host,
        port=ServerConfig.port,
        workers=WORKERS,
        timeout_keep_alive=TIMEOUT_KEEP_ALIVE,
        log_level=os.getenv("WEB_LOG_LEVEL", "info"),
        proxy_headers=True,
    )


def main() -> None:
    """主入口:根据环境选择启动方式。"""
    logger.info("当前环境: %s (platform=%s)", ENV, platform.system())
    if IS_DEV:
        run_dev()
    else:
        run_prod()


if __name__ == "__main__":
    main()
