"""Pure TaCZ loot-table builders (no filesystem/UI side effects)."""
from __future__ import annotations


def generate_loot_table_entry(full_gun_id, ammo_amount, fire_mode):
    if ammo_amount is not None:
        nbt_tag = (
            f"{{GunCurrentAmmoCount:{ammo_amount},GunFireMode:'{fire_mode}',"
            f"GunId:'{full_gun_id}',HasBulletInBarrel:1b}}"
        )
    else:
        nbt_tag = (
            f"{{GunFireMode:'{fire_mode}',GunId:'{full_gun_id}',"
            f"HasBulletInBarrel:1b}}"
        )
    return {
        "type": "minecraft:item",
        "name": "tacz:modern_kinetic_gun",
        "weight": 1,
        "functions": [
            {"function": "minecraft:set_nbt", "tag": nbt_tag}
        ],
    }


def generate_attachment_entry(attachment_id):
    return {
        "type": "minecraft:item",
        "name": "tacz:attachment",
        "weight": 1,
        "functions": [
            {"function": "minecraft:set_nbt", "tag": f"{{AttachmentId:'{attachment_id}'}}"}
        ],
    }


def generate_combined_loot_table(all_results):
    entries = [
        generate_loot_table_entry(full_gun_id, ammo_amount, fire_mode)
        for full_gun_id, ammo_amount, fire_mode, _ in all_results
    ]
    return {
        "type": "minecraft:generic",
        "pools": [{"rolls": 1, "entries": entries}],
    }
