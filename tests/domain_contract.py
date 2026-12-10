"""Unit contract for the pure domain catalog/parsing/blacklist split."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tlg.domain.blacklist import BlacklistIndex, compile_blacklist, is_blacklisted
from tlg.domain.catalog import GUN_TYPES, TYPE_MAPPING, normalize_attachment_type
from tlg.domain.loot import generate_combined_loot_table, generate_loot_table_entry
from tlg.domain.parsing import (
    clean_json_content,
    determine_fire_mode,
    extract_ammo_data_from_content,
    parse_json_text,
)


def main() -> int:
    assert "dmr" in GUN_TYPES
    assert TYPE_MAPPING["marksman_rifle"] == "dmr"
    assert normalize_attachment_type("Scope") == "scope"
    assert normalize_attachment_type(None) is None

    payload = parse_json_text('{\n// note\n"type": "rifle",\n"ammo_amount": 30\n}')
    assert payload["type"] == "rifle"
    assert clean_json_content('// comment\n{"a":1}') == '{"a":1}'
    assert extract_ammo_data_from_content('"ammo_amount": 30') == (30, False)
    assert extract_ammo_data_from_content('"extended_mag_ammo_amount": [40]') == (40, False)
    assert determine_fire_mode('"fire_mode": ["AUTO"]') == ("AUTO", False)

    entry = generate_loot_table_entry("ns:gun", 30, "AUTO")
    assert entry["name"] == "tacz:modern_kinetic_gun"
    assert "GunCurrentAmmoCount:30" in entry["functions"][0]["tag"]
    combined = generate_combined_loot_table([("ns:gun", 30, "AUTO", "rifle")])
    assert combined["pools"][0]["rolls"] == 1
    assert len(combined["pools"][0]["entries"]) == 1

    entries = ["ns:gun", "ns:*", "!ns:whitelisted"]
    assert is_blacklisted("ns:gun", entries)
    assert is_blacklisted("ns:other", entries)
    assert not is_blacklisted("ns:whitelisted", entries)
    compiled = compile_blacklist(entries)
    assert isinstance(compiled, BlacklistIndex)
    for item in ("ns:gun", "ns:other", "ns:whitelisted", "other:gun"):
        assert compiled.matches(item) == is_blacklisted(item, entries), item
    print("domain contract PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
