import asyncio
import json
import queue
from datetime import date, datetime
from threading import Lock
from typing import Any

from fastapi import WebSocket

from app.models.sync_log import SyncTaskLog


class LogBroadcaster:
    def __init__(self) -> None:
        self._clients: dict[WebSocket, queue.Queue] = {}
        self._lock = Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        client_queue: queue.Queue = queue.Queue(maxsize=1000)
        with self._lock:
            self._clients[websocket] = client_queue
        try:
            while True:
                message = await asyncio.to_thread(client_queue.get)
                await websocket.send_text(message)
        except Exception:
            pass
        finally:
            with self._lock:
                self._clients.pop(websocket, None)

    def publish(self, payload: dict) -> None:
        message = json.dumps(payload, ensure_ascii=False, default=_json_default)
        with self._lock:
            clients = list(self._clients.items())
        for websocket, client_queue in clients:
            try:
                client_queue.put_nowait(message)
            except queue.Full:
                try:
                    client_queue.get_nowait()
                    client_queue.put_nowait(message)
                except queue.Empty:
                    pass


log_broadcaster = LogBroadcaster()


def _json_default(value: Any) -> str:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def emit(event: str, payload: dict) -> None:
    log_broadcaster.publish({"event": event, "payload": payload})


def publish_log(level: str = "info", message: str = "", **extra: Any) -> None:
    emit("log", {"level": level, "message": message, **extra})


def publish_progress(
    task: str,
    done: int,
    total: int,
    message: str,
    *,
    status: str = "running",
    **extra: Any,
) -> None:
    emit(
        "progress",
        {
            "task": task,
            "status": status,
            "progress_done": done,
            "progress_total": total,
            "progress_message": message,
            **extra,
        },
    )


def sync_log_dict(log: SyncTaskLog) -> dict:
    return {
        "id": log.id,
        "task_name": log.task_name,
        "source": log.source,
        "biz_date": log.biz_date,
        "status": log.status,
        "start_time": log.start_time,
        "end_time": log.end_time,
        "total_count": log.total_count,
        "success_count": log.success_count,
        "fail_count": log.fail_count,
        "progress_total": log.progress_total,
        "progress_done": log.progress_done,
        "progress_message": log.progress_message,
        "error_message": log.error_message,
        "created_at": log.created_at,
    }


def publish_sync_log(log: SyncTaskLog) -> None:
    emit("sync_log", sync_log_dict(log))
