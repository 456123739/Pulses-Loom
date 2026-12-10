"""JSON-friendly transport models shared by the service and local API.

These models intentionally contain no Tkinter, filesystem handles or mutable
domain state.  They are the contract between the UI/client and the backend.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Workspace:
    runtime_path: str
    source_dir: str
    saves_root: str
    source_exists: bool
    saves_exists: bool
    pack_count: int = 0
    saves: tuple[str, ...] = ()
    valid: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ScanSummary:
    packages: int
    guns: int
    attachments: int
    melee: int
    errors: int
    untyped: int
    guns_by_type: dict[str, int] = field(default_factory=dict)
    attachments_by_type: dict[str, int] = field(default_factory=dict)
    message: str = ""
    cancelled: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GenerationReport:
    job_id: str
    status: str
    guns: int
    attachments: int
    melee: int
    errors: int
    untyped: int
    files: dict[str, Any] = field(default_factory=dict)
    output_dir: str = ""
    message: str = ""
    started_at: str = ""
    finished_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DuplicateGroup:
    namespace: str
    main: str
    duplicates: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DuplicateResult:
    groups: tuple[DuplicateGroup, ...] = ()
    supplements: tuple[str, ...] = ()

    @property
    def group_count(self) -> int:
        return len(self.groups)

    @property
    def duplicate_count(self) -> int:
        return sum(len(group.duplicates) for group in self.groups)

    def to_dict(self) -> dict[str, Any]:
        return {
            "groups": [group.to_dict() for group in self.groups],
            "supplements": list(self.supplements),
            "group_count": self.group_count,
            "duplicate_count": self.duplicate_count,
        }
