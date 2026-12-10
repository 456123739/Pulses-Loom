"""Dependency-free local HTTP API for Pulses Loom.

The service is intentionally localhost-only and uses the same LootService as
the desktop UI.  It is a real frontend/backend boundary that can be consumed by
the desktop client, a future web UI, or automation without importing Tk.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from ..models import ScanSummary
from ..version import __version__
from ..service import LootService, ServiceError
from ..jobs import JobManager

API_PREFIX = "/api/v1"


class ApiApplication:
    def __init__(self, service: LootService, token: str | None = None):
        self.service = service
        self.token = token or ""
        self.jobs = JobManager(service)


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "PulsesLoomAPI/1.0"

    @property
    def app(self) -> ApiApplication:
        return self.server.app  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        # Keep stdout clean for CLI users; the desktop app never sees this.
        if os.environ.get("PULSES_LOOM_API_LOG"):
            super().log_message(format, *args)

    # --------------------------------------------------------------- helpers
    def _json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=None).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, error: Exception) -> None:
        if isinstance(error, ServiceError):
            self._json({"error": {"code": error.code, "message": str(error)}}, error.status)
            return
        self._json({"error": {"code": "internal_error", "message": str(error)}}, 500)

    def _authorized(self) -> bool:
        if not self.app.token:
            return True
        supplied = self.headers.get("Authorization", "")
        return supplied == f"Bearer {self.app.token}"

    def _host_allowed(self) -> bool:
        port = self.server.server_address[1]
        allowed = {
            f"127.0.0.1:{port}",
            f"localhost:{port}",
            f"[::1]:{port}",
        }
        host = self.headers.get("Host", "")
        if host in allowed:
            return True
        self._json({"error": {"code": "host_rejected", "message": "Host 不在允许列表"}}, 403)
        return False

    def _require_auth(self) -> bool:
        if not self._host_allowed():
            return False
        if self._authorized():
            return True
        self._json({"error": {"code": "unauthorized", "message": "需要 Bearer token"}}, 401)
        return False

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ServiceError("请求体过大", "payload_too_large", 413)
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ServiceError(f"JSON 无效: {exc}", "invalid_json", 400) from exc
        if not isinstance(payload, dict):
            raise ServiceError("请求体必须是 JSON 对象", "invalid_json", 400)
        return payload

    # ------------------------------------------------------------------ GET
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path == f"{API_PREFIX}/health":
            self._json({"status": "ok", "version": __version__})
            return
        if not self._require_auth():
            return
        try:
            if path == f"{API_PREFIX}/system/info":
                self._json(self._system_info())
            elif path == f"{API_PREFIX}/workspace":
                self._json(self.app.service.workspace().to_dict())
            elif path == f"{API_PREFIX}/saves":
                self._json({"items": self.app.service.list_saves()})
            elif path.startswith(f"{API_PREFIX}/saves/") and path.endswith("/datapacks"):
                save = unquote(path[len(f"{API_PREFIX}/saves/"):-len("/datapacks")].strip("/"))
                self._json({"items": self.app.service.list_datapacks(save)})
            elif path == f"{API_PREFIX}/packs":
                self._json({"items": self.app.service.list_packs()})
            elif path.startswith(f"{API_PREFIX}/jobs/"):
                rest = path[len(f"{API_PREFIX}/jobs/"):]
                job_id = rest.split("/", 1)[0]
                self._json(self.app.jobs.get(job_id).snapshot())
            else:
                self._json({"error": {"code": "not_found", "message": path}}, 404)
        except Exception as exc:
            self._error(exc)

    # ----------------------------------------------------------------- POST
    def do_POST(self) -> None:  # noqa: N802
        if not self._require_auth():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._body()
            if path == f"{API_PREFIX}/workspace/open":
                root = str(body.get("path") or "").strip()
                if not root:
                    raise ServiceError("path 不能为空", "invalid_request", 400)
                self._json(self.app.service.set_workspace(root).to_dict())
            elif path == f"{API_PREFIX}/datapacks":
                save = str(body.get("save") or "").strip()
                name = str(body.get("name") or "").strip()
                if not save or not name:
                    raise ServiceError("save 和 name 不能为空", "invalid_request", 400)
                self._json(self.app.service.create_datapack(save, name), 201)
            elif path == f"{API_PREFIX}/packs/scan":
                summary = self.app.service.scan(
                    threads=int(body.get("threads", 4)),
                    lrtactical=bool(body.get("lrtactical", True)),
                )
                self._json(summary.to_dict())
            elif path == f"{API_PREFIX}/packs/duplicates":
                self._json(self.app.service.duplicates().to_dict())
            elif path == f"{API_PREFIX}/jobs":
                job = self.app.jobs.create(body)
                self._json(job.snapshot(), 202)
            elif path.startswith(f"{API_PREFIX}/jobs/") and path.endswith("/cancel"):
                job_id = unquote(path[len(f"{API_PREFIX}/jobs/"):-len("/cancel")].strip("/"))
                self._json(self.app.jobs.cancel(job_id).snapshot())
            else:
                self._json({"error": {"code": "not_found", "message": path}}, 404)
        except Exception as exc:
            self._error(exc)

    def _system_info(self) -> dict[str, Any]:
        workspace = self.app.service.workspace()
        return {
            "name": "Pulses Loom",
            "version": __version__,
            "platform": sys.platform,
            "workspace": workspace.to_dict(),
            "api": {"prefix": API_PREFIX, "auth": bool(self.app.token)},
        }


class ApiServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], app: ApiApplication):
        super().__init__(address, ApiHandler)
        self.app = app


def make_server(service: LootService, *, host: str = "127.0.0.1", port: int = 0, token: str | None = None) -> ApiServer:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Pulses Loom API 只允许监听本机回环地址")
    app = ApiApplication(service, token=token)
    return ApiServer((host, port), app)


def serve_forever(service: LootService, *, host: str = "127.0.0.1", port: int = 0, token: str | None = None) -> None:
    server = make_server(service, host=host, port=port, token=token)
    actual_host, actual_port = server.server_address[:2]
    print(f"Pulses Loom API: http://{actual_host}:{actual_port}{API_PREFIX}")
    if token:
        print("Bearer token: " + token)
    else:
        print("警告: API 未设置 token；仅建议在本机临时使用")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def run_cli(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="pulses_loom.py --serve", description="Pulses Loom 本地 API")
    parser.add_argument("--source", default=None, help="tacz 目录（默认运行目录/tacz）")
    parser.add_argument("--saves-root", default=None, help="saves 根目录（默认运行目录/saves）")
    parser.add_argument("--port", type=int, default=0, help="0 = 系统分配")
    parser.add_argument("--token", default=os.environ.get("PULSES_LOOM_API_TOKEN", ""), help="Bearer token；默认自动生成")
    parser.add_argument("--no-token", action="store_true", help="关闭 token（只建议本机调试）")
    args = parser.parse_args(argv)
    token = "" if args.no_token else (args.token or secrets.token_urlsafe(24))
    service = LootService(source_dir=args.source, saves_root=args.saves_root)
    serve_forever(service, port=args.port, token=token)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli(sys.argv[1:]))
