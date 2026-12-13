"""Fail if the current CLI no longer satisfies the v1.2.3 semantic baseline."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURE = os.path.join(ROOT, "tests", "fixture", "tacz")
BASELINE = os.path.join(ROOT, "audit", "baseline", "v1.2.3_cli_fixture.json")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capture_baseline import canonical_outputs  # noqa: E402


VERSION_RE = re.compile(r"v\d+\.\d+\.\d+")


def _normalise(payload):
    """Version strings are metadata, not behaviour: pin them to vX.Y.Z.

    The baseline guards the *outputs* of the CLI. A release bump legitimately
    changes the version inside pack.mcmeta, and letting that fail the semantic
    contract would train everyone to regenerate the baseline on every release.
    """
    if isinstance(payload, dict):
        return {key: _normalise(value) for key, value in payload.items()}
    if isinstance(payload, list):
        return [_normalise(item) for item in payload]
    if isinstance(payload, str):
        return VERSION_RE.sub("vX.Y.Z", payload)
    return payload


def main() -> int:
    expected = json.load(open(BASELINE, encoding="utf-8"))["outputs"]
    if not os.path.isdir(FIXTURE):
        subprocess.run([sys.executable, os.path.join(ROOT, "tests", "make_fixture.py")], check=True)
    work = tempfile.mkdtemp(prefix="tlg-check-")
    try:
        cmd = [
            sys.executable, os.path.join(ROOT, "ntlg_lootgen.py"), "--headless",
            "--source", FIXTURE, "--save", "Baseline", "--datapack", "baseline",
            "--saves-root", work, "--blacklist", os.path.join(FIXTURE, "blacklist.txt"), "--quiet",
        ]
        completed = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
        if completed.returncode != 0:
            print(completed.stdout)
            print(completed.stderr, file=sys.stderr)
            return 1
        actual = canonical_outputs(work)
        mcm_path = os.path.join(work, "Baseline", "datapacks", "baseline", "pack.mcmeta")
        actual_mcmeta = json.load(open(mcm_path, encoding="utf-8"))
        expected_mcmeta = json.load(open(BASELINE, encoding="utf-8")).get("pack_mcmeta")
        if (_normalise(actual) == _normalise(expected)
                and _normalise(actual_mcmeta) == _normalise(expected_mcmeta)):
            print(f"PASS: {len(actual)} outputs match the v1.2.3 semantic baseline")
            return 0
        print("FAIL: output drift against v1.2.3 semantic baseline")
        for key in sorted(set(expected) | set(actual)):
            if key not in expected:
                print(f"  + {key}")
            elif key not in actual:
                print(f"  - {key}")
            elif actual[key] != expected[key]:
                print(f"  ~ {key}")
        return 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
