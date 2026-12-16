"""Categorised issue log used by the workbench console.

The console used to print every problem as one flat, colour-coded line.  The
same gun could appear three times with no visual grouping, which made checking
a run (and comparing two runs) needlessly slow.  This module keeps the issue
list as data, so the UI can render it under a heading per category and the
plain-text export stays readable too.

It contains no Tk code on purpose: the service layer and tests can import it
without a display.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IssueCategory:
    key: str
    title: str
    tone: str  # attribute name on theme.Palette


# Order = the order a reader should check a run: hard blockers first, then
# informational groups.  Keep new categories here rather than in the UI.
CATEGORIES: tuple[IssueCategory, ...] = (
    IssueCategory("blacklist", "黑名单过滤", "MUTED"),
    IssueCategory("texture", "缺少贴图", "WARNING"),
    IssueCategory("type", "类型数据缺失", "INFO"),
    IssueCategory("ammo", "弹药数据缺失", "DANGER"),
    IssueCategory("ammo_count", "弹药数异常", "DANGER"),
    IssueCategory("firemode", "开火模式检测失败", "SIGNAL_HOVER"),
    IssueCategory("melee_blacklist", "近战 / 投掷物黑名单过滤", "WARNING"),
    IssueCategory("duplicate", "重复枪包", "SIGNAL_HOVER"),
    IssueCategory("supplement", "补充包（正常处理）", "INFO"),
    IssueCategory("other", "其他", "MUTED"),
)
BY_KEY = {category.key: category for category in CATEGORIES}

# Strings produced by the v6 core (and the compatibility add_error_entry API).
ERROR_TYPE_CATEGORY = {
    "黑名单过滤": "blacklist",
    "缺少贴图": "texture",
    "贴图缺失": "texture",
    "弹药数据缺失": "ammo",
    "弹药数异常": "ammo_count",
    "开火模式检测失败": "firemode",
    "类型数据缺失": "type",
}


def category_for(error_type: str) -> str:
    """Map one core error label to a category key (unknown -> other)."""
    return ERROR_TYPE_CATEGORY.get(str(error_type), "other")


def category_from_tag(tag: str) -> str:
    """Map a legacy colour tag to a category key."""
    aliases = {
        "blacklist": "blacklist",
        "texture": "texture",
        "type": "type",
        "ammo": "ammo",
        "firemode": "firemode",
        "melee_blacklist": "melee_blacklist",
        "duplicate": "duplicate",
        "supplement": "supplement",
    }
    return aliases.get(str(tag), "other")


class IssueBook:
    """A small ordered, de-duplicated collection of issue entries.

    Entries keep insertion order inside a category and are de-duplicated so a
    gun reported twice for the same reason does not turn into two lines.
    """

    def __init__(self) -> None:
        self._entries: dict[str, list[str]] = {category.key: [] for category in CATEGORIES}
        self._seen: dict[str, set[str]] = {category.key: set() for category in CATEGORIES}

    def add(self, key: str, entry: str) -> bool:
        key = key if key in self._entries else "other"
        text = str(entry).strip()
        if not text:
            return False
        if text in self._seen[key]:
            return False
        self._seen[key].add(text)
        self._entries[key].append(text)
        return True

    def add_error_type(self, error_type: str, entry: str) -> bool:
        return self.add(category_for(error_type), entry)

    def clear(self) -> None:
        for key in self._entries:
            self._entries[key].clear()
            self._seen[key].clear()

    def count(self, key: str) -> int:
        return len(self._entries.get(key, ()))

    @property
    def total(self) -> int:
        return sum(len(entries) for entries in self._entries.values())

    @property
    def category_count(self) -> int:
        return sum(1 for entries in self._entries.values() if entries)

    def sections(self):
        """Yield ``(category, [entries])`` for non-empty categories, in order."""
        for category in CATEGORIES:
            entries = self._entries.get(category.key) or []
            if entries:
                yield category, list(entries)

    def as_text(self) -> str:
        chunks: list[str] = []
        for category, entries in self.sections():
            chunks.append(f"{category.title}  ({len(entries)})")
            chunks.extend(f"    {entry}" for entry in entries)
            chunks.append("")
        return "\n".join(chunks).rstrip() + ("\n" if chunks else "")

    def __len__(self) -> int:
        return self.total
