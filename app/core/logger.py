import logging
import os
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

# 日志文件保存目录：项目根目录下的 logs 文件夹
LOG_DIR = Path("logs")

# 如果 logs 文件夹不存在，就自动创建，避免写日志时报错
LOG_DIR.mkdir(exist_ok=True)

# 日志输出格式
# asctime：日志时间
# levelname：日志级别，比如 INFO、WARNING、ERROR
# name：logger 名称，这里是 dianping
# lineno：打印日志的代码行号
# message：真正的日志内容
LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s:%(lineno)d | %(message)s"

# 创建一个名为 dianping 的 logger，后续项目中统一使用这个 logger 打日志
logger = logging.getLogger("dianping")

# 设置日志级别为 INFO
# 表示 INFO、WARNING、ERROR、CRITICAL 级别的日志都会输出
# DEBUG 级别不会输出
logger.setLevel(logging.INFO)

# 禁止日志继续向上层 logger 传播，避免控制台重复打印日志
logger.propagate = False

# 创建日志格式化器，控制日志最终长什么样
formatter = logging.Formatter(LOG_FORMAT)

# 控制台日志处理器：负责把日志打印到终端
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)

# 文件日志处理器：负责按进程分开，避免多 worker 午夜轮转时争用同一文件
# when="midnight"：每天凌晨自动切割一个新日志文件
# interval=1：每 1 天切割一次
# backupCount=7：最多保留 7 个历史日志文件
# encoding="utf-8"：防止中文日志乱码
file_handler = TimedRotatingFileHandler(
    LOG_DIR / f"app.{os.getpid()}.log",
    delay=True,
    when="midnight",
    interval=1,
    backupCount=7,
    encoding="utf-8",
)
file_handler.setFormatter(formatter)

# 防止重复添加 handler
# 在开发热重载或模块被多次导入时，如果不判断，日志可能会重复打印多次
if not logger.handlers:
    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

# 控制 from app.core.logger import * 时，只导出 logger
__all__ = ["logger"]
