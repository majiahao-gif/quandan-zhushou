"""开发环境启动脚本。

脚本会检查当前项目目录下的虚拟环境、操作系统、uv 命令和 Python 版本，
如果不存在 .venv 则同步依赖，最后启动 run.py。
"""

import importlib.util
import platform
import shutil
import subprocess
import sys
from pathlib import Path


# 当前脚本所在目录，后续命令都在这个目录下执行。
BASE_DIR = Path(__file__).resolve().parent

# 直接加载 logger.py 文件，避免导入 app 包时提前触发 FastAPI 等依赖。
LOGGER_FILE = BASE_DIR / "app" / "core" / "logger.py"
LOGGER_SPEC = importlib.util.spec_from_file_location("dianping_logger", LOGGER_FILE)
if LOGGER_SPEC is None or LOGGER_SPEC.loader is None:
    raise RuntimeError(f"无法加载日志模块: {LOGGER_FILE}")
LOGGER_MODULE = importlib.util.module_from_spec(LOGGER_SPEC)
LOGGER_SPEC.loader.exec_module(LOGGER_MODULE)
logger = LOGGER_MODULE.logger

# 需要检查的虚拟环境目录，要求与当前脚本同级。
VENV_DIR = BASE_DIR / ".venv"

# 最低 Python 版本要求：Python 3.13。
MIN_PYTHON_VERSION = (3, 13)


def get_os_name() -> str:
    """判断当前操作系统类型。"""
    system = platform.system().lower()
    if system == "windows":
        return "windows"
    if system == "linux":
        return "linux"
    if system == "darwin":
        return "mac"
    return system or "unknown"


def ensure_python_version() -> None:
    """检查当前 Python 版本是否满足最低版本要求。"""
    current = sys.version_info[:2]
    if current < MIN_PYTHON_VERSION:
        raise RuntimeError(
            f"当前 Python 版本为 {sys.version.split()[0]}，需要 Python "
            f"{MIN_PYTHON_VERSION[0]}.{MIN_PYTHON_VERSION[1]} 或更高版本"
        )


def ensure_uv_exists() -> None:
    """检查当前环境是否可以直接使用 uv 命令。"""
    if shutil.which("uv") is None:
        raise RuntimeError("未找到 uv 命令，请先安装 uv 并确保它在 PATH 中")


def run_command(command: list[str]) -> None:
    """在脚本同级目录下执行命令，失败时抛出异常。"""
    logger.info("执行命令: %s", " ".join(command))
    subprocess.run(command, cwd=BASE_DIR, check=True)


def main() -> None:
    """按顺序完成环境检查、依赖同步和项目启动。"""
    logger.info("脚本目录: %s", BASE_DIR)
    logger.info("当前系统: %s", get_os_name())

    # 执行命令前先确认基础工具和 Python 版本满足要求。
    ensure_uv_exists()
    ensure_python_version()

    # 如果已存在 .venv，说明本地虚拟环境已准备好，直接跳过依赖同步。
    if VENV_DIR.exists() and VENV_DIR.is_dir():
        logger.info("已找到虚拟环境目录: %s，跳过 uv sync", VENV_DIR)
    else:
        logger.info("未找到虚拟环境目录: %s，开始执行 uv sync", VENV_DIR)
        run_command(["uv", "sync"])

    # 通过 uv 启动项目入口。
    run_command(["uv", "run", "python", "run.py"])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("服务已手动停止")
        sys.exit(0)
    except subprocess.CalledProcessError as exc:
        logger.error("命令执行失败，退出码: %s", exc.returncode)
        sys.exit(exc.returncode)
    except Exception as exc:
        logger.error("错误: %s", exc)
        sys.exit(1)
