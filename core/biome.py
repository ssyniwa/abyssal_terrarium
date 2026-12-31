from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any

MAX_FLOORS = 5

ENV_RANGES: dict[str, tuple[float, float]] = {
    "temp": (-20.0, 60.0),
    "humidity": (0.0, 100.0),
    "light": (0.0, 100.0),
    "nutrient": (0.0, 100.0),
    "miasma": (0.0, 100.0),
}

ENV_WEIGHTS: dict[str, float] = {
    "temp": 0.30,
    "humidity": 0.22,
    "light": 0.16,
    "nutrient": 0.16,
    "miasma": 0.16,
}

# 全5階層のバイオーム背景テーマ（第1階層 damp_cavern ＋ 他4テーマ）
BIOME_THEMES: dict[str, dict[str, Any]] = {
    "damp_cavern": {
        "label": "湿潤の鐘乳洞",
        "image_file": "assets/biomes/bg_damp_cavern.webp",
        "default_env": {"temp": 18.0, "humidity": 76.0, "light": 20.0, "nutrient": 60.0, "miasma": 18.0},
        "colors": ["#07131a", "#0d2530", "#091820"],
    },
    "thermal_vent": {
        "label": "深層熱水孔",
        "image_file": "assets/biomes/bg_thermal_vent.webp",
        "default_env": {"temp": 42.0, "humidity": 38.0, "light": 32.0, "nutrient": 52.0, "miasma": 34.0},
        "colors": ["#1a0b09", "#2c130e", "#120706"],
    },
    "frost_grotto": {
        "label": "氷結の空洞",
        "image_file": "assets/biomes/bg_frost_grotto.webp",
        "default_env": {"temp": -4.0, "humidity": 32.0, "light": 34.0, "nutrient": 38.0, "miasma": 6.0},
        "colors": ["#06101c", "#112a3e", "#081724"],
    },
    "miasma_mire": {
        "label": "瘴気の沼底",
        "image_file": "assets/biomes/bg_miasma_mire.webp",
        "default_env": {"temp": 22.0, "humidity": 78.0, "light": 10.0, "nutrient": 82.0, "miasma": 78.0},
        "colors": ["#12091c", "#241436", "#0e0616"],
    },
    "skylight_greenhouse": {
        "label": "天窓の温室",
        "image_file": "assets/biomes/bg_skylight_greenhouse.webp",
        "default_env": {"temp": 21.0, "humidity": 65.0, "light": 78.0, "nutrient": 80.0, "miasma": 10.0},
        "colors": ["#071713", "#133128", "#081a15"],
    },
}

DEFAULT_FLOOR_THEMES: dict[int, str] = {
    1: "damp_cavern",
    2: "thermal_vent",
    3: "frost_grotto",
    4: "miasma_mire",
    5: "skylight_greenhouse",
}

ENV_PRESETS: dict[str, dict[str, float]] = {
    "深淵の湿地": {"temp": 16.0, "humidity": 88.0, "light": 14.0, "nutrient": 66.0, "miasma": 24.0},
    "熱水噴出孔": {"temp": 48.0, "humidity": 26.0, "light": 38.0, "nutrient": 48.0, "miasma": 32.0},
    "氷結の空洞": {"temp": -6.0, "humidity": 30.0, "light": 36.0, "nutrient": 36.0, "miasma": 4.0},
    "瘴気の沼底": {"temp": 22.0, "humidity": 80.0, "light": 8.0, "nutrient": 86.0, "miasma": 82.0},
    "天窓の温室": {"temp": 21.0, "humidity": 64.0, "light": 82.0, "nutrient": 84.0, "miasma": 8.0},
    "冷湿の回廊": {"temp": 6.0, "humidity": 78.0, "light": 25.0, "nutrient": 55.0, "miasma": 12.0},
}

