from __future__ import annotations

import random
from datetime import datetime
from typing import Any

from core.biome import ENV_RANGES, calculate_fitness, classify_status
from core.creatures import genes_to_opt_env

GENE_TO_ENV_KEY = {
    "temp_opt": "temp",
    "humidity_opt": "humidity",
    "light_opt": "light",
    "nutrient_opt": "nutrient",
    "miasma_opt": "miasma",
}


def clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def evaluate_mutation_rate(parent_a: dict[str, Any], parent_b: dict[str, Any]) -> float:
    avg_fit = (float(parent_a["fitness"]) + float(parent_b["fitness"])) / 2.0
    stress = 1.0 - avg_fit
    rate = 0.08 + stress * 0.57
    return round(clamp(rate, 0.08, 0.65), 3)


def check_condition_met(env: dict[str, float], condition: dict[str, float]) -> tuple[bool, list[str]]:
    missing: list[str] = []
    label_map = {
        "temp": "温度",
        "humidity": "湿度",
        "light": "照度",
        "nutrient": "栄養度",
        "miasma": "瘴気",
    }
    for cond_key, threshold in condition.items():
        if cond_key.endswith("_min"):
            env_key = cond_key[:-4]
            if float(env.get(env_key, 0.0)) < float(threshold):
                missing.append(f"{label_map.get(env_key, env_key)} {threshold:.0f}以上（現在 {env[env_key]:.0f}）")
        elif cond_key.endswith("_max"):
            env_key = cond_key[:-4]
            if float(env.get(env_key, 0.0)) > float(threshold):
                missing.append(f"{label_map.get(env_key, env_key)} {threshold:.0f}以下（現在 {env[env_key]:.0f}）")
    return len(missing) == 0, missing


def preview_evolution(
    parent_a: dict[str, Any],
    parent_b: dict[str, Any],
    env: dict[str, float],
    rules: list[dict[str, Any]],
) -> dict[str, Any] | None:
    pair = {parent_a["species_id"], parent_b["species_id"]}
    for rule in rules:
        if set(rule["parents"]) == pair:
            met, missing = check_condition_met(env, rule.get("condition", {}))
            base = float(rule.get("base_chance", 0.70))
            chance = base if met else base * 0.12
            return {
                "target_species_id": rule["target_species_id"],
                "condition_met": met,
                "missing": missing,
                "chance": round(chance, 2),
                "hint": rule.get("hint", ""),
            }
    return None


