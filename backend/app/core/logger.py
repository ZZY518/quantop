import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

# 调度器 / 推送脚本的日志统一写文件，便于回溯（journald 里 uvicorn 的配置会把 root 日志吃掉）
LOG_PATH = Path(os.getenv("QUANTOP_BACKEND_LOG", "/var/log/quantop_backend.log"))
LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
_configured = False


def setup_logging() -> None:
    """幂等：给 root 挂上 stdout + 轮转文件两个 handler。"""
    global _configured
    if _configured:
        return
    _configured = True

    formatter = logging.Formatter(LOG_FORMAT)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        root.addHandler(stream)
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            LOG_PATH, maxBytes=20 * 1024 * 1024, backupCount=5, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError as exc:  # 只读文件系统等极端情况：别影响启动
        root.warning("cannot open log file %s: %s", LOG_PATH, exc)

    # HTTP 访问日志太吵，别灌进文件
    logging.getLogger("uvicorn.access").propagate = False
    logging.getLogger("apscheduler").setLevel(logging.INFO)


def get_logger(name: str) -> logging.Logger:
    setup_logging()
    return logging.getLogger(name)
