from __future__ import annotations

import random
from datetime import datetime
from typing import Any

INTRUDER_TYPES = [
    {"id": "drone", "name_ja": "探査ドローン隊", "base_power": 58, "reward_biomass": 55, "reward_dna": 18, "reward_energy": 40, "color": "#38bdf8"},
    {"id": "raider", "name_ja": "遺物盗掘団", "base_power": 82, "reward_biomass": 85, "reward_dna": 28, "reward_energy": 60, "color": "#f97316"},
    {"id": "scholar", "name_ja": "王立生態調査隊", "base_power": 115, "reward_biomass": 120, "reward_dna": 48, "reward_energy": 90, "color": "#e879f9"},
    {"id": "vanguard", "name_ja": "深淵制圧部隊", "base_power": 160, "reward_biomass": 175, "reward_dna": 72, "reward_energy": 135, "color": "#f43f5e"},
]


def build_wave_preview(wave_num: int) -> dict[str, Any]:
    """Wave番号に応じた侵入者の構成と推奨戦力を返す。"""
    archetype = INTRUDER_TYPES[min(len(INTRUDER_TYPES) - 1, (wave_num - 1) % len(INTRUDER_TYPES))]
    scale = 1.0 + (wave_num - 1) * 0.28
    enemy_power = round(archetype["base_power"] * scale)
    return {
        "wave": wave_num,
        "type_id": archetype["id"],
        "name_ja": f"{archetype['name_ja']}（Wave {wave_num}）",
        "power": enemy_power,
        "color": archetype["color"],
        "rewards": {
            "biomass": round(archetype["reward_biomass"] * (1.0 + (wave_num - 1) * 0.18)),
            "dna_fragment": round(archetype["reward_dna"] * (1.0 + (wave_num - 1) * 0.20)),
            "energy": round(archetype["reward_energy"] * (1.0 + (wave_num - 1) * 0.18)),
        },
    }


def calculate_creature_combat_power(creature: dict[str, Any], species: dict[str, Any]) -> float:
    tier = int(species.get("tier", 1))
    tier_mult = {1: 1.0, 2: 2.1, 3: 4.0}.get(tier, 1.0)
    fit_mult = 0.40 + float(creature["fitness"]) * 0.90
    size_score = float(creature["size"]) * 0.35
    glow_bonus = float(creature["biolum"]) * 6.0
    return (12.0 + size_score + glow_bonus) * tier_mult * fit_mult


def calculate_floor_defense(
    creatures: list[dict[str, Any]],
    species_map: dict[str, dict[str, Any]],
    floor_id: int,
) -> float:
    total = 0.0
    for c in creatures:
        if int(c.get("floor_id", 1)) == int(floor_id):
            total += calculate_creature_combat_power(c, species_map[c["species_id"]])
    return round(total, 1)


def resolve_wave(
    wave_num: int,
    floors: dict[int, dict[str, Any]],
    creatures: list[dict[str, Any]],
    species_map: dict[str, dict[str, Any]],
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """フロア1から順に侵入者が通過し、各フロアの生物戦力で迎撃する。"""
    r = rng or random.Random()
    wave = build_wave_preview(wave_num)
    remaining_hp = float(wave["power"])
    floor_reports: list[dict[str, Any]] = []

    for fid in sorted(floors.keys()):
        floor_power = calculate_floor_defense(creatures, species_map, fid)
        # わずかな乱数振れ幅（0.92〜1.10）
        damage = round(floor_power * r.uniform(0.92, 1.10), 1)
        remaining_hp = round(max(0.0, remaining_hp - damage), 1)
        floor_reports.append({
            "floor_id": fid,
            "defense_power": floor_power,
            "damage_dealt": damage,
            "remaining_enemy": remaining_hp,
        })
        if remaining_hp <= 0.0:
            break

    victory = remaining_hp <= 0.0
    core_damage = 0 if victory else max(5, min(35, round((remaining_hp / max(1.0, wave["power"])) * 40)))
    rewards = wave["rewards"] if victory else {k: round(v * 0.25) for k, v in wave["rewards"].items()}

    return {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "wave": wave_num,
        "enemy_name": wave["name_ja"],
        "enemy_power": wave["power"],
        "enemy_color": wave["color"],
        "victory": victory,
        "remaining_enemy": remaining_hp,
        "core_damage": core_damage,
        "rewards": rewards,
        "floor_reports": floor_reports,
    }
