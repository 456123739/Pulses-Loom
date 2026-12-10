"""Capture a deterministic semantic baseline of the current TLG CLI output.

The baseline intentionally compares the game-facing JSON contract, not raw file
bytes: entry order inside a loot pool is not part of the payload contract, while
pool rolls and entry NBT tags are. A refactor may write files in a different
order without changing game behavior.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURE = os.path.join(ROOT, "tests", "fixture", "tacz")
OUT_FILE = os.path.join(ROOT, "audit", "baseline", "v1.0.0_cli_fixture.json")


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_outputs(root: str) -> dict:
    outputs = {}
    for base, _dirs, names in os.walk(root):
        for name in sorted(names):
            if not name.endswith(".json") or name == "pack.mcmeta":
                continue
            path = os.path.join(base, name)
            with open(path, encoding="utf-8") as handle:
                payload = json.load(handle)
            pools = []
            for pool in payload.get("pools", []):
                entries = []
                for entry in pool.get("entries", []):
                    functions = entry.get("functions") or []
                    nbt = functions[0].get("tag") if functions else None
                    entries.append({"name": entry.get("name"), "weight": entry.get("weight"), "tag": nbt})
                entries.sort(key=lambda item: (item["tag"] or "", item["name"] or ""))
                pools.append({"rolls": pool.get("rolls"), "entries": entries})
            # Raw file hashes are intentionally excluded: package/file order
            # can vary by filesystem, while the game-facing contract is the
            # semantic pool content.
            outputs[os.path.relpath(path, root).replace(os.sep, "/")] = {
                "type": payload.get("type"),
                "pools": pools,
            }
    return dict(sorted(outputs.items()))


def main() -> int:
    if not os.path.isdir(FIXTURE):
        subprocess.run([sys.executable, os.path.join(ROOT, "tests", "make_fixture.py")], check=True)
    work = tempfile.mkdtemp(prefix="tlg-baseline-")
    try:
        cmd = [
            sys.executable,
            os.path.join(ROOT, "ntlg_lootgen.py"),
            "--headless",
            "--source", FIXTURE,
            "--save", "Baseline",
            "--datapack", "baseline",
            "--saves-root", work,
            "--blacklist", os.path.join(FIXTURE, "blacklist.txt"),
            "--quiet",
        ]
        completed = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
        if completed.returncode != 0:
            print(completed.stdout)
            print(completed.stderr, file=sys.stderr)
            raise SystemExit(f"baseline command failed with {completed.returncode}")
        pack_mcmeta_path = os.path.join(work, "Baseline", "datapacks", "baseline", "pack.mcmeta")
        manifest = {
            "format": 1,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generator": {
                "file": "ntlg_lootgen.py",
                "sha256": sha256_file(os.path.join(ROOT, "ntlg_lootgen.py")),
                "version": "Pulses Loom v1.0.0",
            },
            "fixture": "tests/fixture/tacz",
            "command": {
                "save": "Baseline",
                "datapack": "baseline",
                "blacklist": "tests/fixture/tacz/blacklist.txt",
            },
            "pack_mcmeta": json.load(open(pack_mcmeta_path, encoding="utf-8")),
            "outputs": canonical_outputs(work),
        }
        os.makedirs(os.path.dirname(OUT_FILE), exist_ok=True)
        with open(OUT_FILE, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        print(f"wrote {OUT_FILE}: {len(manifest['outputs'])} outputs")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
