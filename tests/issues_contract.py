"""Pure contract for the categorised issue book used by the console."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tlg_ui.issues import IssueBook, category_for, category_from_tag  # noqa: E402


def main() -> int:
    assert category_for("弹药数据缺失") == "ammo"
    assert category_for("弹药数异常") == "ammo_count"
    assert category_for("类型数据缺失") == "type"
    assert category_for("未知类型") == "other"
    assert category_from_tag("firemode") == "firemode"

    book = IssueBook()
    assert book.total == 0
    assert list(book.sections()) == []
    assert book.add("ammo", "tacz:ak47") is True
    assert book.add("ammo", "tacz:ak47") is False, "duplicate entry must collapse"
    book.add("type", "tacz:m4")
    book.add("ammo", "tacz:m4")
    book.add("duplicate", "副本.zip · 已移入回收站")
    book.add_error_type("开火模式检测失败", "tacz:ak47")

    # Categories follow the reader-facing order, not insertion order.
    titles = [category.title for category, _entries in book.sections()]
    assert titles == ["类型数据缺失", "弹药数据缺失", "开火模式检测失败", "重复枪包"], titles
    assert book.total == 5, book.total
    assert book.count("ammo") == 2
    sections = dict((category.key, entries) for category, entries in book.sections())
    assert sections["ammo"] == ["tacz:ak47", "tacz:m4"]
    assert sections["type"] == ["tacz:m4"]

    text = book.as_text()
    assert "类型数据缺失" in text and "(1)" in text
    assert "    tacz:ak47" in text

    book.clear()
    assert book.total == 0 and book.as_text() == ""
    # An unknown key must still land somewhere the user can see it.
    assert book.add("not-a-category", "something odd") is True
    assert book.count("other") == 1
    print("issue book contract PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
