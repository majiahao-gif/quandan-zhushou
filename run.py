"""启动入口(自适应开发/生产)。

设计:
  - 开发环境(Windows 或 ENV=dev):uvicorn --reload,自动重载,阻塞前台
  - 生产环境(Linux + ENV=prod):uvicorn.Server + 多 worker + 守护进程

可通过环境变量切换:
  APP_ENV=dev  → 开发模式(默认 Windows 自动检测)
  APP_ENV=prod → 生产模式(默认 Linux 自动检测)
"""

import logging
import logging.handlers
import os
import platform
import signal
import sys
from pathlib import Path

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
# 单个请求超时:防止某个慢请求把 worker 卡住
TIMEOUT_KEEP_ALIVE = int(os.getenv("WEB_TIMEOUT", "60"))
# 访问日志路径
ACCESS_LOG = "logs/access.log"


def setup_access_log() -> None:
    """配置 uvicorn 的访问日志到 logs/access.log。

    uvicorn 默认只输出到 stdout,容器里能 docker logs 看到,
    但写到文件方便事后排查,也能避免 docker logs 滚动丢失。
    """
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    # 拿到 uvicorn 内置的 access logger
    access_logger = logging.getLogger("uvicorn.access")
    # 不向父 logger 传播(避免重复输出到 stdout)
    access_logger.propagate = False

    # 文件 handler:TimedRotatingFileHandler 按天切割,保留 7 天
    file_handler = logging.handlers.TimedRotatingFileHandler(
        ACCESS_LOG,
        when="midnight",
        interval=1,
        backupCount=7,
        encoding="utf-8",
    )
    # uvicorn.access 默认 formatter: '%(client_addr)s - "%(request_line)s" %(status_code)s'
    file_handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s"))
    access_logger.addHandler(file_handler)


def handle_signals(server: uvicorn.Server) -> None:
    """注册信号处理:收到终止信号时优雅关闭。

    容器收到 docker stop → SIGTERM → 优雅关闭(等当前请求完成)
    强杀 SIGKILL 才会立即终止
    """
    def _shutdown(signum, frame):
        logger.info("收到信号 %s,开始优雅关闭...", signum)
        # should_exit=True 让 server.serve() 循环退出
        server.should_exit = True

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)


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
    """生产模式:uvicorn.Server + 多 worker + 守护进程。

    - 后台运行(阻塞,但响应信号)
    - 多 worker 利用多核
    - SIGTERM 优雅关闭
    - 访问日志写文件
    """
    logger.info(
        "检测到生产环境(Linux),启动守护进程模式: workers=%s",
        WORKERS,
    )

    # 配置访问日志
    setup_access_log()

    # 创建 uvicorn 配置
    config = uvicorn.Config(
        app="app:app",
        host=ServerConfig.host,
        port=ServerConfig.port,
        workers=WORKERS,
        timeout_keep_alive=TIMEOUT_KEEP_ALIVE,
        reload=False,
        log_level=os.getenv("WEB_LOG_LEVEL", "info"),
        proxy_headers=True,
        forwarded_allow_ips="*",
    )

    # 创建 server 实例(不直接 run,自己启动方便捕获信号)
    server = uvicorn.Server(config)
    # 注册信号处理
    handle_signals(server)

    # 启动(阻塞,直到 server.should_exit=True)
    logger.info("dianping-api 启动中...")
    server.run()
    logger.info("dianping-api 已关闭")


def main() -> None:
    """主入口:根据环境选择启动方式。"""
    logger.info("当前环境: %s (platform=%s)", ENV, platform.system())
    if IS_DEV:
        run_dev()
    else:
        run_prod()


if __name__ == "__main__":
    main()