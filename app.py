from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from core.biome import BIOME_THEMES, ENV_PRESETS, status_label_ja
from core.creatures import (
    build_asset_payload,
    create_initial_creatures,
    load_species_master,
    spawn_creature,
    update_creature_states,
)

BASE_DIR = Path(__file__).resolve().parent
SPECIES_PATH = BASE_DIR / "data" / "species_master.json"
FRONTEND_HTML_PATH = BASE_DIR / "frontend" / "index.html"

st.set_page_config(
    page_title="Abyssal Terrarium (MVP)",
    page_icon="🧫",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data
def get_species_data() -> list[dict]:
    return load_species_master(SPECIES_PATH)


@st.cache_data
def get_frontend_template() -> str:
    return FRONTEND_HTML_PATH.read_text(encoding="utf-8")


species_list = get_species_data()
species_map = {sp["species_id"]: sp for sp in species_list}
template_html = get_frontend_template()


def init_session_state() -> None:
    if "theme_id" not in st.session_state:
        st.session_state.theme_id = "damp_cavern"
    if "env" not in st.session_state:
        st.session_state.env = dict(BIOME_THEMES[st.session_state.theme_id]["default_env"])
    if "creatures" not in st.session_state:
        creatures, uid_seq = create_initial_creatures(species_list, st.session_state.env, per_species=2)
        st.session_state.creatures = creatures
        st.session_state.uid_seq = uid_seq


def apply_preset(preset_env: dict[str, float]) -> None:
    st.session_state.env = dict(preset_env)
    for k, v in preset_env.items():
        st.session_state[f"slider_{k}"] = float(v)


init_session_state()

# Custom dark accent styling
st.markdown(
    """
    <style>
      .stApp { background: radial-gradient(circle at top left, #0a1b24, #060d13 55%); }
      div[data-testid="stMetric"] {
        background: rgba(12, 24, 34, 0.72);
        border: 1px solid rgba(56, 232, 214, 0.18);
        padding: 10px 14px;
        border-radius: 10px;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

# Sidebar controls
with st.sidebar:
    st.title("Abyssal Terrarium")
    st.caption("Phase 1 MVP — 生態系ビュー")

    theme_options = list(BIOME_THEMES.keys())
    selected_theme = st.selectbox(
        "バイオーム背景",
        options=theme_options,
        index=theme_options.index(st.session_state.theme_id),
        format_func=lambda k: BIOME_THEMES[k]["label"],
    )
    st.session_state.theme_id = selected_theme

    st.subheader("環境パラメータ")
    temp = st.slider("温度 (℃)", -20.0, 60.0, float(st.session_state.env["temp"]), 1.0, key="slider_temp")
    humidity = st.slider("湿度 (%)", 0.0, 100.0, float(st.session_state.env["humidity"]), 1.0, key="slider_humidity")
    light = st.slider("照度 (%)", 0.0, 100.0, float(st.session_state.env["light"]), 1.0, key="slider_light")
    nutrient = st.slider("栄養度 (%)", 0.0, 100.0, float(st.session_state.env["nutrient"]), 1.0, key="slider_nutrient")
    miasma = st.slider("瘴気濃度 (%)", 0.0, 100.0, float(st.session_state.env["miasma"]), 1.0, key="slider_miasma")

    st.session_state.env = {
        "temp": temp,
        "humidity": humidity,
        "light": light,
        "nutrient": nutrient,
        "miasma": miasma,
    }

    st.markdown("**環境プリセット**")
    preset_cols = st.columns(2)
    for idx, (label, p_env) in enumerate(ENV_PRESETS.items()):
        with preset_cols[idx % 2]:
            st.button(label, use_container_width=True, on_click=apply_preset, args=(p_env,))

    st.divider()
    st.subheader("個体スポーン")
    spawn_sp_id = st.selectbox(
        "追加する種族",
        options=[sp["species_id"] for sp in species_list],
        format_func=lambda sid: species_map[sid]["name_ja"],
    )
    if st.button("＋ 1体追加", use_container_width=True):
        new_cr = spawn_creature(
            species_map[spawn_sp_id],
            st.session_state.env,
            st.session_state.uid_seq,
        )
        st.session_state.creatures.append(new_cr)
        st.session_state.uid_seq += 1

    if st.button("生態系をリセット", use_container_width=True):
        creatures, uid_seq = create_initial_creatures(species_list, st.session_state.env, per_species=2)
        st.session_state.creatures = creatures
        st.session_state.uid_seq = uid_seq

# Update creature fitness based on latest environment sliders
creatures = update_creature_states(st.session_state.creatures, species_map, st.session_state.env)
st.session_state.creatures = creatures

# Summary KPIs
total_count = len(creatures)
thriving_count = sum(1 for c in creatures if c["status"] == "thriving")
stressed_count = sum(1 for c in creatures if c["status"] == "stressed")
dormant_count = sum(1 for c in creatures if c["status"] == "dormant")
avg_fitness = (sum(c["fitness"] for c in creatures) / total_count * 100.0) if total_count else 0.0

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("総個体数", f"{total_count} 体")
k2.metric("繁栄中", f"{thriving_count} 体")
k3.metric("ストレス", f"{stressed_count} 体")
k4.metric("休眠", f"{dormant_count} 体")
k5.metric("平均環境適合度", f"{avg_fitness:.1f}%")

# Build payload for embedded HTML5 Canvas simulation
assets_payload = build_asset_payload(BASE_DIR, species_list, st.session_state.theme_id)
state_payload = {
    "env": st.session_state.env,
    "theme": BIOME_THEMES[st.session_state.theme_id],
    "species": species_list,
    "creatures": creatures,
    "assets": assets_payload,
}

safe_json = json.dumps(state_payload, ensure_ascii=False).replace("</", "<\\/")
embedded_html = template_html.replace("/*__INITIAL_STATE__*/", safe_json)

components.html(embedded_html, height=540, scrolling=False)

# Bottom tabs
tab_list, tab_dex, tab_env = st.tabs(["個体一覧", "生物図鑑（MVP 6種）", "環境診断"])

with tab_list:
    df = pd.DataFrame(
        [
            {
                "ID": c["uid"],
                "種族名": c["name_ja"],
                "世代": c["generation"],
                "適合度(%)": round(c["fitness"] * 100, 1),
                "状態": status_label_ja(c["status"]),
                "サイズ": c["size"],
                "速度": c["speed"],
                "発光度": c["biolum"],
            }
            for c in creatures
        ]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)

with tab_dex:
    cols = st.columns(3)
    for idx, sp in enumerate(species_list):
        with cols[idx % 3]:
            with st.container(border=True):
                st.markdown(f"**{sp['name_ja']}**  \n*{sp['name_en']}*")
                st.caption(sp["description"])
                opt = sp["opt_env"]
                st.write(
                    f"最適: 温度 `{opt['temp']}℃` / 湿度 `{opt['humidity']}%` / "
                    f"照度 `{opt['light']}%` / 栄養 `{opt['nutrient']}%` / 瘴気 `{opt['miasma']}%`"
                )
                has_img = sp["species_id"] in assets_payload["creatures"]
                img_state = "適用中" if has_img else "仮描画（未配置）"
                st.caption(f"画像パス: `{sp['image_file']}`（{img_state}）")

with tab_env:
    env_rows = []
    for sp in species_list:
        env_rows.append(
            {
                "種族": sp["name_ja"],
                "適合度(%)": round(
                    next(c["fitness"] for c in creatures if c["species_id"] == sp["species_id"]) * 100, 1
                )
                if any(c["species_id"] == sp["species_id"] for c in creatures)
                else 0.0,
            }
        )
    chart_df = pd.DataFrame(env_rows).set_index("種族")
    st.bar_chart(chart_df, height=280)
    st.caption("スライダーや環境プリセットを変更すると、各生物の適合度と生態系ビューの色調・粒子・行動が即時更新されます。")
