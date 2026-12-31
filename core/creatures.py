from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from core.biome import (
    BIOME_THEMES,
    PROP_CATALOG,
    calculate_fitness,
    classify_status,
    compute_effective_env,
    load_image_as_data_uri,
    resolve_image_path,
)

APEX_COMFORT_THRESHOLD = 5


def load_species_bundle(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    apex_map = dict(data.get("apex_evolution_map", {}))
    return list(data["species"]), list(data.get("evolution_rules", [])), apex_map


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
    floor_id: int = 1,
    seed_offset: int | None = None,
) -> dict[str, Any]:
    rng = random.Random(uid_num * 97 + (seed_offset or 0))
    genes = make_genes_from_species(species, rng)
    fitness = calculate_fitness(env, genes_to_opt_env(genes))
    return {
        "uid": f"cr_{uid_num:04d}",
        "species_id": species["species_id"],
        "name_ja": species["name_ja"],
        "floor_id": int(floor_id),
        "generation": 1,
        "parents": [],
        "genes": genes,
        "size": round(species["base_size"] * rng.uniform(0.88, 1.14), 1),
        "speed": round(species["base_speed"] * rng.uniform(0.86, 1.14), 2),
        "biolum": round(min(1.0, max(0.2, species["biolum"] + rng.uniform(-0.10, 0.10))), 2),
        "hue_shift": rng.randint(-12, 12),
        "is_mutant": False,
        "comfort_days": 0,
        "can_evolve": False,
        "x_norm": round(rng.uniform(0.12, 0.88), 3),
        "y_norm": round(rng.uniform(0.16, 0.84), 3),
        "fitness": fitness,
        "status": classify_status(fitness),
    }


def create_initial_creatures(
    species_list: list[dict[str, Any]],
    env: dict[str, float],
    per_species: int = 2,
    floor_id: int = 1,
) -> tuple[list[dict[str, Any]], int]:
    starters = [sp for sp in species_list if sp.get("starter", True)]
    creatures: list[dict[str, Any]] = []
    uid_seq = 1
    for sp in starters:
        for _ in range(per_species):
            creatures.append(spawn_creature(sp, env, uid_seq, floor_id=floor_id))
            uid_seq += 1
    return creatures, uid_seq


def update_all_creatures_by_floors(
    creatures: list[dict[str, Any]],
    species_map: dict[str, dict[str, Any]],
    floors: dict[int, dict[str, Any]],
    threshold: int = APEX_COMFORT_THRESHOLD,
) -> list[dict[str, Any]]:
    eff_envs = {
        fid: compute_effective_env(f["env"], f.get("props", []))
        for fid, f in floors.items()
    }
    updated: list[dict[str, Any]] = []
    for cr in creatures:
        item = dict(cr)
        fid = int(item.get("floor_id", 1))
        if fid not in eff_envs:
            fid = min(eff_envs.keys())
            item["floor_id"] = fid
        genes = item.get("genes")
        opt_env = genes_to_opt_env(genes) if genes else species_map[item["species_id"]]["opt_env"]
        fitness = calculate_fitness(eff_envs[fid], opt_env)
        item["fitness"] = fitness
        item["status"] = classify_status(fitness)
        comfort_days = int(item.get("comfort_days", 0))
        item["comfort_days"] = comfort_days
        tier = int(species_map[item["species_id"]].get("tier", 1))
        item["can_evolve"] = (tier < 3) and (comfort_days >= threshold)
        updated.append(item)
    return updated


def advance_ecosystem_days(
    creatures: list[dict[str, Any]],
    species_map: dict[str, dict[str, Any]],
    floors: dict[int, dict[str, Any]],
    days: int = 1,
    threshold: int = APEX_COMFORT_THRESHOLD,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    newly_ready: list[dict[str, Any]] = []
    current = update_all_creatures_by_floors(creatures, species_map, floors, threshold)
    yield_totals = {"biomass": 0, "dna_fragment": 0, "energy": 0}

    for _ in range(max(1, int(days))):
        next_list: list[dict[str, Any]] = []
        for cr in current:
            item = dict(cr)
            was_ready = bool(item.get("can_evolve", False))
            sp = species_map[item["species_id"]]
            tier = int(sp.get("tier", 1))

            if item["status"] == "thriving":
                item["comfort_days"] = min(99, int(item.get("comfort_days", 0)) + 1)
                yield_totals["biomass"] += 4 + tier * 3
                yield_totals["energy"] += 2 + tier * 2
                if tier >= 2:
                    yield_totals["dna_fragment"] += 1 if tier == 2 else 3
            elif item["status"] == "stable":
                yield_totals["biomass"] += 2 + tier
                yield_totals["energy"] += 1 + tier
            else:
                item["comfort_days"] = max(0, int(item.get("comfort_days", 0)) - 1)

            item["can_evolve"] = (tier < 3) and (item["comfort_days"] >= threshold)
            if not was_ready and item["can_evolve"]:
                newly_ready.append(item)
            next_list.append(item)
        current = next_list

    return current, newly_ready, yield_totals


def build_asset_payload(
    base_dir: Path,
    species_list: list[dict[str, Any]],
    theme_id: str,
) -> dict[str, Any]:
    creature_assets: dict[str, str] = {}
    for sp in species_list:
        path = resolve_image_path(base_dir, sp["image_file"])
        uri = load_image_as_data_uri(path)
        if uri:
            creature_assets[sp["species_id"]] = uri

    bg_uri: str | None = None
    theme = BIOME_THEMES.get(theme_id)
    if theme:
        bg_uri = load_image_as_data_uri(resolve_image_path(base_dir, theme["image_file"]))

    prop_assets: dict[str, str] = {}
    for pid, meta in PROP_CATALOG.items():
        path = resolve_image_path(base_dir, meta["image_file"])
        uri = load_image_as_data_uri(path)
        if uri:
            prop_assets[pid] = uri

    return {
        "background": bg_uri,
        "creatures": creature_assets,
        "props": prop_assets,
    }
