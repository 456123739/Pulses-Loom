"""Optional smoke test against the real Valorant gun pack in the shared workspace."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = "/home/admin/NS/tmp-dl/realpack/tacz"


def main() -> int:
    if not os.path.isdir(SOURCE):
        print("SKIP: real pack source not present")
        return 0
    work = tempfile.mkdtemp(prefix="tlg-real-pack-")
    try:
        report = os.path.join(work, "report.json")
        cmd = [
            sys.executable, os.path.join(ROOT, "ntlg_lootgen.py"), "--headless",
            "--source", SOURCE, "--save", "Summit", "--datapack", "nrg_maincontrol",
            "--saves-root", os.path.join(work, "saves"), "--report", report,
            "--no-lrtactical", "--quiet",
        ]
        done = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
        if done.returncode != 0:
            print(done.stdout)
            print(done.stderr, file=sys.stderr)
            return 1
        data = json.load(open(report, encoding="utf-8"))
        print("real pack report:", {k: data[k] for k in ("packages", "guns", "attachments", "melee")})
        problems = []
        if data["guns"] != 10:
            problems.append(f"expected 10 guns, got {data['guns']}")
        if data["attachments"] != 4:
            problems.append(f"expected 4 attachments, got {data['attachments']}")
        if data["melee"] != 0:
            problems.append(f"expected 0 melee, got {data['melee']}")
        print("problems:", problems or "无")
        return 1 if problems else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
