"""Small in-process job manager for the local API.

It deliberately uses threads rather than a queue service: the desktop app is a
single-user local application, and the existing generation core is already
threaded internally.
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .models import GenerationReport
from .service import LootService, ServiceError


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Job:
    id: str
    request: dict[str, Any]
    status: str = "queued"
    progress: dict[str, Any] = field(default_factory=dict)
    message: str = ""
    result: GenerationReport | None = None
    error: str | None = None
    created_at: str = field(default_factory=_now)
    started_at: str = ""
    finished_at: str = ""
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    thread: threading.Thread | None = field(default=None, repr=False)

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "progress": self.progress,
            "message": self.message,
            "result": self.result.to_dict() if self.result else None,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class JobManager:
    def __init__(self, service: LootService):
        self.service = service
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()

    def create(self, payload: dict[str, Any]) -> Job:
        save = str(payload.get("save") or "").strip()
        datapack = str(payload.get("datapack") or "").strip()
        if not save or not datapack:
            raise ServiceError("save 和 datapack 不能为空", "invalid_request", 400)
        if not self.service.workspace().source_exists:
            raise ServiceError("工作区没有 tacz 目录", "workspace_invalid", 400)
        job = Job(id=uuid.uuid4().hex, request=dict(payload))
        with self._lock:
            self._jobs[job.id] = job
        job.thread = threading.Thread(target=self._run, args=(job,), daemon=True, name=f"pl-job-{job.id[:8]}")
        job.thread.start()
        return job

    def get(self, job_id: str) -> Job:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise ServiceError("任务不存在", "job_not_found", 404)
        return job

    def cancel(self, job_id: str) -> Job:
        job = self.get(job_id)
        if job.status in {"succeeded", "failed", "cancelled"}:
            return job
        job.cancel_event.set()
        job.status = "cancelling"
        job.message = "正在结束已启动的包…"
        return job

    def _run(self, job: Job) -> None:
        job.status = "running"
        job.started_at = _now()
        job.message = "正在扫描枪包"

        def progress(kind: str, value: Any) -> None:
            if kind == "overall" and isinstance(value, tuple) and len(value) >= 2:
                done, total = value[0], value[1]
                job.progress = {"done": done, "total": total, "percent": round(done * 100 / total, 1) if total else 0}
                job.message = f"扫描 {done} / {total}"
            elif kind == "partial" and isinstance(value, tuple):
                job.progress = dict(job.progress, guns=value[0], attachments=value[1], melee=value[2])

        try:
            report = self.service.generate(
                str(job.request["save"]),
                str(job.request["datapack"]),
                threads=int(job.request.get("threads", 4)),
                lrtactical=bool(job.request.get("lrtactical", True)),
                include_main=bool(job.request.get("include_main", True)),
                include_types=bool(job.request.get("include_types", True)),
                include_attachments=bool(job.request.get("include_attachments", True)),
                include_melee=bool(job.request.get("include_melee", True)),
                progress=progress,
                cancel_check=job.cancel_event.is_set,
                job_id=job.id,
            )
            job.result = report
            job.status = report.status
            job.message = report.message or report.status
        except Exception as exc:
            job.error = str(exc)
            job.status = "failed"
            job.message = str(exc)
        finally:
            job.finished_at = _now()
