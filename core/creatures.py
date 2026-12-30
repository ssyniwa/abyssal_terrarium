from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from core.biome import BIOME_THEMES, calculate_fitness, classify_status, load_image_as_data_uri


def load_species_bundle(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data["species"]), list(data.get("evolution_rules", []))


def make_genes_from_species(species: dict[str, Any], rng: random.Random) -> dict[str, float]:
    opt = species["opt_env"]
    return {
        "temp_opt": round(max(-20.0, min(60.0, opt["temp"] + rng.uniform(-2.5, 2.5))), 1),
        "humidity_opt": round(max(0.0, min(100.0, opt["humidity"] + rng.uniform(-4.0, 4.0))), 1),
        "light_opt": round(max(0.0, min(100.0, opt["light"] + rng.uniform(-4.0, 4.0))), 1),
        "nutrient_opt": round(max(0.0, min(100.0, opt["nutrient"] + rng.uniform(-4.0, 4.0))), 1),
        "miasma_opt": round(max(0.0, min(100.0, opt["miasma"] + rng.uniform(-4.0, 4.0))), 1),
    }


def genes_to_opt_env(genes: dict[str, float]) -> dict[str, float]:
    return {
        "temp": float(genes["temp_opt"]),
        "humidity": float(genes["humidity_opt"]),
        "light": float(genes["light_opt"]),
        "nutrient": float(genes["nutrient_opt"]),
        "miasma": float(genes["miasma_opt"]),
    }


def spawn_creature(
    species: dict[str, Any],
    env: dict[str, float],
    uid_num: int,
    seed_offset: int | None = None,
) -> dict[str, Any]:
    rng = random.Random(uid_num * 97 + (seed_offset or 0))
    genes = make_genes_from_species(species, rng)
    fitness = calculate_fitness(env, genes_to_opt_env(genes))
    return {
        "uid": f"cr_{uid_num:04d}",
        "species_id": species["species_id"],
        "name_ja": species["name_ja"],
        "generation": 1,
        "parents": [],
        "genes": genes,
        "size": round(species["base_size"] * rng.uniform(0.88, 1.14), 1),
        "speed": round(species["base_speed"] * rng.uniform(0.86, 1.14), 2),
        "biolum": round(min(1.0, max(0.2, species["biolum"] + rng.uniform(-0.10, 0.10))), 2),
        "hue_shift": rng.randint(-12, 12),
        "is_mutant": False,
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
    starters = [sp for sp in species_list if sp.get("starter", True)]
    creatures: list[dict[str, Any]] = []
    uid_seq = 1
    for sp in starters:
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
        item = dict(cr)
        genes = item.get("genes")
        if genes:
            opt_env = genes_to_opt_env(genes)
        else:
            opt_env = species_map[item["species_id"]]["opt_env"]
        fitness = calculate_fitness(env, opt_env)
        item["fitness"] = fitness
        item["status"] = classify_status(fitness)
        updated.append(item)
    return updated


def build_asset_payload(
    base_dir: Path,
    species_list: list[dict[str, Any]],
    theme_id: str,
) -> dict[str, Any]:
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
