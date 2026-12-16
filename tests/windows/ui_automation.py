"""Real Windows desktop smoke test for the packaged Pulses Loom GUI.

This script is intentionally dependency-light: Pillow for screenshots, and
Win32 APIs through ctypes for a real cursor, mouse drag/click and window
inspection. It is run only by the Windows UI workflow.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
import traceback
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageGrab, ImageStat

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004


class Rect(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class Point(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def window_rect(hwnd):
    rect = Rect()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def client_rect(hwnd):
    rect = Rect()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    return rect.right - rect.left, rect.bottom - rect.top


def client_point(hwnd, rx: float, ry: float):
    width, height = client_rect(hwnd)
    point = Point(int(width * rx), int(height * ry))
    user32.ClientToScreen(hwnd, ctypes.byref(point))
    return point.x, point.y


def find_window(pid: int):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        window_pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(window_pid))
        length = user32.GetWindowTextLengthW(hwnd)
        if not length:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        # PyInstaller one-file mode has a bootloader parent and a child process;
        # match the product title as well as the original PID.
        if "Pulses Loom" in title or "TaCZ Loot Generator" in title or window_pid.value == pid:
            found.append((hwnd, title))
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else None


def move_mouse(x, y):
    user32.SetCursorPos(int(x), int(y))


def mouse_down():
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)


def mouse_up():
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def click(x, y, settle=0.08):
    move_mouse(x, y)
    time.sleep(0.05)
    mouse_down()
    time.sleep(0.06)
    mouse_up()
    time.sleep(settle)


def drag(x1, y1, x2, y2, steps=18):
    move_mouse(x1, y1)
    time.sleep(0.1)
    mouse_down()
    for index in range(1, steps + 1):
        x = x1 + (x2 - x1) * index / steps
        y = y1 + (y2 - y1) * index / steps
        move_mouse(x, y)
        time.sleep(0.025)
    mouse_up()
    time.sleep(0.2)


def wait_probe(workdir: Path, key: str, expected, timeout: float = 4.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if read_probe(workdir).get(key) is expected or read_probe(workdir).get(key) == expected:
            return True
        time.sleep(0.15)
    return False


def read_probe(workdir: Path) -> dict:
    """Read the UI's test-only geometry/state probe (may lag briefly)."""
    path = workdir / "ui_probe.json"
    for _ in range(50):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            time.sleep(0.1)
    return {}


def count_outputs(workdir: Path) -> int:
    """Count loot-table JSON files produced by the real GUI run."""
    base = workdir / "saves" / "Summit" / "datapacks" / "nrg_maincontrol"
    if not base.is_dir():
        return 0
    return len([path for path in base.rglob("*.json") if path.name != "pack.mcmeta"])


def screen_size():
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def grab(bbox=None):
    if bbox is None:
        return ImageGrab.grab(all_screens=True)
    return ImageGrab.grab(bbox=bbox, all_screens=True)


def frame_signature(image):
    # A cheap visual-change signal; also rejects all-black captures.
    stat = ImageStat.Stat(image.convert("RGB").resize((64, 40)))
    return [round(value, 2) for value in stat.mean], round(sum(stat.stddev) / 3, 2)


