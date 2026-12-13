"""Generate a read-only audit snapshot at audit/metrics.json."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "ntlg_lootgen.py"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()
    except Exception:
        return ""


def main() -> int:
    src = SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(src)
    functions = []
    branches = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            loc = node.end_lineno - node.lineno + 1
            branch_count = sum(
                isinstance(child, (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.BoolOp, ast.IfExp, ast.Match))
                for child in ast.walk(node)
            )
            functions.append({"name": node.name, "line": node.lineno, "loc": loc, "branches": branch_count})
            branches.append(branch_count)
    # Functions never referenced outside their definition line (rough but useful).
    lines = src.splitlines()
    dead = []
    for item in functions:
        name = item["name"]
        if name.startswith("__") or name in {"main", "run", "run_headless"}:
            continue
        refs = sum(1 for number, line in enumerate(lines, 1) if name in line and number != item["line"])
        if refs == 0:
            dead.append(name)
    findings = (ROOT / "docs" / "audit" / "FINDINGS.md").read_text(encoding="utf-8")
    counts = {}
    for severity in ("严重", "高", "中", "低"):
        counts[severity] = len(re.findall(rf"\| [CHML]-\d+ \| {severity} \|", findings))
    metrics = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": "Pulses Loom",
        "version": "Pulses Loom v1.3.0",
        "git": {
            "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "commit": git("rev-parse", "HEAD"),
            "status_porcelain": [
                line for line in git("status", "--porcelain").splitlines()
                if "audit/metrics.json" not in line
            ],
            "tracked_files": len(git("ls-files").splitlines()),
        },
        "source": {
            "file": "ntlg_lootgen.py",
            "sha256": sha256(SOURCE),
            "bytes": SOURCE.stat().st_size,
            "lines": len(src.splitlines()),
            "functions": len(functions),
            "classes": sum(isinstance(node, ast.ClassDef) for node in ast.walk(tree)),
            "largest_functions": sorted(functions, key=lambda x: (x["loc"], x["branches"]), reverse=True)[:10],
            "dead_function_candidates": sorted(dead),
        },
        "baseline": {
            "file": "audit/baseline/v1.0.0_cli_fixture.json",
            "sha256": sha256(ROOT / "audit" / "baseline" / "v1.0.0_cli_fixture.json") if (ROOT / "audit" / "baseline" / "v1.0.0_cli_fixture.json").exists() else None,
        },
        "findings": {"total": sum(counts.values()), "counts": counts},
        "artifacts": {
            "linux_exe": sha256(ROOT / "dist" / "Pulses-Loom") if (ROOT / "dist" / "Pulses-Loom").exists() else None,
            "windows_exe": sha256(ROOT / "dist" / "Pulses-Loom.exe") if (ROOT / "dist" / "Pulses-Loom.exe").exists() else None,
        },
    }
    out = ROOT / "audit" / "metrics.json"
    out.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    print(f"lines={metrics['source']['lines']} functions={metrics['source']['functions']} findings={metrics['findings']['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
