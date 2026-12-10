"""Tolerant JSON/ammo/fire-mode parsing used by the TaCZ scanner."""
from __future__ import annotations

import json
import re


def clean_json_content(content: str) -> str:
    lines = content.split("\n")
    cleaned_lines = []
    for line in lines:
        stripped_line = line.strip()
        if not stripped_line.startswith("//") and stripped_line != "":
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def parse_json_text(content):
    """Parse standard JSON, falling back to comment-stripped JSON."""
    if content is None:
        return None
    try:
        return json.loads(content)
    except Exception:
        pass
    try:
        return json.loads(clean_json_content(content))
    except Exception:
        return None


def extract_ammo_data_from_content(content: str):
    try:
        extended_mag_value = None
        ammo_value = None
        bullet_value = None
        extended_mag_pattern = r'"extended_mag_ammo_amount"\s*:\s*\[\s*(\d+)'
        extended_mag_match = re.search(extended_mag_pattern, content)
        if extended_mag_match:
            extended_mag_value = int(extended_mag_match.group(1))
        ammo_pattern = r'"ammo_amount"\s*:\s*(\d+)'
        ammo_match = re.search(ammo_pattern, content)
        if ammo_match:
            ammo_value = int(ammo_match.group(1))
        if ammo_value is None:
            ammo_pattern2 = r"ammo_amount\s*:\s*(\d+)"
            ammo_match2 = re.search(ammo_pattern2, content)
            if ammo_match2:
                ammo_value = int(ammo_match2.group(1))
        final_ammo = None
        if extended_mag_value is not None and ammo_value is not None:
            final_ammo = min(extended_mag_value, ammo_value)
        elif extended_mag_value is not None:
            final_ammo = extended_mag_value
        elif ammo_value is not None:
            final_ammo = ammo_value
        if final_ammo is None:
            bullet_pattern = r'"bullet_amount"\s*:\s*(\d+)'
            bullet_match = re.search(bullet_pattern, content)
            if bullet_match:
                bullet_value = int(bullet_match.group(1))
                final_ammo = bullet_value
        if final_ammo is not None:
            if final_ammo > 9999 or final_ammo < 0:
                return 0, True
            return final_ammo, False
        return None, False
    except Exception:
        return None, False


def determine_fire_mode(content: str):
    cleaned_content = clean_json_content(content)
    content_upper = cleaned_content.upper()
    auto_pattern = r'"fire_mode"\s*:\s*\[[^\]]*"AUTO"[^\]]*\]'
    auto_match = re.search(auto_pattern, content_upper, re.IGNORECASE)
    if auto_match:
        return "AUTO", False
    burst_pattern = r'"fire_mode"\s*:\s*\[[^\]]*"BURST"[^\]]*\]'
    burst_match = re.search(burst_pattern, content_upper, re.IGNORECASE)
    if burst_match:
        return "BURST", False
    semi_pattern = r'"fire_mode"\s*:\s*\[[^\]]*"SEMI"[^\]]*\]'
    semi_match = re.search(semi_pattern, content_upper, re.IGNORECASE)
    if semi_match:
        return "SEMI", False
    has_fire_mode = '"fire_mode"' in cleaned_content
    if has_fire_mode:
        if "AUTO" in content_upper:
            return "AUTO", False
        if "BURST" in content_upper:
            return "BURST", False
        if "SEMI" in content_upper:
            return "SEMI", False
        return "SEMI", True
    return "SEMI", True
