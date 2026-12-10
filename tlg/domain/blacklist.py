"""Blacklist semantics shared by the scanner and UI/API."""
from __future__ import annotations

import os


class BlacklistIndex:
    """Compiled blacklist with the same semantics as the v6 list version."""

    __slots__ = ("exact", "wildcards", "negations")

    def __init__(self, entries):
        self.exact = set()
        self.wildcards = []
        self.negations = set()
        for entry in entries or []:
            if not entry:
                continue
            if entry.startswith("!"):
                self.negations.add(entry[1:])
            elif entry.endswith(":*"):
                self.wildcards.append(entry[:-2])
            else:
                self.exact.add(entry)

    def matches(self, item_id):
        if not item_id:
            return False
        if item_id in self.negations:
            return False
        if item_id in self.exact:
            return True
        for namespace in self.wildcards:
            if item_id.startswith(namespace + ":"):
                return True
        return False


def compile_blacklist(entries):
    if isinstance(entries, BlacklistIndex):
        return entries
    return BlacklistIndex(entries)


def is_blacklisted(item_id, blacklist_entries):
    """Exact / namespace wildcard / negated whitelist matching."""
    if not blacklist_entries:
        return False
    if not item_id:
        return False
    for entry in blacklist_entries:
        if entry.startswith("!") and entry[1:] == item_id:
            return False
    for entry in blacklist_entries:
        if entry.startswith("!"):
            continue
        if entry.endswith(":*"):
            if item_id.startswith(entry[:-2] + ":"):
                return True
        elif entry == item_id:
            return True
    return False


def load_blacklist_from_file(blacklist_path):
    entries = []
    try:
        if os.path.exists(blacklist_path):
            with open(blacklist_path, "r", encoding="utf-8") as handle:
                for line in handle:
                    entry = line.strip()
                    if entry and not entry.startswith("#"):
                        entries.append(entry)
        return entries
    except Exception as exc:
        print(f"加载黑名单文件失败: {exc}")
        return []
