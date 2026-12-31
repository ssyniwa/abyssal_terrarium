from __future__ import annotations

import json
from typing import Any


def export_save_json(
    theme_id: str,
    env: dict[str, float],
    creatures: list[dict[str, Any]],
    uid_seq: int,
    discovered: list[str],
    breed_logs: list[dict[str, Any]],
    day: int = 1,
) -> str:
    payload = {
        "save_version": "2.2.0",
        "day": day,
        "theme_id": theme_id,
        "env": env,
        "uid_seq": uid_seq,
        "discovered_species": discovered,
        "creatures": creatures,
        "breed_logs": breed_logs,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def validate_and_load_save(
    raw_bytes: bytes,
    species_map: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        return None, f"JSONの読み込みに失敗しました: {exc}"

    required = ["theme_id", "env", "creatures", "uid_seq"]
    for key in required:
        if key not in data:
            return None, f"必須項目 '{key}' が見つかりません。"

    if not isinstance(data["creatures"], list) or len(data["creatures"]) == 0:
        return None, "個体データが空か不正な形式です。"

    for cr in data["creatures"]:
        if cr.get("species_id") not in species_map:
            return None, f"未定義の種族IDが含まれています: {cr.get('species_id')}"
        cr.setdefault("comfort_days", 0)
        cr.setdefault("can_evolve", False)

    data.setdefault("day", 1)
    return data, None
