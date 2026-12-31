from __future__ import annotations

import json
from typing import Any


def export_save_json(
    day: int,
    wave_num: int,
    core_hp: int,
    resources: dict[str, int],
    floors: dict[int, dict[str, Any]],
    active_floor: int,
    creatures: list[dict[str, Any]],
    uid_seq: int,
    discovered: list[str],
    breed_logs: list[dict[str, Any]],
    defense_logs: list[dict[str, Any]],
) -> str:
    payload = {
        "save_version": "3.0.0",
        "day": day,
        "wave_num": wave_num,
        "core_hp": core_hp,
        "resources": resources,
        "floors": {str(k): v for k, v in floors.items()},
        "active_floor": active_floor,
        "uid_seq": uid_seq,
        "discovered_species": discovered,
        "creatures": creatures,
        "breed_logs": breed_logs,
        "defense_logs": defense_logs,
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

    if "creatures" not in data or not isinstance(data["creatures"], list) or len(data["creatures"]) == 0:
        return None, "個体データが空か不正な形式です。"

    for cr in data["creatures"]:
        if cr.get("species_id") not in species_map:
            return None, f"未定義の種族IDが含まれています: {cr.get('species_id')}"
        cr.setdefault("floor_id", 1)
        cr.setdefault("comfort_days", 0)
        cr.setdefault("can_evolve", False)

    # Phase 2セーブデータとの後方互換対応
    if "floors" not in data:
        theme_id = data.get("theme_id", "damp_cavern")
        env = data.get("env", {"temp": 18.0, "humidity": 76.0, "light": 20.0, "nutrient": 60.0, "miasma": 18.0})
        data["floors"] = {"1": {"name": "第1階層", "theme_id": theme_id, "env": env, "props": []}}

    data.setdefault("day", 1)
    data.setdefault("wave_num", 1)
    data.setdefault("core_hp", 100)
    data.setdefault("resources", {"biomass": 180, "dna_fragment": 25, "energy": 110})
    data.setdefault("active_floor", 1)
    data.setdefault("defense_logs", [])
    return data, None