PROP_CATALOG: dict[str, dict[str, Any]] = {
    "glow_moss": {
        "name_ja": "発光苔ベッド",
        "desc": "照度+12 / 湿度+10",
        "image_file": "assets/props/prop_glow_moss.webp",
        "cost_biomass": 40,
        "cost_energy": 15,
        "delta": {"light": 12.0, "humidity": 10.0},
        "color": "#4ade80",
    },
    "hydro_vent": {
        "name_ja": "小型熱水孔",
        "desc": "温度+14 / 湿度-6",
        "image_file": "assets/props/prop_hydro_vent.webp",
        "cost_biomass": 50,
        "cost_energy": 25,
        "delta": {"temp": 14.0, "humidity": -6.0},
        "color": "#ff6b35",
    },
    "frost_crystal": {
        "name_ja": "氷結結晶柱",
        "desc": "温度-14 / 瘴気-8",
        "image_file": "assets/props/prop_frost_crystal.webp",
        "cost_biomass": 50,
        "cost_energy": 25,
        "delta": {"temp": -14.0, "miasma": -8.0},
        "color": "#7cc6fe",
    },
    "humus_basin": {
        "name_ja": "腐植栄養盤",
        "desc": "栄養+18 / 湿度+6",
        "image_file": "assets/props/prop_humus_basin.webp",
        "cost_biomass": 45,
        "cost_energy": 15,
        "delta": {"nutrient": 18.0, "humidity": 6.0},
        "color": "#f5b841",
    },
    "miasma_pipe": {
        "name_ja": "瘴気噴出管",
        "desc": "瘴気+22 / 照度-8",
        "image_file": "assets/props/prop_miasma_pipe.webp",
        "cost_biomass": 55,
        "cost_energy": 20,
        "delta": {"miasma": 22.0, "light": -8.0},
        "color": "#c084fc",
    },
    "skylight_mirror": {
        "name_ja": "天窓集光鏡",
        "desc": "照度+24 / 温度+4",
        "image_file": "assets/props/prop_skylight_mirror.webp",
        "cost_biomass": 60,
        "cost_energy": 30,
        "delta": {"light": 24.0, "temp": 4.0},
        "color": "#fef08a",
    },
}

FLOOR_EXPANSION_COSTS: dict[int, dict[str, int]] = {
    2: {"biomass": 120, "energy": 60},
    3: {"biomass": 220, "energy": 120},
    4: {"biomass": 360, "energy": 200},
    5: {"biomass": 540, "energy": 320},
}


def compute_effective_env(base_env: dict[str, float], props: list[dict[str, Any]]) -> dict[str, float]:
    eff = {k: float(v) for k, v in base_env.items()}
    for prop in props:
        meta = PROP_CATALOG.get(prop.get("prop_id", ""))
        if not meta:
            continue
        for ek, dv in meta["delta"].items():
            eff[ek] = eff.get(ek, 0.0) + float(dv)
    for k, (low, high) in ENV_RANGES.items():
        eff[k] = round(max(low, min(high, eff.get(k, 0.0))), 1)
    return eff


def calculate_fitness(env: dict[str, float], opt_env: dict[str, float]) -> float:
    penalty = 0.0
    for key, weight in ENV_WEIGHTS.items():
        min_v, max_v = ENV_RANGES[key]
        span = max_v - min_v
        diff = abs(float(env.get(key, 0.0)) - float(opt_env.get(key, 0.0))) / span
        penalty += weight * min(1.0, diff * 2.15)
    return round(max(0.0, min(1.0, 1.0 - penalty)), 3)


def classify_status(fitness: float) -> str:
    if fitness >= 0.72:
        return "thriving"
    if fitness >= 0.48:
        return "stable"
    if fitness >= 0.25:
        return "stressed"
    return "dormant"


def status_label_ja(status: str) -> str:
    return {"thriving": "繁栄", "stable": "安定", "stressed": "ストレス", "dormant": "休眠"}.get(status, status)


def resolve_image_path(base_dir: Path, rel_path: str) -> Path | None:
    """WebPを優先し、未配置なら同名のPNGも自動検出する。"""
    p = base_dir / rel_path
    if p.is_file():
        return p
    png_alt = p.with_suffix(".png")
    if png_alt.is_file():
        return png_alt
    return None


def load_image_as_data_uri(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    mime, _ = mimetypes.guess_type(str(path))
    if not mime:
        mime = "image/webp" if path.suffix.lower() == ".webp" else "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"
