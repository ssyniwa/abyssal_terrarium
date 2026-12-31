from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from core.biome import BIOME_THEMES, ENV_PRESETS, status_label_ja
from core.creatures import (
    APEX_COMFORT_THRESHOLD,
    advance_ecosystem_days,
    build_asset_payload,
    create_initial_creatures,
    load_species_bundle,
    spawn_creature,
    update_creature_states,
)
from core.genetics import (
    breed_creatures,
    evaluate_mutation_rate,
    evolve_creature_to_apex,
    preview_evolution,
)
from core.storage import export_save_json, validate_and_load_save

BASE_DIR = Path(__file__).resolve().parent
SPECIES_PATH = BASE_DIR / "data" / "species_master.json"
FRONTEND_HTML_PATH = BASE_DIR / "frontend" / "index.html"

st.set_page_config(
    page_title="Abyssal Terrarium",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data
def get_species_bundle() -> tuple[list[dict], list[dict], dict[str, str]]:
    return load_species_bundle(SPECIES_PATH)


@st.cache_data
def get_frontend_template() -> str:
    return FRONTEND_HTML_PATH.read_text(encoding="utf-8")


species_list, evolution_rules, apex_map = get_species_bundle()
species_map = {sp["species_id"]: sp for sp in species_list}
template_html = get_frontend_template()


def init_session_state() -> None:
    if "day" not in st.session_state:
        st.session_state.day = 1
    if "theme_id" not in st.session_state:
        st.session_state.theme_id = "damp_cavern"
    if "env" not in st.session_state:
        st.session_state.env = dict(BIOME_THEMES[st.session_state.theme_id]["default_env"])
    if "creatures" not in st.session_state:
        creatures, uid_seq = create_initial_creatures(species_list, st.session_state.env, per_species=2)
        st.session_state.creatures = creatures
        st.session_state.uid_seq = uid_seq
    if "discovered" not in st.session_state:
        st.session_state.discovered = [sp["species_id"] for sp in species_list if sp.get("starter", True)]
    if "breed_logs" not in st.session_state:
        st.session_state.breed_logs = []
    if "last_breed_banner" not in st.session_state:
        st.session_state.last_breed_banner = None


def apply_preset(preset_env: dict[str, float]) -> None:
    st.session_state.env = dict(preset_env)
    for k, v in preset_env.items():
        st.session_state[f"slider_{k}"] = float(v)


def build_evolution_dot() -> str:
    lines = [
        "digraph Evolution {",
        '  rankdir=LR;',
        '  bgcolor="transparent";',
        '  node [shape=box, style="rounded,filled", fontname="Sans-Serif", fontsize=10];',
        '  edge [color="#4f7c8c", arrowsize=0.70];',
    ]
    discovered = set(st.session_state.discovered)
    for sp in species_list:
        sid = sp["species_id"]
        tier = sp.get("tier", 1)
        if tier == 1:
            lines.append(f'  "{sid}" [label="{sp["name_ja"]}\\n(初期)", fillcolor="#12303c", fontcolor="#e6f4f8", color="#38e8d6"];')
        elif tier == 2:
            if sid in discovered:
                lines.append(f'  "{sid}" [label="{sp["name_ja"]}\\n(上位)", fillcolor="#2e1b46", fontcolor="#f3e8ff", color="#c084fc"];')
            else:
                lines.append(f'  "{sid}" [label="？？？\\n(未発見)", fillcolor="#182026", fontcolor="#7c93a0", color="#3b4d57", style="rounded,dashed,filled"];')
        else:
            if sid in discovered:
                lines.append(f'  "{sid}" [label="{sp["name_ja"]}\\n(頂点)", fillcolor="#3f3112", fontcolor="#fef9c3", color="#facc15"];')
            else:
                lines.append(f'  "{sid}" [label="？？？\\n(頂点・未発見)", fillcolor="#242014", fontcolor="#a19263", color="#6b5b2a", style="rounded,dashed,filled"];')

    for rule in evolution_rules:
        t = rule["target_species_id"]
        for p in rule["parents"]:
            lines.append(f'  "{p}" -> "{t}";')

    # Connect starter shapes to Tier 3 apex species (comfort adaptation)
    for sp in species_list:
        if sp.get("tier", 1) == 1 and sp["shape"] in apex_map:
            target = apex_map[sp["shape"]]
            lines.append(f'  "{sp["species_id"]}" -> "{target}" [style=dashed, color="#eab308"];')

    lines.append("}")
    return "\n".join(lines)


init_session_state()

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

# Sidebar
with st.sidebar:
    st.title("Abyssal Terrarium")
    st.caption("全27種（初期6 / 上位15 / 頂点6）")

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
    st.session_state.env = {"temp": temp, "humidity": humidity, "light": light, "nutrient": nutrient, "miasma": miasma}

    st.markdown("**環境プリセット**")
    preset_cols = st.columns(2)
    for idx, (label, p_env) in enumerate(ENV_PRESETS.items()):
        with preset_cols[idx % 2]:
            st.button(label, use_container_width=True, on_click=apply_preset, args=(p_env,))

    st.divider()
    st.subheader("生態系の時間進行")
    t1, t2 = st.columns(2)
    if t1.button("＋1日進める", use_container_width=True):
        st.session_state.creatures, newly_ready = advance_ecosystem_days(
            st.session_state.creatures, species_map, st.session_state.env, days=1
        )
        st.session_state.day += 1
        if newly_ready:
            names = ", ".join(c["name_ja"] for c in newly_ready[:3])
            st.session_state.last_breed_banner = (
                "evo",
                f"快適環境を{APEX_COMFORT_THRESHOLD}日維持！ {names} など{len(newly_ready)}体が生態系上位種へ進化可能になりました。",
            )
    if t2.button("＋5日進める", use_container_width=True):
        st.session_state.creatures, newly_ready = advance_ecosystem_days(
            st.session_state.creatures, species_map, st.session_state.env, days=5
        )
        st.session_state.day += 5
        if newly_ready:
            names = ", ".join(c["name_ja"] for c in newly_ready[:3])
            st.session_state.last_breed_banner = (
                "evo",
                f"快適環境を{APEX_COMFORT_THRESHOLD}日維持！ {names} など{len(newly_ready)}体が生態系上位種へ進化可能になりました。",
            )

    st.divider()
    st.subheader("野生個体の補充")
    starter_ids = [sp["species_id"] for sp in species_list if sp.get("starter", True)]
    spawn_sp_id = st.selectbox("種族", options=starter_ids, format_func=lambda sid: species_map[sid]["name_ja"])
    if st.button("＋ 1体追加", use_container_width=True):
        new_cr = spawn_creature(species_map[spawn_sp_id], st.session_state.env, st.session_state.uid_seq)
        st.session_state.creatures.append(new_cr)
        st.session_state.uid_seq += 1

    st.divider()
    st.subheader("セーブ / ロード")
    save_json = export_save_json(
        st.session_state.theme_id,
        st.session_state.env,
        st.session_state.creatures,
        st.session_state.uid_seq,
        st.session_state.discovered,
        st.session_state.breed_logs,
        day=st.session_state.day,
    )
    st.download_button(
        "セーブJSONを保存",
        data=save_json.encode("utf-8"),
        file_name="abyssal_save.json",
        mime="application/json",
        use_container_width=True,
    )
    uploaded = st.file_uploader("セーブJSONを読込", type=["json"], label_visibility="collapsed")
    if uploaded is not None:
        loaded, err = validate_and_load_save(uploaded.read(), species_map)
        if err:
            st.error(err)
        else:
            st.session_state.day = int(loaded.get("day", 1))
            st.session_state.theme_id = loaded["theme_id"]
            apply_preset(loaded["env"])
            st.session_state.creatures = loaded["creatures"]
            st.session_state.uid_seq = int(loaded["uid_seq"])
            st.session_state.discovered = loaded.get("discovered_species", starter_ids)
            st.session_state.breed_logs = loaded.get("breed_logs", [])
            st.success("セーブデータを復元しました。")

    if st.button("生態系をリセット", use_container_width=True):
        st.session_state.day = 1
        creatures, uid_seq = create_initial_creatures(species_list, st.session_state.env, per_species=2)
        st.session_state.creatures = creatures
        st.session_state.uid_seq = uid_seq
        st.session_state.discovered = [sp["species_id"] for sp in species_list if sp.get("starter", True)]
        st.session_state.breed_logs = []
        st.session_state.last_breed_banner = None

# Update fitness from individual genes
creatures = update_creature_states(st.session_state.creatures, species_map, st.session_state.env)
st.session_state.creatures = creatures

# KPIs
total_count = len(creatures)
thriving_count = sum(1 for c in creatures if c["status"] == "thriving")
ready_evolve = [c for c in creatures if c.get("can_evolve")]
discovered_count = len(st.session_state.discovered)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("経過日数", f"Day {st.session_state.day}")
k2.metric("総個体数", f"{total_count} 体")
k3.metric("繁栄中（快適）", f"{thriving_count} 体")
k4.metric("頂点進化可能", f"{len(ready_evolve)} 体")
k5.metric("発見済み図鑑", f"{discovered_count} / {len(species_list)} 種")

# Embedded live ecosystem canvas
assets_payload = build_asset_payload(BASE_DIR, species_list, st.session_state.theme_id)
state_payload = {
    "day": st.session_state.day,
    "apex_threshold": APEX_COMFORT_THRESHOLD,
    "env": st.session_state.env,
    "theme": BIOME_THEMES[st.session_state.theme_id],
    "species": species_list,
    "creatures": creatures,
    "assets": assets_payload,
}
safe_json = json.dumps(state_payload, ensure_ascii=False).replace("</", "<\\/")
components.html(template_html.replace("/*__INITIAL_STATE__*/", safe_json), height=520, scrolling=False)

# Tabs
tab_breed, tab_apex, tab_list, tab_dex, tab_tree, tab_log = st.tabs(
    ["交配ラボ", "快適進化（頂点種）", "個体一覧", "生物図鑑", "進化系統樹", "発見・進化ログ"]
)

with tab_breed:
    if st.session_state.last_breed_banner:
        kind, msg = st.session_state.last_breed_banner
        if kind == "evo":
            st.success(msg)
        elif kind == "mut":
            st.warning(msg)
        else:
            st.info(msg)

    creature_by_uid = {c["uid"]: c for c in creatures}
    options = [c["uid"] for c in creatures]
    fmt = lambda uid: (
        f"{creature_by_uid[uid]['name_ja']} ({uid}) / 第{creature_by_uid[uid]['generation']}世代"
        f" / 適合度{round(creature_by_uid[uid]['fitness']*100)}%"
    )

    col_a, col_b = st.columns(2)
    with col_a:
        parent_a_id = st.selectbox("親個体 A", options=options, index=0, format_func=fmt, key="parent_a")
    with col_b:
        default_b = 2 if len(options) > 2 else (1 if len(options) > 1 else 0)
        parent_b_id = st.selectbox("親個体 B", options=options, index=default_b, format_func=fmt, key="parent_b")

    pa = creature_by_uid[parent_a_id]
    pb = creature_by_uid[parent_b_id]
    mut_rate = evaluate_mutation_rate(pa, pb)
    evo = preview_evolution(pa, pb, st.session_state.env, evolution_rules)

    p1, p2, p3 = st.columns(3)
    p1.metric("予測突然変異率", f"{mut_rate*100:.1f}%")
    if evo:
        target_name = species_map[evo["target_species_id"]]["name_ja"]
        shown_name = target_name if evo["target_species_id"] in st.session_state.discovered else "？？？"
        p2.metric("進化候補", shown_name)
        p3.metric("進化発生率", f"{evo['chance']*100:.0f}%")
        if evo["condition_met"]:
            st.success(f"進化条件を達成中: {evo['hint']}")
        else:
            st.caption("進化条件が未達のため低確率です。不足: " + " / ".join(evo["missing"]))
    else:
        p2.metric("進化候補", "なし（遺伝子交叉）")
        p3.metric("進化発生率", "0%")

    if st.button("交配を実行する", type="primary", use_container_width=True, disabled=(parent_a_id == parent_b_id)):
        child, report = breed_creatures(
            pa, pb, st.session_state.env, species_map, evolution_rules, st.session_state.uid_seq
        )
        st.session_state.creatures.append(child)
        st.session_state.uid_seq += 1
        st.session_state.breed_logs.insert(0, report)

        if child["species_id"] not in st.session_state.discovered:
            st.session_state.discovered.append(child["species_id"])
            st.session_state.last_breed_banner = (
                "evo",
                f"新種発見！『{child['name_ja']}』（{child['uid']}）が誕生し、図鑑と系統樹に登録されました！",
            )
        elif report["is_evolution"]:
            st.session_state.last_breed_banner = (
                "evo",
                f"上位進化が発生！『{child['name_ja']}』（{child['uid']}）が誕生しました。",
            )
        elif report["is_mutation"]:
            st.session_state.last_breed_banner = (
                "mut",
                f"突然変異が発生！『{child['name_ja']}』（{child['uid']}）の環境耐性が変化しました。",
            )
        else:
            st.session_state.last_breed_banner = (
                "info",
                f"交配完了：『{child['name_ja']}』（{child['uid']}）が誕生しました。",
            )
        st.rerun()

with tab_apex:
    st.caption(
        f"個体の適合度が 72%以上（繁栄）のまま **連続{APEX_COMFORT_THRESHOLD}日** 過ごすと、"
        "同系統の**生態系頂点種（Tier 3）**へ進化できます。サイドバーの「＋1日進める / ＋5日進める」で時間を進めてください。"
    )
    if ready_evolve:
        for cr in ready_evolve:
            sp_cur = species_map[cr["species_id"]]
            target_id = apex_map[sp_cur["shape"]]
            sp_target = species_map[target_id]
            with st.container(border=True):
                c_left, c_right = st.columns([3, 1])
                c_left.markdown(
                    f"**{cr['name_ja']} ({cr['uid']})** → **`{sp_target['name_ja']}`**（生態系頂点種）  \n"
                    f"快適継続: `{cr['comfort_days']} / {APEX_COMFORT_THRESHOLD} 日` / 適合度 `{cr['fitness']*100:.0f}%`"
                )
                if c_right.button("頂点進化させる", key=f"evo_{cr['uid']}", type="primary", use_container_width=True):
                    evolved, report = evolve_creature_to_apex(cr, st.session_state.env, species_map, apex_map)
                    idx = next(i for i, x in enumerate(st.session_state.creatures) if x["uid"] == cr["uid"])
                    st.session_state.creatures[idx] = evolved
                    st.session_state.breed_logs.insert(0, report)
                    is_new = evolved["species_id"] not in st.session_state.discovered
                    if is_new:
                        st.session_state.discovered.append(evolved["species_id"])
                    st.session_state.last_breed_banner = (
                        "evo",
                        f"頂点進化完了！『{evolved['name_ja']}』（{evolved['uid']}）へ覚醒しました！"
                        + ("（図鑑に新規登録！）" if is_new else ""),
                    )
                    st.rerun()
    else:
        st.info("現在、進化条件（快適継続5日）を満たした個体はいません。環境を最適値に合わせて時間を進めてください。")

    st.markdown("**快適継続ゲージ一覧（Tier 1〜2）**")
    prog_rows = [
        {
            "ID": c["uid"],
            "種族名": c["name_ja"],
            "適合度(%)": round(c["fitness"] * 100, 1),
            "状態": status_label_ja(c["status"]),
            "快適日数": f"{c['comfort_days']} / {APEX_COMFORT_THRESHOLD}",
            "進化可否": "進化可能" if c.get("can_evolve") else "-",
        }
        for c in creatures
        if species_map[c["species_id"]].get("tier", 1) < 3
    ]
    if prog_rows:
        st.dataframe(pd.DataFrame(prog_rows), use_container_width=True, hide_index=True)

with tab_list:
    df = pd.DataFrame(
        [
            {
                "ID": c["uid"],
                "種族名": c["name_ja"],
                "Tier": species_map[c["species_id"]].get("tier", 1),
                "世代": c["generation"],
                "適合度(%)": round(c["fitness"] * 100, 1),
                "状態": status_label_ja(c["status"]),
                "快適日数": f"{c['comfort_days']} / {APEX_COMFORT_THRESHOLD}" if species_map[c["species_id"]].get("tier", 1) < 3 else "頂点",
                "最適温度(℃)": c["genes"]["temp_opt"],
                "最適湿度(%)": c["genes"]["humidity_opt"],
            }
            for c in creatures
        ]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)

with tab_dex:
    discovered_set = set(st.session_state.discovered)
    cols = st.columns(3)
    for idx, sp in enumerate(species_list):
        with cols[idx % 3]:
            with st.container(border=True):
                tier = sp.get("tier", 1)
                if sp["species_id"] in discovered_set:
                    tag = "頂点種" if tier == 3 else ("上位進化種" if tier == 2 else "初期種")
                    st.markdown(f"**{sp['name_ja']}** `[{tag}]`  \n*{sp['name_en']}*")
                    st.caption(sp["description"])
                    opt = sp["opt_env"]
                    st.write(
                        f"基準最適: 温度 `{opt['temp']}℃` / 湿度 `{opt['humidity']}%` / "
                        f"照度 `{opt['light']}%` / 栄養 `{opt['nutrient']}%` / 瘴気 `{opt['miasma']}%`"
                    )
                else:
                    if tier == 3:
                        st.markdown("**？？？** `[未発見・生態系頂点種]`")
                        st.caption("ヒント：同系統の生物を快適状態（適合度72%以上）で5日連続維持して進化")
                    else:
                        rule = next((r for r in evolution_rules if r["target_species_id"] == sp["species_id"]), None)
                        hint = rule["hint"] if rule else "未知の条件"
                        st.markdown("**？？？** `[未発見・上位種]`")
                        st.caption(f"ヒント：{hint}")

with tab_tree:
    st.graphviz_chart(build_evolution_dot(), use_container_width=True)
    st.caption("実線：異種交配による上位進化（15種） ／ 金破線：快適環境を5日維持した生態系頂点進化（6種）")

with tab_log:
    if not st.session_state.breed_logs:
        st.caption("まだ交配・進化記録がありません。")
    else:
        log_df = pd.DataFrame(
            [
                {
                    "時刻": r["timestamp"],
                    "個体": f"{r['child_name']} ({r['child_uid']})",
                    "世代": r["generation"],
                    "経路": f"{r['parent_a']} × {r['parent_b']}",
                    "結果": "頂点進化" if r.get("is_apex") else ("上位進化" if r["is_evolution"] else ("突然変異" if r["is_mutation"] else "通常継承")),
                    "適合度(%)": round(r["fitness"] * 100, 1),
                }
                for r in st.session_state.breed_logs
            ]
        )
        st.dataframe(log_df, use_container_width=True, hide_index=True)
