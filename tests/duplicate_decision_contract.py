"""Duplicate decisions, recycle-bin ordering and fresh re-reads."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tlg.service import LootService  # noqa: E402


def gun(namespace: str, gun_id: str, ammo: int = 30, gun_type: str = "rifle") -> dict[str, str]:
    return {
        f"data/{namespace}/index/guns/{gun_id}.json": json.dumps({"type": gun_type}),
        f"data/{namespace}/data/guns/{gun_id}_data.json": json.dumps({"ammo_amount": ammo}),
    }


def pack(path: Path, files: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def prepare(tmp: Path) -> tuple[Path, Path]:
    source = tmp / "tacz"
    source.mkdir()
    pack(source / "原包.zip", gun("alpha", "a1"))
    pack(source / "副本.zip", gun("alpha", "a1"))
    pack(source / "别的包.zip", gun("beta", "b1"))
    saves = tmp / "saves"
    (saves / "Summit" / "datapacks" / "dp" / "data").mkdir(parents=True)
    (saves / "Summit" / "datapacks" / "dp" / "pack.mcmeta").write_text(
        '{"pack":{"pack_format":15}}', encoding="utf-8"
    )
    return source, saves


def names(paths) -> set[str]:
    return {os.path.basename(path) for path in paths}


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pl-dup-decision-"))
    try:
        source, saves = prepare(tmp)
        service = LootService(source_dir=str(source), saves_root=str(saves))
        result = service.duplicates()
        assert result.group_count == 1, result
        # The detector keeps one sorted pack as the original and calls the
        # other the copy; only the copy is a decision target.
        group = result.groups[0]
        assert {group.main, *group.duplicates} == {"原包.zip", "副本.zip"}
        copy_path = str(source / group.duplicates[0])
        assert copy_path in service.list_packs()

        # keep -> treated as normal pack and included in the next scan
        keep = service.resolve_duplicate_decisions({copy_path: "keep"})
        assert copy_path in keep["packages"]
        assert Path(copy_path).exists()
        assert keep["details"][0]["state"] == "kept"

        # ignore -> left on disk, excluded from this run
        ignore = service.resolve_duplicate_decisions({copy_path: "ignore"})
        assert copy_path not in ignore["packages"]
        assert Path(copy_path).exists()

        # delete -> moved away before the package list is built
        delete = service.resolve_duplicate_decisions({copy_path: "delete"})
        assert copy_path not in delete["packages"]
        assert not Path(copy_path).exists(), "delete must finish before processing"
        assert delete["details"][0]["state"] == "deleted"

        # A changed pack is never deleted just because the dialog was stale.
        pack(source / "副本2.zip", gun("alpha", "a1"))
        stale_path = str(source / "副本2.zip")
        # Make it a real duplicate again, then change the copy while "the
        # dialog is open" by rewriting it as a different pack.
        assert service.duplicates().group_count >= 1
        pack(source / "副本2.zip", gun("alpha", "a1", ammo=99, gun_type="dmr"))
        changed = service.resolve_duplicate_decisions({stale_path: "delete"})
        assert changed["details"][0]["state"] == "changed", changed["details"]
        assert Path(stale_path).exists(), "a pack that is no longer a duplicate must never be deleted"
        assert stale_path in changed["packages"]

        # Any non-duplicate path is ignored, never deleted, even if sent delete.
        outsider = str(source / "nothing-to-do-with-this.zip")
        no = service.resolve_duplicate_decisions({outsider: "delete"})
        assert not Path(outsider).exists()
        assert no["details"][0]["state"] == "changed"

        # Fresh scan: rewrite a zip between two scans and watch the numbers move.
        fresh = source / "现在才有的包.zip"
        pack(fresh, gun("gamma", "g1"))
        before = service.scan(threads=1, lrtactical=False, packages=[str(fresh)])
        pack(fresh, {**gun("gamma", "g1"), **gun("gamma", "g2")})
        after = service.scan(threads=1, lrtactical=False, packages=[str(fresh)])
        assert before.guns == 1, before
        assert after.guns == 2, after

        print("duplicate decision contract PASS")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