def breed_creatures(
    parent_a: dict[str, Any],
    parent_b: dict[str, Any],
    env: dict[str, float],
    species_map: dict[str, dict[str, Any]],
    rules: list[dict[str, Any]],
    uid_num: int,
    rng: random.Random | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    r = rng or random.Random()
    mut_rate = evaluate_mutation_rate(parent_a, parent_b)
    evo_preview = preview_evolution(parent_a, parent_b, env, rules)

    is_evolution = False
    if evo_preview and r.random() < evo_preview["chance"]:
        target_id = evo_preview["target_species_id"]
        is_evolution = True
    else:
        weight_a = max(0.15, float(parent_a["fitness"]))
        weight_b = max(0.15, float(parent_b["fitness"]))
        target_id = parent_a["species_id"] if r.random() < (weight_a / (weight_a + weight_b)) else parent_b["species_id"]

    target_sp = species_map[target_id]
    genes_a = parent_a["genes"]
    genes_b = parent_b["genes"]
    child_genes: dict[str, float] = {}
    mutated_traits: list[str] = []

    for g_key, env_key in GENE_TO_ENV_KEY.items():
        min_v, max_v = ENV_RANGES[env_key]
        span = max_v - min_v
        alpha = r.uniform(0.35, 0.65)
        base_val = genes_a[g_key] * alpha + genes_b[g_key] * (1.0 - alpha)
        if is_evolution:
            base_val = base_val * 0.35 + target_sp["opt_env"][env_key] * 0.65
        else:
            base_val = base_val * 0.88 + env[env_key] * 0.12

        if r.random() < mut_rate:
            delta = r.uniform(-0.14, 0.14) * span
            base_val += delta
            mutated_traits.append(env_key)

        child_genes[g_key] = round(clamp(base_val, min_v, max_v), 1)

    is_mutation = len(mutated_traits) > 0 and not is_evolution

    size_base = (parent_a["size"] + parent_b["size"]) / 2.0
    if is_evolution:
        size_base = target_sp["base_size"] * r.uniform(0.94, 1.12)
    else:
        size_base *= r.uniform(0.92, 1.10) + (0.08 if is_mutation else 0.0)

    speed_base = (parent_a["speed"] + parent_b["speed"]) / 2.0
    if is_evolution:
        speed_base = target_sp["base_speed"] * r.uniform(0.92, 1.10)
    else:
        speed_base *= r.uniform(0.90, 1.12)

    biolum_base = (parent_a["biolum"] + parent_b["biolum"]) / 2.0 + r.uniform(-0.08, 0.10)
    hue_shift = int(((parent_a["hue_shift"] + parent_b["hue_shift"]) / 2.0) + r.randint(-18, 18))
    if is_mutation:
        hue_shift += r.choice([-35, 35])
    hue_shift = max(-180, min(180, hue_shift))

    fitness = calculate_fitness(env, genes_to_opt_env(child_genes))
    child = {
        "uid": f"cr_{uid_num:04d}",
        "species_id": target_id,
        "name_ja": target_sp["name_ja"],
        "generation": max(int(parent_a["generation"]), int(parent_b["generation"])) + 1,
        "parents": [parent_a["uid"], parent_b["uid"]],
        "genes": child_genes,
        "size": round(clamp(size_base, 18.0, 58.0), 1),
        "speed": round(clamp(speed_base, 0.35, 2.1), 2),
        "biolum": round(clamp(biolum_base, 0.25, 1.0), 2),
        "hue_shift": hue_shift,
        "is_mutant": is_mutation,
        "comfort_days": 0,
        "can_evolve": False,
        "x_norm": round((parent_a["x_norm"] + parent_b["x_norm"]) / 2.0 + r.uniform(-0.06, 0.06), 3),
        "y_norm": round((parent_a["y_norm"] + parent_b["y_norm"]) / 2.0 + r.uniform(-0.06, 0.06), 3),
        "fitness": fitness,
        "status": classify_status(fitness),
    }

    report = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "child_uid": child["uid"],
        "child_species_id": target_id,
        "child_name": target_sp["name_ja"],
        "parent_a": f"{parent_a['name_ja']} ({parent_a['uid']})",
        "parent_b": f"{parent_b['name_ja']} ({parent_b['uid']})",
        "generation": child["generation"],
        "mutation_rate": mut_rate,
        "is_evolution": is_evolution,
        "is_apex": False,
        "is_mutation": is_mutation,
        "mutated_traits": mutated_traits,
        "fitness": fitness,
    }
    return child, report


def evolve_creature_to_apex(
    creature: dict[str, Any],
    env: dict[str, float],
    species_map: dict[str, dict[str, Any]],
    apex_map: dict[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """快適環境を維持した個体を、同系統の生態系上位種（Tier 3）へ進化させる。"""
    old_sp = species_map[creature["species_id"]]
    shape = old_sp["shape"]
    target_id = apex_map[shape]
    target_sp = species_map[target_id]

    # 快適環境にさらに同調するよう遺伝子を最適化
    new_genes: dict[str, float] = {}
    for g_key, env_key in GENE_TO_ENV_KEY.items():
        min_v, max_v = ENV_RANGES[env_key]
        cur_g = float(creature["genes"][g_key])
        adapted = cur_g * 0.45 + float(env[env_key]) * 0.55
        new_genes[g_key] = round(clamp(adapted, min_v, max_v), 1)

    fitness = calculate_fitness(env, genes_to_opt_env(new_genes))
    evolved = dict(creature)
    evolved["species_id"] = target_id
    evolved["name_ja"] = target_sp["name_ja"]
    evolved["generation"] = int(creature["generation"]) + 1
    evolved["genes"] = new_genes
    evolved["size"] = round(max(float(creature["size"]) * 1.18, float(target_sp["base_size"])), 1)
    evolved["speed"] = round(min(2.2, max(float(creature["speed"]) * 1.10, float(target_sp["base_speed"]))), 2)
    evolved["biolum"] = 1.0
    evolved["comfort_days"] = 0
    evolved["can_evolve"] = False
    evolved["fitness"] = fitness
    evolved["status"] = classify_status(fitness)

    report = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "child_uid": evolved["uid"],
        "child_species_id": target_id,
        "child_name": target_sp["name_ja"],
        "parent_a": f"{old_sp['name_ja']} ({creature['uid']})",
        "parent_b": "快適環境適応",
        "generation": evolved["generation"],
        "mutation_rate": 0.0,
        "is_evolution": True,
        "is_apex": True,
        "is_mutation": False,
        "mutated_traits": [],
        "fitness": fitness,
    }
    return evolved, report
