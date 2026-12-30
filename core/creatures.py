from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from core.biome import BIOME_THEMES, calculate_fitness, classify_status, load_image_as_data_uri


def load_species_master(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data["species"])


def spawn_creature(
    species: dict[str, Any],
    env: dict[str, float],
    uid_num: int,
    seed_offset: int | None = None,
) -> dict[str, Any]:
    """個体パラメータを生成する（MVP版では微細な個体差を付与）。"""
    rng = random.Random(uid_num * 97 + (seed_offset or 0))
    fitness = calculate_fitness(env, species["opt_env"])
    return {
        "uid": f"cr_{uid_num:04d}",
        "species_id": species["species_id"],
        "name_ja": species["name_ja"],
        "generation": 1,
        "size": round(species["base_size"] * rng.uniform(0.86, 1.18), 1),
        "speed": round(species["base_speed"] * rng.uniform(0.85, 1.18), 2),
        "biolum": round(min(1.0, max(0.2, species["biolum"] + rng.uniform(-0.12, 0.12))), 2),
        "hue_shift": rng.randint(-14, 14),
        "x_norm": round(rng.uniform(0.12, 0.88), 3),
        "y_norm": round(rng.uniform(0.16, 0.84), 3),
        "fitness": fitness,
        "status": classify_status(fitness),
    }


def create_initial_creatures(
    species_list: list[dict[str, Any]],
    env: dict[str, float],
    per_species: int = 2,
) -> tuple[list[dict[str, Any]], int]:
    creatures: list[dict[str, Any]] = []
    uid_seq = 1
    for sp in species_list:
        for _ in range(per_species):
            creatures.append(spawn_creature(sp, env, uid_seq))
            uid_seq += 1
    return creatures, uid_seq


def update_creature_states(
    creatures: list[dict[str, Any]],
    species_map: dict[str, dict[str, Any]],
    env: dict[str, float],
) -> list[dict[str, Any]]:
    updated: list[dict[str, Any]] = []
    for cr in creatures:
        sp = species_map[cr["species_id"]]
        fitness = calculate_fitness(env, sp["opt_env"])
        item = dict(cr)
        item["fitness"] = fitness
        item["status"] = classify_status(fitness)
        updated.append(item)
    return updated


def build_asset_payload(
    base_dir: Path,
    species_list: list[dict[str, Any]],
    theme_id: str,
) -> dict[str, Any]:
    """assets/ に配置された Gemini 事前生成画像を Data URI として収集する。"""
    creature_assets: dict[str, str] = {}
    for sp in species_list:
        uri = load_image_as_data_uri(base_dir / sp["image_file"])
        if uri:
            creature_assets[sp["species_id"]] = uri

    bg_uri: str | None = None
    theme = BIOME_THEMES.get(theme_id)
    if theme:
        bg_uri = load_image_as_data_uri(base_dir / theme["image_file"])

    return {
        "background": bg_uri,
        "creatures": creature_assets,
    }
