"""Single source of truth for TaCZ type catalog and attachment rules."""
from __future__ import annotations

# TaCZ 1.2.0 起新增 dmr（Designated Marksman Rifle / 射手步枪）
GUN_TYPES = ["shotgun", "mg", "sniper", "rifle", "dmr", "pistol", "smg", "rpg"]
ATTACHMENT_TYPES = ["grip", "muzzle", "extended_mag", "laser", "stock", "scope"]
ATTACHMENT_ROLLS = {
    "scope": 9,
    "laser": 1,
    "grip": 2,
    "muzzle": 2,
    "extended_mag": 2,
    "stock": 2,
}
TYPE_MAPPING = {
    "shotgun": "shotgun",
    "machinegun": "mg",
    "machine_gun": "mg",
    "sniper": "sniper",
    "sniper_rifle": "sniper",
    "rifle": "rifle",
    "assault_rifle": "rifle",
    "pistol": "pistol",
    "handgun": "pistol",
    "smg": "smg",
    "submachine_gun": "smg",
    "rpg": "rpg",
    "rocket_launcher": "rpg",
    "launcher": "rpg",
    "dmr": "dmr",
    "marksman": "dmr",
    "marksman_rifle": "dmr",
    "designated_marksman_rifle": "dmr",
    "designated_marksman": "dmr",
}

# TaCZ 1.2.0 has exactly these six AttachmentType values.  Keep the alias
# table empty by default to preserve v5/v6 output; projects with custom
# spellings can populate it explicitly.
ATTACHMENT_TYPE_ALIASES: dict[str, str] = {}


def normalize_attachment_type(value):
    """Normalize an attachment type; unknown values are returned unchanged."""
    if not value:
        return None
    lowered = str(value).strip().lower()
    return ATTACHMENT_TYPE_ALIASES.get(lowered, lowered)
