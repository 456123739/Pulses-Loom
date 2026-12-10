"""Contract test for the dependency-free local HTTP API."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tlg.api.server import make_server  # noqa: E402
from tlg.service import LootService  # noqa: E402


def prepare(tmp: Path) -> tuple[Path, Path]:
    source = tmp / "tacz"
    shutil.copytree(ROOT / "tests" / "fixture" / "tacz", source)
    saves = tmp / "saves"
    datapack = saves / "Summit" / "datapacks" / "nrg_maincontrol"
    (datapack / "data").mkdir(parents=True)
    (datapack / "pack.mcmeta").write_text(
        json.dumps({"pack": {"pack_format": 15, "description": "api contract"}}),
        encoding="utf-8",
    )
    return source, saves


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pl-api-"))
    server = None
    try:
        source, saves = prepare(tmp)
        service = LootService(source_dir=str(source), saves_root=str(saves))
        server = make_server(service, port=0, token="contract-token")
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{port}/api/v1"

        def request(method: str, path: str, payload=None, token="contract-token"):
            headers = {"Content-Type": "application/json"}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            data = None if payload is None else json.dumps(payload).encode()
            req = Request(base + path, data=data, method=method, headers=headers)
            try:
                with urlopen(req, timeout=60) as response:
                    return response.status, json.loads(response.read())
            except HTTPError as exc:
                return exc.code, json.loads(exc.read())

        assert request("GET", "/health", token="")[0] == 200
        assert request("GET", "/workspace", token="wrong") [0] == 401
        assert request("GET", "/workspace")[0] == 200
        assert request("GET", "/saves")[1]["items"] == ["Summit"]
        assert request("GET", "/saves/Summit/datapacks")[1]["items"] == ["nrg_maincontrol"]
        assert request("POST", "/packs/duplicates", {})[0] == 200
        scan_status, scan = request("POST", "/packs/scan", {"threads": 2, "lrtactical": False})
        assert scan_status == 200 and scan["guns"] == 11, scan

        status, job = request(
            "POST",
            "/jobs",
            {"save": "Summit", "datapack": "nrg_maincontrol", "threads": 2, "lrtactical": False},
        )
        assert status == 202 and job["id"], job
        final = None
        for _ in range(120):
            time.sleep(0.25)
            _, final = request("GET", "/jobs/" + job["id"])
            if final["status"] in {"succeeded", "failed", "cancelled"}:
                break
        assert final and final["status"] == "succeeded", final
        assert final["result"]["guns"] == 11, final
        print("api contract PASS:", job["id"], final["result"]["guns"])
        return 0
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
