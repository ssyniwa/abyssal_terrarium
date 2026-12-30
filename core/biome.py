from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any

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

BIOME_THEMES: dict[str, dict[str, Any]] = {
    "damp_cavern": {
        "label": "湿潤の鐘乳洞",
        "image_file": "assets/biomes/bg_damp_cavern.webp",
        "default_env": {
            "temp": 18.0,
            "humidity": 76.0,
            "light": 20.0,
            "nutrient": 60.0,
            "miasma": 18.0,
        },
        "colors": ["#07131a", "#0d2530", "#091820"],
    },
    "thermal_vent": {
        "label": "深層熱水孔",
        "image_file": "assets/biomes/bg_thermal_vent.webp",
        "default_env": {
            "temp": 42.0,
            "humidity": 38.0,
            "light": 32.0,
            "nutrient": 52.0,
            "miasma": 34.0,
        },
        "colors": ["#1a0b09", "#2c130e", "#120706"],
    },
}

ENV_PRESETS: dict[str, dict[str, float]] = {
    "深淵の湿地": {"temp": 16.0, "humidity": 88.0, "light": 14.0, "nutrient": 66.0, "miasma": 24.0},
    "熱水噴出孔": {"temp": 48.0, "humidity": 26.0, "light": 38.0, "nutrient": 48.0, "miasma": 32.0},
    "氷結の空洞": {"temp": -6.0, "humidity": 30.0, "light": 36.0, "nutrient": 36.0, "miasma": 4.0},
    "瘴気の沼底": {"temp": 22.0, "humidity": 80.0, "light": 8.0, "nutrient": 86.0, "miasma": 82.0},
    "天窓の温室": {"temp": 21.0, "humidity": 64.0, "light": 82.0, "nutrient": 84.0, "miasma": 8.0},
}


def calculate_fitness(env: dict[str, float], opt_env: dict[str, float]) -> float:
    """環境値と種族の最適環境の近さから 0.0〜1.0 の適合度を算出する。"""
    penalty = 0.0
    for key, weight in ENV_WEIGHTS.items():
        min_v, max_v = ENV_RANGES[key]
        span = max_v - min_v
        diff = abs(float(env.get(key, 0.0)) - float(opt_env.get(key, 0.0))) / span
        # 差が小さいうちは緩やか、大きく離れると急減させる
        penalty += weight * min(1.0, diff * 2.15)
    return round(max(0.0, min(1.0, 1.0 - penalty)), 3)


def classify_status(fitness: float) -> str:
    """適合度から個体の健康状態を返す。"""
    if fitness >= 0.72:
        return "thriving"
    if fitness >= 0.48:
        return "stable"
    if fitness >= 0.25:
        return "stressed"
    return "dormant"


def status_label_ja(status: str) -> str:
    return {
        "thriving": "繁栄",
        "stable": "安定",
        "stressed": "ストレス",
        "dormant": "休眠",
    }.get(status, status)


def load_image_as_data_uri(path: Path) -> str | None:
    """ローカル画像が存在すれば Base64 の Data URI に変換する。"""
    if not path.is_file():
        return None
    mime, _ = mimetypes.guess_type(str(path))
    if not mime:
        mime = "image/webp" if path.suffix.lower() == ".webp" else "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"
