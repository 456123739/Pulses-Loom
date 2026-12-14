"""Headless application service for Pulses Loom.

The v6 monolith remains the compatibility implementation for now.  This module
is the stable, UI-independent boundary: the CustomTkinter workbench, the local
HTTP API and tests all use the same methods and never need to know about Tk
widgets or controller state.
"""
from __future__ import annotations

import importlib
import os
import threading
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from .models import (
    DuplicateGroup,
    DuplicateResult,
    GenerationReport,
    ScanSummary,
    Workspace,
)

ProgressCallback = Callable[[str, Any], None]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm_path(path: str) -> str:
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


class ServiceError(RuntimeError):
    """A service-level error with an HTTP-friendly code/status."""

    def __init__(self, message: str, code: str = "bad_request", status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


class LootService:
    """UI-independent facade over the audited v6 generation core.

    A process should normally use one service instance because the legacy core
    keeps ``SAVES_ROOT_OVERRIDE`` as a module global.  The service makes that
    constraint explicit and serialises workspace changes.
    """

    def __init__(
        self,
        core: Any | None = None,
        *,
        source_dir: str | None = None,
        saves_root: str | None = None,
        blacklist_path: str | None = None,
    ):
        self.core = core or importlib.import_module("ntlg_lootgen")
        self.runtime_path = os.path.abspath(self.core.get_runtime_path())
        self.source_dir = os.path.abspath(source_dir or self.core.get_relative_path("tacz"))
        self.saves_root = os.path.abspath(saves_root or self.core.get_saves_directory())
        self.blacklist_path = os.path.abspath(
            blacklist_path or os.path.join(self.source_dir, "blacklist.txt")
        )
        self._workspace_lock = threading.RLock()
        # The legacy core uses this global for every save/datapack lookup.
        self.core.SAVES_ROOT_OVERRIDE = self.saves_root

    # ------------------------------------------------------------- workspace
    def set_workspace(self, root: str, *, source_name: str = "tacz", saves_name: str = "saves") -> Workspace:
        root = os.path.abspath(root)
        source = os.path.join(root, source_name)
        saves = os.path.join(root, saves_name)
        if not os.path.isdir(source):
            raise ServiceError(f"该目录下没有 {source_name} 文件夹", "workspace_invalid", 400)
        with self._workspace_lock:
            self.runtime_path = root
            self.source_dir = source
            self.saves_root = saves
            self.blacklist_path = os.path.join(source, "blacklist.txt")
            self.core.SAVES_ROOT_OVERRIDE = saves
        return self.workspace()

    def workspace(self) -> Workspace:
        source_exists = os.path.isdir(self.source_dir)
        saves_exists = os.path.isdir(self.saves_root)
        packs = self.core._enumerate_packages(self.source_dir) if source_exists else []
        return Workspace(
            runtime_path=self.runtime_path,
            source_dir=self.source_dir,
            saves_root=self.saves_root,
            source_exists=source_exists,
            saves_exists=saves_exists,
            pack_count=len(packs),
            saves=tuple(self.core.get_saves_list() if saves_exists else ()),
            valid=source_exists and saves_exists,
        )

    def list_saves(self) -> list[str]:
        return list(self.core.get_saves_list())

    def list_datapacks(self, save: str) -> list[str]:
        if not save or os.sep in save or "/" in save or "\\" in save:
            raise ServiceError("非法存档名", "invalid_save", 400)
        return list(self.core.get_datapacks_list(save))

    def create_datapack(self, save: str, name: str) -> dict[str, Any]:
        ok, message = self.core.create_datapack(save, name)
        if not ok:
            raise ServiceError(message, "datapack_create_failed", 409)
        return {"save": save, "name": name, "message": message}

    def output_paths(self, save: str, datapack: str) -> dict[str, str]:
        return dict(self.core.get_loot_table_paths(save, datapack))

    # ---------------------------------------------------------------- packs
    def list_packs(self) -> list[str]:
        return list(self.core._enumerate_packages(self.source_dir))

    def raw_duplicates(self):
        """Compatibility view used by the current desktop controller.

        The structured ``duplicates()`` method is the public contract; this
        keeps the v6 tuple shape available while the GUI migrates.
        """
        return self.core.find_duplicate_packages(self.source_dir)

    def open_path(self, path: str) -> None:
        self.core.open_file_in_explorer(path)

    def reveal(self, path: str) -> bool:
        """Open the system file manager with ``path`` selected (Windows: /select)."""
        reveal = getattr(self.core, "reveal_in_explorer", None)
        if reveal is None:
            self.core.open_file_in_explorer(path)
            return True
        return bool(reveal(path))

    def resolve_duplicate_decisions(self, decisions: Mapping[str, str]) -> dict[str, Any]:
        """Act on the user's per-copy decisions, then return the packages to scan.

        Duplicate detection is repeated here instead of trusting a list kept by
        the UI.  If a copy stopped being a duplicate (for example the pack was
        updated while the dialog was open) it is never deleted; it is reported
        in ``changed`` and treated as a normal pack.  The final package list is
        built from a fresh directory read, so nothing is cached between runs.
        """
        allowed = {"keep", "ignore", "delete"}
        for path, decision in decisions.items():
            if decision not in allowed:
                raise ServiceError(f"未知的重复包处理方式: {decision}", "invalid_decision", 400)

        raw_groups, _supplements = self.core.find_duplicate_packages(self.source_dir)
        copies: dict[str, tuple[str, str]] = {}
        for namespace, groups in raw_groups.items():
            for main, dup_list in groups:
                for copy in dup_list:
                    copies[_norm_path(copy)] = (namespace, os.path.basename(main))

        kept: list[str] = []
        ignored: list[str] = []
        deleted: list[str] = []
        failed: list[dict[str, str]] = []
        changed: list[str] = []
        details: list[dict[str, str]] = []
        skip: set[str] = set()

        for raw_path, decision in decisions.items():
            key = _norm_path(raw_path)
            if key not in copies:
                # Not a duplicate any more, or never was: never delete data the
                # user can no longer see as a duplicate.
                changed.append(raw_path)
                details.append({
                    "path": raw_path, "decision": decision, "state": "changed",
                    "namespace": "", "main": "",
                })
                continue
            namespace, main_name = copies[key]
            if decision == "keep":
                kept.append(raw_path)
                details.append({
                    "path": raw_path, "decision": decision, "state": "kept",
                    "namespace": namespace, "main": main_name,
                })
            elif decision == "ignore":
                ignored.append(raw_path)
                skip.add(key)
                details.append({
                    "path": raw_path, "decision": decision, "state": "ignored",
                    "namespace": namespace, "main": main_name,
                })
            else:
                if not os.path.exists(raw_path):
                    skip.add(key)
                    details.append({
                        "path": raw_path, "decision": decision, "state": "missing",
                        "namespace": namespace, "main": main_name,
                    })
                    continue
                try:
                    done = bool(self.core.delete_to_recycle_bin(raw_path))
                except Exception as exc:  # pragma: no cover - defensive
                    done = False
                    failed.append({"path": raw_path, "message": str(exc)})
                    skip.add(key)
                    details.append({
                        "path": raw_path, "decision": decision, "state": "failed",
                        "namespace": namespace, "main": main_name,
                    })
                    continue
                if done and not os.path.exists(raw_path):
                    deleted.append(raw_path)
                    details.append({
                        "path": raw_path, "decision": decision, "state": "deleted",
                        "namespace": namespace, "main": main_name,
                    })
                else:
                    failed.append({"path": raw_path, "message": "无法移入回收站"})
                    skip.add(key)
                    details.append({
                        "path": raw_path, "decision": decision, "state": "failed",
                        "namespace": namespace, "main": main_name,
                    })

        # Fresh read after the deletions; ignored/failed copies stay on disk but
        # are left out of this run's package list.
        remaining = [path for path in self.list_packs() if _norm_path(path) not in skip]
        return {
            "packages": remaining,
            "kept": kept,
            "ignored": ignored,
            "deleted": deleted,
            "failed": failed,
            "changed": changed,
            "details": details,
        }

    def duplicates(self) -> DuplicateResult:
        raw_groups, raw_supplements = self.core.find_duplicate_packages(self.source_dir)
        groups: list[DuplicateGroup] = []
        for namespace, entries in raw_groups.items():
            for main, dup_list in entries:
                groups.append(
                    DuplicateGroup(
                        namespace=namespace,
                        main=os.path.basename(main),
                        duplicates=tuple(os.path.basename(item) for item in dup_list),
                    )
                )
        return DuplicateResult(
            groups=tuple(groups),
            supplements=tuple(os.path.basename(item) for item in raw_supplements),
        )

    # --------------------------------------------------------------- scan
    def _run_scan(
        self,
        *,
        threads: int = 4,
        lrtactical: bool = True,
        progress: ProgressCallback | None = None,
        cancel_check: Callable[[], bool] | None = None,
        packages: list[str] | None = None,
    ) -> tuple[dict[str, Any], str, bool]:
        # Always read the pack list (and every pack's content) from disk.  The
        # only optional shortcut is an explicit package list from the duplicate
        # decision step; missing entries are dropped, never cached.
        packages = self.list_packs() if packages is None else [p for p in packages if os.path.exists(p)]
        blacklist = (
            self.core.load_blacklist_from_file(self.blacklist_path)
            if self.blacklist_path and os.path.isfile(self.blacklist_path)
            else []
        )
        events: list[str] = []

        def emit(kind: str, *args: Any) -> None:
            if kind == "log" and args:
                events.append(str(args[0]))
            if not progress:
                return
            try:
                if kind == "progress" and args and isinstance(args[0], (tuple, list)):
                    parts = tuple(args[0])
                    if parts:
                        progress(str(parts[0]), tuple(parts[1:]))
                else:
                    progress(kind, args[0] if args else None)
            except Exception:
                pass

        data, summary = self.core.parallel_extract_and_process(
            self.source_dir,
            packages,
            blacklist,
            max_workers=max(1, int(threads)),
            progress_callback=emit,
            enable_lrtactical=bool(lrtactical),
            cancel_check=cancel_check,
        )
        cancelled = bool(cancel_check and cancel_check())
        return data, str(summary), cancelled

    def scan(
        self,
        *,
        threads: int = 4,
        lrtactical: bool = True,
        progress: ProgressCallback | None = None,
        cancel_check: Callable[[], bool] | None = None,
        packages: list[str] | None = None,
    ) -> ScanSummary:
        data, message, cancelled = self._run_scan(
            threads=threads,
            lrtactical=lrtactical,
            progress=progress,
            cancel_check=cancel_check,
            packages=packages,
        )
        by_type: dict[str, int] = {}
        for entry in data.get("gun_results", []):
            key = entry[3] or "untyped"
            by_type[key] = by_type.get(key, 0) + 1
        attachments_by_type: dict[str, int] = {}
        for item in data.get("attachment_items", []):
            key = item.get("type") or "untyped"
            attachments_by_type[key] = attachments_by_type.get(key, 0) + 1
        return ScanSummary(
            packages=len(data.get("processed_packages", ())),
            guns=len(data.get("gun_results", [])),
            attachments=len(data.get("attachment_items", [])),
            melee=len(data.get("melee_items", [])),
            errors=len(data.get("error_entries", [])),
            untyped=len(data.get("no_type_guns", [])),
            guns_by_type=by_type,
            attachments_by_type=attachments_by_type,
            message=message,
            cancelled=cancelled,
        )

    # ------------------------------------------------------------- generate
    def generate(
        self,
        save: str,
        datapack: str,
        *,
        threads: int = 4,
        lrtactical: bool = True,
        include_main: bool = True,
        include_types: bool = True,
        include_attachments: bool = True,
        include_melee: bool = True,
        progress: ProgressCallback | None = None,
        cancel_check: Callable[[], bool] | None = None,
        job_id: str = "",
        packages: list[str] | None = None,
    ) -> GenerationReport:
        report, _data = self.generate_detailed(
            save,
            datapack,
            threads=threads,
            lrtactical=lrtactical,
            include_main=include_main,
            include_types=include_types,
            include_attachments=include_attachments,
            include_melee=include_melee,
            progress=progress,
            cancel_check=cancel_check,
            job_id=job_id,
            packages=packages,
        )
        return report

    def generate_detailed(
        self,
        save: str,
        datapack: str,
        *,
        threads: int = 4,
        lrtactical: bool = True,
        include_main: bool = True,
        include_types: bool = True,
        include_attachments: bool = True,
        include_melee: bool = True,
        progress: ProgressCallback | None = None,
        cancel_check: Callable[[], bool] | None = None,
        job_id: str = "",
        packages: list[str] | None = None,
    ) -> tuple[GenerationReport, dict[str, Any]]:
        """Generate and also return the raw scan data for a UI client.

        The public ``generate`` method intentionally returns only the stable
        report.  The desktop UI needs the issue details to populate its error
        console, so this companion method keeps that compatibility data
        in-process without serialising it through the API.
        """
        started = _now()
        data, message, cancelled = self._run_scan(
            threads=threads,
            lrtactical=lrtactical,
            progress=progress,
            cancel_check=cancel_check,
            packages=packages,
        )
        if cancelled or (cancel_check is not None and cancel_check()):
            return GenerationReport(
                job_id=job_id,
                status="cancelled",
                guns=0,
                attachments=0,
                melee=0,
                errors=0,
                untyped=0,
                message="已取消",
                started_at=started,
                finished_at=_now(),
            ), data

        # Ensure the datapack skeleton exists, exactly like the legacy CLI.
        datapack_path = os.path.join(self.saves_root, save, "datapacks", datapack)
        if not os.path.isdir(datapack_path):
            ok, create_message = self.core.create_datapack(save, datapack)
            if not ok:
                raise ServiceError(create_message, "datapack_create_failed", 409)

        paths = self.core.get_loot_table_paths(save, datapack)
        written: dict[str, Any] = {}
        type_files: list[str] = []
        attachment_files: list[str] = []

        if cancel_check is not None and cancel_check():
            return GenerationReport(
                job_id=job_id,
                status="cancelled",
                guns=0,
                attachments=0,
                melee=0,
                errors=0,
                untyped=0,
                message="已取消",
                started_at=started,
                finished_at=_now(),
            ), data

        if include_main and data.get("gun_results"):
            table = self.core.generate_combined_loot_table(data["gun_results"])
            path, write_message = self.core.save_loot_table(
                table, paths["gun_main"], "tacz_gun.json"
            )
            if not path:
                raise ServiceError(write_message, "output_write_failed", 500)
            written["gun_main"] = path
        if include_types:
            type_files, _ = self.core.generate_type_loot_tables(
                data.get("gun_results", []), paths["gun_type"]
            )
            written["gun_types"] = sorted(type_files)
        if include_attachments:
            attachment_files, _ = self.core.generate_attachment_loot_tables(
                data.get("attachment_items", []), paths["attachment"]
            )
            written["attachments"] = sorted(attachment_files)
        if include_melee and data.get("melee_items"):
            path, write_message = self.core.generate_melee_loot_table(
                data.get("melee_items", []), paths["melee"]
            )
            if not path:
                raise ServiceError(write_message, "output_write_failed", 500)
            written["melee"] = path

        by_type: dict[str, int] = {}
        for entry in data.get("gun_results", []):
            key = entry[3] or "untyped"
            by_type[key] = by_type.get(key, 0) + 1
        return GenerationReport(
            job_id=job_id,
            status="succeeded",
            guns=len(data.get("gun_results", [])),
            attachments=len(data.get("attachment_items", [])),
            melee=len(data.get("melee_items", [])),
            errors=len(data.get("error_entries", [])),
            untyped=len(data.get("no_type_guns", [])),
            files=written,
            output_dir=os.path.dirname(paths["gun_main"]),
            message=message,
            started_at=started,
            finished_at=_now(),
        ), data