def capture_sequence(out: Path, prefix: str, seconds: float, interval: float = 0.08):
    frames = []
    out.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + seconds
    index = 0
    signatures = []
    while time.monotonic() < deadline:
        image = grab()
        frame = out / f"{prefix}-{index:03d}.png"
        image.save(frame)
        signatures.append(frame_signature(image))
        frames.append(str(frame))
        index += 1
        time.sleep(interval)
    return frames, signatures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--wait", type=float, default=20.0)
    args = parser.parse_args()

    exe = Path(args.exe).resolve()
    workdir = Path(args.workdir).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "started_at": datetime.now().isoformat(),
        "exe": str(exe),
        "workdir": str(workdir),
        "screen": list(screen_size()),
        "steps": [],
        "frames": {},
    }

    proc = None
    try:
        env = os.environ.copy()
        env["PULSES_LOOM_UI_TEST"] = "1"
        proc = subprocess.Popen([str(exe)], cwd=str(workdir), env=env)
        deadline = time.monotonic() + args.wait
        window = None
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"GUI exited early with code {proc.returncode}")
            window = find_window(proc.pid)
            if window:
                break
            time.sleep(0.25)
        if not window:
            raise RuntimeError("Pulses Loom window not found")
        hwnd, title = window
        report["title"] = title
        report["window"] = list(window_rect(hwnd))
        report["client"] = list(client_rect(hwnd))

        # Bring the app to a stable position and size that fits the runner screen.
        screen_w, screen_h = screen_size()
        width = min(1200, max(900, screen_w - 20))
        height = min(760, max(640, screen_h - 50))
        user32.MoveWindow(hwnd, 10, 10, width, height, True)
        time.sleep(0.8)
        report["window_after_move"] = list(window_rect(hwnd))
        report["client_after_move"] = list(client_rect(hwnd))

        idle = out / "01-idle.png"
        grab(window_rect(hwnd)).save(idle)
        report["steps"].append({"name": "idle", "screenshot": str(idle), "signature": frame_signature(grab(window_rect(hwnd)))})

        # Real title-bar drag; verify the window actually moved.
        x, y, right, bottom = window_rect(hwnd)
        before = (x, y)
        # Move down/right by a small amount so the window stays fully on the
        # 1024x768 runner desktop; dragging to an absolute x=90 would move a
        # 1004px-wide window mostly off-screen.
        drag(x + (right - x) // 2, y + 18, x + (right - x) // 2 + 6, y + 50)
        after_rect = window_rect(hwnd)
        report["drag"] = {"before": list(before), "after": list(after_rect[:2]), "moved": after_rect[:2] != before}
        grab(after_rect).save(out / "02-dragged.png")

        # Ask for the current button positions after every layout change.
        def click_client(rx, ry):
            px, py = client_point(hwnd, rx, ry)
            click(px, py)
            return px, py

        def click_action(name):
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                actions = read_probe(workdir).get("actions", {})
                point = actions.get(name)
                # The drawer can still cover the start button while closing.
                if point and not (name == "start" and actions.get("close_inventory")):
                    if len(point) != 2 or not all(0 < n < 1 for n in point):
                        raise RuntimeError(f"Invalid probe position for {name}: {point}")
                    report.setdefault("actions", {})[name] = point
                    click_client(*point)
                    return
                time.sleep(0.08)
            raise RuntimeError(f"Action unavailable in UI probe: {name}")

        click_action("inventory")
        frames, sigs = capture_sequence(out / "frames", "03-inventory", 1.2, 0.07)
        report["frames"]["inventory"] = {"count": len(frames), "signatures": sigs}
        grab(window_rect(hwnd)).save(out / "03-inventory.png")

        click_action("close_inventory")
        click_action("start")
        frames, sigs = capture_sequence(out / "frames", "06-run", 4.5, 0.08)
        report["frames"]["run"] = {"count": len(frames), "signatures": sigs}
        grab(window_rect(hwnd)).save(out / "04-after-run.png")

        # A second sequence validates the idle -> completed visual transition.
        time.sleep(0.5)
        grab(window_rect(hwnd)).save(out / "05-final.png")

        # Settings page: click the navigation button using the geometry the app
        # publishes, then assert the page really opened (a coordinate guess was
        # silently missing before).
        probe = read_probe(workdir)
        nav = probe.get("nav", {})
        settings_xy = nav.get("设置")
        workbench_xy = nav.get("工作台")
        settings_opened = False
        if settings_xy:
            for attempt in range(3):
                click_client(settings_xy[0], settings_xy[1])
                if wait_probe(workdir, "settings_open", True, 3.0):
                    settings_opened = True
                    break
            settings_frames, settings_sigs = capture_sequence(out / "frames", "07-settings", 1.2, 0.07)
            report["frames"]["settings"] = {"count": len(settings_frames), "signatures": settings_sigs}
            grab(window_rect(hwnd)).save(out / "06-settings.png")
            settings_opened = settings_opened and bool(read_probe(workdir).get("settings_open"))
        report["settings_opened"] = settings_opened

        back_to_workbench = False
        if workbench_xy:
            for attempt in range(3):
                click_client(workbench_xy[0], workbench_xy[1])
                if wait_probe(workdir, "settings_open", False, 3.0):
                    back_to_workbench = True
                    break
            time.sleep(0.4)
            grab(window_rect(hwnd)).save(out / "07-back-workbench.png")
            back_to_workbench = back_to_workbench and not bool(read_probe(workdir).get("settings_open"))
        report["back_to_workbench"] = back_to_workbench

        # The log and issues pages are first-class pages now.  Visit each one
        # with a real mouse click and keep a screenshot as evidence.
        report["pages"] = {}
        for order, (nav_key, page, prefix) in enumerate(
            (("日志", "日志", "08-log"), ("问题", "问题", "09-issues")), start=1
        ):
            probe = read_probe(workdir)
            point = probe.get("nav", {}).get(nav_key)
            opened = False
            if point:
                for attempt in range(3):
                    click_client(point[0], point[1])
                    if wait_probe(workdir, "page", page, 3.0):
                        opened = True
                        break
                page_frames, page_sigs = capture_sequence(
                    out / "frames", prefix, 1.2, 0.07
                )
                report["frames"][prefix] = {
                    "count": len(page_frames),
                    "signatures": page_sigs,
                }
                grab(window_rect(hwnd)).save(out / f"{prefix}.png")
            report["pages"][nav_key] = opened
        if workbench_xy:
            click_client(workbench_xy[0], workbench_xy[1])
            wait_probe(workdir, "page", "workbench", 3.0)
            time.sleep(0.3)

        # Build one contact sheet so reviewers do not have to open every frame.
        selected = [Path(path) for path in frames[::max(1, len(frames) // 12)]][:12]
        if selected:
            thumbs = [Image.open(path).convert("RGB").resize((320, 200)) for path in selected]
            sheet = Image.new("RGB", (960, 600), "white")
            for i, thumb in enumerate(thumbs):
                sheet.paste(thumb, ((i % 3) * 320, (i // 3) * 200))
            sheet.save(out / "contact-sheet.png")

        # The GUI must have really generated the loot tables, not just
        # repainted the window. Wait for the fixture's 15 JSON outputs.
        expected = 15
        deadline = time.monotonic() + 30
        outputs = 0
        while time.monotonic() < deadline:
            outputs = count_outputs(workdir)
            if outputs >= expected:
                break
            time.sleep(0.4)
        report["outputs"] = outputs
        report["expected_outputs"] = expected
        report["process_alive"] = proc.poll() is None
        grab(window_rect(hwnd)).save(out / "10-outputs.png")

        # High-frequency capture must not be a single static frame.
        run_sigs = report["frames"]["run"]["signatures"]
        unique = len({tuple(item[0]) for item in run_sigs})
        report["run_unique_frames"] = unique
        pages_ok = bool(report["pages"].get("日志")) and bool(report["pages"].get("问题"))
        passed = (
            unique >= 2
            and report["drag"]["moved"]
            and outputs >= expected
            and report["process_alive"]
            and report["settings_opened"]
            and report["back_to_workbench"]
            and pages_ok
        )
        report["status"] = "passed" if passed else "failed"
        report["finished_at"] = datetime.now().isoformat()
        (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({
            "status": report["status"],
            "unique": unique,
            "drag": report["drag"],
            "outputs": outputs,
            "settings_opened": report.get("settings_opened"),
            "back_to_workbench": report.get("back_to_workbench"),
            "pages": report.get("pages"),
        }, ensure_ascii=True))
        return 0 if report["status"] == "passed" else 1
    except Exception as exc:
        report["status"] = "error"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
        report["finished_at"] = datetime.now().isoformat()
        (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=True))
        return 1
    finally:
        if proc is not None and proc.poll() is None:
            # One-file PyInstaller has a child process; terminate the tree.
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                check=False,
            )
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
