"""Pulses Loom verification entry point.

Runs the characterization suite, duplicate regression and semantic baseline.
GUI checks run on Windows or when a DISPLAY is available.
No third-party packages are required.
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def run(name: str, cmd: list[str], env: dict | None = None, required: bool = True) -> bool:
    print(f"\n=== {name} ===")
    with tempfile.TemporaryDirectory(prefix="loom-test-settings-") as config:
        child_env = dict(env or os.environ, PYTHONUTF8="1",
                         PULSES_LOOM_SETTINGS=str(Path(config) / "settings.json"))
        completed = subprocess.run(cmd, cwd=ROOT, env=child_env, encoding="utf-8", capture_output=True)
    if completed.stdout.strip():
        print(completed.stdout.strip())
    if completed.stderr.strip():
        print(completed.stderr.strip(), file=sys.stderr)
    ok = completed.returncode == 0
    print(f"[{'PASS' if ok else 'FAIL'}] {name} (exit {completed.returncode})")
    return ok or not required


def syntax_check() -> bool:
    print("\n=== syntax check ===")
    bad = []
    for base in ("ntlg_lootgen.py", "pulses_loom.py", "tlg", "tlg_ui", "tests", "scripts"):
        path = ROOT / base
        files = [path] if path.is_file() else [
            p for p in path.rglob("*.py")
            if ".venv" not in p.parts and "fixture" not in p.parts
        ]
        for file in files:
            try:
                ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
            except Exception as exc:
                bad.append(f"{file}: {exc}")
    for item in bad:
        print(item)
    print(f"[{'PASS' if not bad else 'FAIL'}] syntax check ({len(bad)} errors)")
    return not bad


def display_env() -> dict | None:
    env = os.environ.copy()
    if sys.platform == "win32":
        env.setdefault("DISPLAY", "win32")
        return env
    if env.get("DISPLAY"):
        return env
    # The workspace commonly has a shared Xvfb on :99.
    if Path("/tmp/.X11-unix/X99").exists():
        env["DISPLAY"] = ":99"
        return env
    return None


def main() -> int:
    results = []
    results.append(("syntax", syntax_check()))
    results.append(("fixture", run("fixture", [PY, "tests/make_fixture.py"])))
    results.append(("baseline", run("semantic baseline", [PY, "tests/baseline/check_baseline.py"])))
    results.append(("domain", run("domain contract", [PY, "tests/domain_contract.py"])))
    results.append(("settings", run("settings contract", [PY, "tests/settings_contract.py"])))
    results.append(("drafts", run("workbench drafts", [PY, "tests/drafts_contract.py"])))
    results.append(("issues", run("issue category contract", [PY, "tests/issues_contract.py"])))
    results.append(("service", run("application service contract", [PY, "tests/service_contract.py"])))
    results.append(("duplicate_decisions", run("duplicate decision contract", [PY, "tests/duplicate_decision_contract.py"])))
    results.append(("api", run("local API contract", [PY, "tests/api_contract.py"])))

    env = display_env()
    if env:
        results.append(("verify_all", run("full regression + GUI", [PY, "tests/verify_all.py"], env=env)))
        results.append(("e2e_dup", run("duplicate GUI E2E", [PY, "tests/e2e_dup_gui.py"], env=env)))
        results.append(("duplicate_dialog", run("duplicate dialog smoke", [PY, "tests/duplicate_dialog_smoke.py"], env=env)))
        results.append(("issue_board", run("issue board smoke", [PY, "tests/issue_board_smoke.py"], env=env)))
        results.append(("display_font", run("bundled Kai font", [PY, "tests/display_font_contract.py"], env=env)))
        results.append(("duplicate_flow", run("duplicate decision flow", [PY, "tests/duplicate_flow_smoke.py"], env=env)))
        results.append(("modern_start", run("modern GUI start", [PY, "tests/modern_ui_smoke.py"], env=env)))
        results.append(("theme_state", run("theme state regression", [PY, "tests/theme_state_smoke.py"], env=env)))
        results.append(("ui_probe", run("UI probe contract", [PY, "tests/ui_probe_contract.py"], env=env)))
    else:
        print("\n=== GUI tests ===")
        print("[SKIP] no DISPLAY / Xvfb; GUI checks not run")
        results.append(("regression", run("v5/v6 regression", [PY, "tests/run_regression.py"])))
        results.append(("dup", run("duplicate detection", [PY, "tests/dup_repro.py"])))
    results.append(("real_pack", run("real pack smoke", [PY, "tests/real_pack_smoke.py"])))

    print("\n" + "=" * 60)
    failed = [name for name, ok in results if not ok]
    for name, ok in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if failed:
        print(f"RESULT FAIL: {', '.join(failed)}")
        return 1
    print("RESULT PASS: Pulses Loom v1 verification")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
