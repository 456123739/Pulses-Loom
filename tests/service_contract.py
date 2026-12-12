"""Contract test for the UI-independent LootService facade."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tlg.service import LootService, ServiceError  # noqa: E402


def prepare(tmp: Path) -> tuple[Path, Path]:
    source = tmp / "tacz"
    shutil.copytree(ROOT / "tests" / "fixture" / "tacz", source)
    saves = tmp / "saves"
    datapack = saves / "Summit" / "datapacks" / "nrg_maincontrol"
    (datapack / "data").mkdir(parents=True)
    (datapack / "pack.mcmeta").write_text(
        json.dumps({"pack": {"pack_format": 15, "description": "service contract"}}),
        encoding="utf-8",
    )
    return source, saves


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pl-service-"))
    try:
        source, saves = prepare(tmp)
        service = LootService(source_dir=str(source), saves_root=str(saves))
        workspace = service.workspace()
        assert workspace.valid, workspace
        assert workspace.pack_count == 3, workspace
        assert service.list_saves() == ["Summit"]
        assert service.list_datapacks("Summit") == ["nrg_maincontrol"]
        assert len(service.list_packs()) == 3

        duplicate = service.duplicates()
        assert duplicate.group_count == 0, duplicate

        summary = service.scan(threads=2, lrtactical=False)
        assert summary.guns == 11, summary
        assert summary.attachments == 7, summary
        assert summary.errors >= 0

        report = service.generate(
            "Summit", "nrg_maincontrol", threads=2, lrtactical=False
        )
        assert report.status == "succeeded", report
        assert report.guns == 11, report
        assert report.files.get("gun_main"), report
        assert os.path.isfile(report.files["gun_main"]), report
        files = list((saves / "Summit" / "datapacks" / "nrg_maincontrol").rglob("*.json"))
        assert len(files) == 15, len(files)
        # A failed write must surface as an error, not a "succeeded" report.
        original_save = service.core.save_loot_table
        service.core.save_loot_table = lambda *a, **k: (None, "模拟写入失败")
        try:
            service.generate("Summit", "nrg_maincontrol", threads=2, lrtactical=False)
        except ServiceError as exc:
            assert exc.code == "output_write_failed", exc.code
        else:
            raise AssertionError("write failure was reported as success")
        finally:
            service.core.save_loot_table = original_save

        print("service contract PASS:", workspace.pack_count, summary.guns, len(files))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
