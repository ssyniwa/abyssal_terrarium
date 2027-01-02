from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from core.biome import (
    BIOME_THEMES,
    DEFAULT_FLOOR_THEMES,
    ENV_PRESETS,
    FLOOR_EXPANSION_COSTS,
    MAX_FLOORS,
    PROP_CATALOG,
    compute_effective_env,
    status_label_ja,
)
from core.creatures import (
    APEX_COMFORT_THRESHOLD,
    advance_ecosystem_days,
    build_asset_payload,
    create_initial_creatures,
    load_species_bundle,
    spawn_creature,
    update_all_creatures_by_floors,
)
from core.defense import build_wave_preview, calculate_floor_defense, resolve_wave
from core.genetics import breed_creatures, evaluate_mutation_rate, evolve_creature_to_apex, preview_evolution
from core.storage import export_save_json, validate_and_load_save

BASE_DIR = Path(__file__).resolve().parent
SPECIES_PATH = BASE_DIR / "data" / "species_master.json"
FRONTEND_HTML_PATH = BASE_DIR / "frontend" / "index.html"

st.set_page_config(
    page_title="Abyssal Terrarium (Phase 3)",
    page_icon="🏰",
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
    if "wave_num" not in st.session_state:
        st.session_state.wave_num = 1
    if "core_hp" not in st.session_state:
        st.session_state.core_hp = 100
    if "resources" not in st.session_state:
        st.session_state.resources = {"biomass": 180, "dna_fragment": 25, "energy": 110}
    if "floors" not in st.session_state:
        st.session_state.floors = {
            1: {
                "name": "第1階層",
                "theme_id": "damp_cavern",
                "env": dict(BIOME_THEMES["damp_cavern"]["default_env"]),
                "props": [],
            }
        }
    if "active_floor" not in st.session_state:
        st.session_state.active_floor = 1
    if "creatures" not in st.session_state:
        creatures, uid_seq = create_initial_creatures(
            species_list, st.session_state.floors[1]["env"], per_species=2, floor_id=1
        )
        st.session_state.creatures = creatures
        st.session_state.uid_seq = uid_seq
    if "discovered" not in st.session_state:
        st.session_state.discovered = [sp["species_id"] for sp in species_list if sp.get("starter", True)]
    if "breed_logs" not in st.session_state:
        st.session_state.breed_logs = []
    if "defense_logs" not in st.session_state:
        st.session_state.defense_logs = []
    if "last_banner" not in st.session_state:
        st.session_state.last_banner = None
    if "event_chime" not in st.session_state:
        st.session_state.event_chime = None
    if "last_wave_fx" not in st.session_state:
        st.session_state.last_wave_fx = None


def apply_preset_to_floor(fid: int, preset_env: dict[str, float]) -> None:
    st.session_state.floors[fid]["env"] = dict(preset_env)
    for k, v in preset_env.items():
        st.session_state[f"slider_{fid}_{k}"] = float(v)


def build_evolution_dot() -> str:
    lines = [
        "digraph Evolution {",
        '  rankdir=LR; bgcolor="transparent";',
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
                lines.append(f'  "{sid}" [label="？？？\\n(頂点)", fillcolor="#242014", fontcolor="#a19263", color="#6b5b2a", style="rounded,dashed,filled"];')
    for rule in evolution_rules:
        for p in rule["parents"]:
            lines.append(f'  "{p}" -> "{rule["target_species_id"]}";')
    for sp in species_list:
        if sp.get("tier", 1) == 1 and sp["shape"] in apex_map:
            lines.append(f'  "{sp["species_id"]}" -> "{apex_map[sp["shape"]]}" [style=dashed, color="#eab308"];')
    lines.append("}")
    return "\n".join(lines)


init_session_state()


def apply_loaded_save_to_state(loaded: dict) -> None:
    floors = {int(k): v for k, v in loaded["floors"].items()}
    active_floor = int(loaded["active_floor"])
    if active_floor not in floors:
        active_floor = min(floors.keys())

    # Remove stale widget keys before syncing sidebar controls
    for key in list(st.session_state.keys()):
        if key.startswith("slider_") or key.startswith("theme_"):
            del st.session_state[key]

    st.session_state.day = int(loaded["day"])
    st.session_state.wave_num = int(loaded["wave_num"])
    st.session_state.core_hp = int(loaded["core_hp"])
    st.session_state.resources = dict(loaded["resources"])
    st.session_state.floors = floors
    st.session_state.active_floor = active_floor
    st.session_state.creatures = loaded["creatures"]
    st.session_state.uid_seq = int(loaded["uid_seq"])
    st.session_state.discovered = loaded.get("discovered_species", [])
    st.session_state.breed_logs = loaded.get("breed_logs", [])
    st.session_state.defense_logs = loaded.get("defense_logs", [])

    # Sync sidebar widget keys BEFORE widgets are instantiated
    st.session_state["sidebar_active_floor"] = active_floor
    for fid, fdata in floors.items():
        if fdata.get("theme_id") in BIOME_THEMES:
            st.session_state[f"theme_{fid}"] = fdata["theme_id"]
        for ek, ev in fdata.get("env", {}).items():
            st.session_state[f"slider_{fid}_{ek}"] = float(ev)


if "pending_save_load" in st.session_state:
    pending = st.session_state.pop("pending_save_load")
    apply_loaded_save_to_state(pending)
    st.session_state.last_banner = ("evo", "セーブデータを復元し、サイドバーの表示にも反映しました。")

st.markdown(
    """
    <style>
      .stApp { background: radial-gradient(circle at top left, #0a1b24, #060d13 55%); }
      div[data-testid="stMetric"] {
        background: rgba(12, 24, 34, 0.72);
        border: 1px solid rgba(56, 232, 214, 0.18);
        padding: 9px 12px;
        border-radius: 10px;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

# Sidebar
with st.sidebar:
    st.title("Abyssal Terrarium")
    st.caption("Phase 3 — 完成版（全27種・運営防衛）")

    floor_ids = sorted(st.session_state.floors.keys())
    if st.session_state.get("sidebar_active_floor") not in floor_ids:
        st.session_state["sidebar_active_floor"] = st.session_state.active_floor if st.session_state.active_floor in floor_ids else floor_ids[0]
    active_floor = st.selectbox(
        "表示・操作フロア",
        options=floor_ids,
        key="sidebar_active_floor",
        format_func=lambda fid: f"{st.session_state.floors[fid]['name']}（{BIOME_THEMES[st.session_state.floors[fid]['theme_id']]['label']}）",
    )
    st.session_state.active_floor = active_floor
    cur_floor = st.session_state.floors[active_floor]

    theme_options = list(BIOME_THEMES.keys())
    theme_key = f"theme_{active_floor}"
    if st.session_state.get(theme_key) not in theme_options:
        st.session_state[theme_key] = cur_floor["theme_id"] if cur_floor["theme_id"] in theme_options else theme_options[0]
    selected_theme = st.selectbox(
        "フロア背景テーマ",
        options=theme_options,
        format_func=lambda k: BIOME_THEMES[k]["label"],
        key=theme_key,
    )
    cur_floor["theme_id"] = selected_theme

    st.subheader(f"{cur_floor['name']} 基本環境")
    env_base = cur_floor["env"]
    t = st.slider("温度 (℃)", -20.0, 60.0, float(env_base["temp"]), 1.0, key=f"slider_{active_floor}_temp")
    h = st.slider("湿度 (%)", 0.0, 100.0, float(env_base["humidity"]), 1.0, key=f"slider_{active_floor}_humidity")
    l = st.slider("照度 (%)", 0.0, 100.0, float(env_base["light"]), 1.0, key=f"slider_{active_floor}_light")
    n = st.slider("栄養度 (%)", 0.0, 100.0, float(env_base["nutrient"]), 1.0, key=f"slider_{active_floor}_nutrient")
    m = st.slider("瘴気濃度 (%)", 0.0, 100.0, float(env_base["miasma"]), 1.0, key=f"slider_{active_floor}_miasma")
    cur_floor["env"] = {"temp": t, "humidity": h, "light": l, "nutrient": n, "miasma": m}

    st.markdown("**環境プリセット**")
    preset_cols = st.columns(2)
    for idx, (label, p_env) in enumerate(ENV_PRESETS.items()):
        with preset_cols[idx % 2]:
            st.button(label, use_container_width=True, on_click=apply_preset_to_floor, args=(active_floor, p_env))

    st.divider()
    st.subheader("時間進行（資源産出・適応）")
    tc1, tc2 = st.columns(2)
    for btn_col, days in ((tc1, 1), (tc2, 5)):
        if btn_col.button(f"＋{days}日進める", use_container_width=True):
            st.session_state.creatures, newly_ready, gained = advance_ecosystem_days(
                st.session_state.creatures, species_map, st.session_state.floors, days=days
            )
            st.session_state.day += days
            for rk, rv in gained.items():
                st.session_state.resources[rk] += rv
            msg = f"{days}日経過：バイオマス+{gained['biomass']} / エネルギー+{gained['energy']} / DNA片+{gained['dna_fragment']}"
            if newly_ready:
                msg += f" ／ {len(newly_ready)}体が頂点進化可能になりました！"
                st.session_state.event_chime = "evo"
            st.session_state.last_banner = ("evo" if newly_ready else "info", msg)

    st.divider()
    st.subheader("セーブ / ロード")
    save_json = export_save_json(
        st.session_state.day,
        st.session_state.wave_num,
        st.session_state.core_hp,
        st.session_state.resources,
        st.session_state.floors,
        st.session_state.active_floor,
        st.session_state.creatures,
        st.session_state.uid_seq,
        st.session_state.discovered,
        st.session_state.breed_logs,
        st.session_state.defense_logs,
    )
    st.download_button(
        "セーブJSONを保存",
        data=save_json.encode("utf-8"),
        file_name="abyssal_save_v3.json",
        mime="application/json",
        use_container_width=True,
    )
    uploaded = st.file_uploader("セーブJSONを読込", type=["json"], label_visibility="collapsed")
    if uploaded is None:
        st.session_state.pop("last_loaded_save_hash", None)
    else:
        raw_bytes = uploaded.read()
        file_hash = hashlib.sha256(raw_bytes).hexdigest()
        if st.session_state.get("last_loaded_save_hash") != file_hash:
            loaded, err = validate_and_load_save(raw_bytes, species_map)
            if err:
                st.error(err)
            else:
                st.session_state["last_loaded_save_hash"] = file_hash
                st.session_state["pending_save_load"] = loaded
                st.rerun()

    if st.button("新規データでやり直す", use_container_width=True):
        st.session_state.clear()
        st.rerun()

# Recompute creature states across all floors
st.session_state.creatures = update_all_creatures_by_floors(
    st.session_state.creatures, species_map, st.session_state.floors
)
creatures = st.session_state.creatures
floor_creatures = [c for c in creatures if int(c.get("floor_id", 1)) == active_floor]
eff_env = compute_effective_env(cur_floor["env"], cur_floor.get("props", []))

# Top KPI bar
res = st.session_state.resources
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("経過 / コアHP", f"D{st.session_state.day} / {st.session_state.core_hp}%")
k2.metric("バイオマス", f"{res['biomass']}")
k3.metric("エネルギー", f"{res['energy']}")
k4.metric("DNA片", f"{res['dna_fragment']}")
k5.metric("図鑑発見", f"{len(st.session_state.discovered)} / {len(species_list)}")
k6.metric("総戦力", f"{sum(calculate_floor_defense(creatures, species_map, f) for f in st.session_state.floors):.0f}")

if st.session_state.last_banner:
    kind, msg = st.session_state.last_banner
    if kind == "evo":
        st.success(msg)
    elif kind == "mut":
        st.warning(msg)
    elif kind == "err":
        st.error(msg)
    else:
        st.info(msg)

# Render active floor live canvas
assets_payload = build_asset_payload(BASE_DIR, species_list, cur_floor["theme_id"])
state_payload = {
    "day": st.session_state.day,
    "floor_name": cur_floor["name"],
    "apex_threshold": APEX_COMFORT_THRESHOLD,
    "env": eff_env,
    "theme": BIOME_THEMES[cur_floor["theme_id"]],
    "props": cur_floor.get("props", []),
    "species": species_list,
    "creatures": floor_creatures,
    "assets": assets_payload,
    "event_chime": st.session_state.event_chime,
    "last_wave": st.session_state.last_wave_fx,
}
st.session_state.event_chime = None
st.session_state.last_wave_fx = None

safe_json = json.dumps(state_payload, ensure_ascii=False).replace("</", "<\\/")
components.html(template_html.replace("/*__INITIAL_STATE__*/", safe_json), height=490, scrolling=False)

# Tabs
tab_ops, tab_wave, tab_breed, tab_apex, tab_dex, tab_tree, tab_guide = st.tabs(
    ["フロア・装置運営", "侵入者Wave防衛", "交配ラボ", "快適進化（頂点種）", "図鑑・個体一覧", "進化系統樹・ログ", "攻略ガイド"]
)

with tab_ops:
    c_exp, c_prop = st.columns([1, 1.3])
    with c_exp:
        st.subheader("階層拡張")
        next_fid = len(st.session_state.floors) + 1
        if next_fid <= MAX_FLOORS:
            cost = FLOOR_EXPANSION_COSTS[next_fid]
            can_buy = res["biomass"] >= cost["biomass"] and res["energy"] >= cost["energy"]
            st.write(f"次の階層：**第{next_fid}階層**（コスト：バイオマス `{cost['biomass']}` / エネルギー `{cost['energy']}`）")
            if st.button(f"第{next_fid}階層を開削する", disabled=not can_buy, type="primary", use_container_width=True):
                res["biomass"] -= cost["biomass"]
                res["energy"] -= cost["energy"]
                theme_id = DEFAULT_FLOOR_THEMES.get(next_fid, "damp_cavern")
                st.session_state.floors[next_fid] = {
                    "name": f"第{next_fid}階層",
                    "theme_id": theme_id,
                    "env": dict(BIOME_THEMES[theme_id]["default_env"]),
                    "props": [],
                }
                st.session_state.active_floor = next_fid
                st.session_state.last_banner = ("evo", f"第{next_fid}階層を開削しました！サイドバーから移動できます。")
                st.rerun()
        else:
            st.success("全5階層を開放済みです！")

        st.divider()
        st.subheader("野生個体の補充（現在フロア）")
        starter_ids = [sp["species_id"] for sp in species_list if sp.get("starter", True)]
        spawn_sp_id = st.selectbox("種族", options=starter_ids, format_func=lambda sid: species_map[sid]["name_ja"])
        spawn_cost = 25
        if st.button(f"＋1体召喚（バイオマス {spawn_cost}）", disabled=(res["biomass"] < spawn_cost), use_container_width=True):
            res["biomass"] -= spawn_cost
            new_cr = spawn_creature(species_map[spawn_sp_id], eff_env, st.session_state.uid_seq, floor_id=active_floor)
            st.session_state.creatures.append(new_cr)
            st.session_state.uid_seq += 1
            st.rerun()

        st.divider()
        st.subheader("個体のフロア移動")
        if len(st.session_state.floors) > 1 and floor_creatures:
            move_id = st.selectbox(
                "移動させる個体",
                options=[c["uid"] for c in floor_creatures],
                format_func=lambda uid: f"{next(x['name_ja'] for x in floor_creatures if x['uid']==uid)} ({uid})",
            )
            dest_options = [fid for fid in sorted(st.session_state.floors.keys()) if fid != active_floor]
            dest_fid = st.selectbox("移動先", options=dest_options, format_func=lambda fid: st.session_state.floors[fid]["name"])
            if st.button("移動を実行", use_container_width=True):
                for c in st.session_state.creatures:
                    if c["uid"] == move_id:
                        c["floor_id"] = dest_fid
                        break
                st.session_state.last_banner = ("info", f"{move_id} を第{dest_fid}階層へ移動しました。")
                st.rerun()
        else:
            st.caption("第2階層を開削すると、個体をフロア間で再配置できます。")

    with c_prop:
        st.subheader(f"{cur_floor['name']} の環境装置")
        st.caption(f"実効環境値 → 温度 `{eff_env['temp']}℃` / 湿度 `{eff_env['humidity']}%` / 照度 `{eff_env['light']}%` / 栄養 `{eff_env['nutrient']}%` / 瘴気 `{eff_env['miasma']}%`")
        p_cols = st.columns(2)
        for idx, (pid, meta) in enumerate(PROP_CATALOG.items()):
            with p_cols[idx % 2]:
                with st.container(border=True):
                    st.markdown(f"**{meta['name_ja']}**  \n{meta['desc']}")
                    prop_state = "画像適用中" if pid in assets_payload.get("props", {}) else "仮描画"
                    st.caption(f"費用: バイオマス `{meta['cost_biomass']}` / エネルギー `{meta['cost_energy']}`（{prop_state}）")
                    affordable = res["biomass"] >= meta["cost_biomass"] and res["energy"] >= meta["cost_energy"]
                    if st.button("設置", key=f"buy_{pid}", disabled=(not affordable or len(cur_floor["props"]) >= 6), use_container_width=True):
                        res["biomass"] -= meta["cost_biomass"]
                        res["energy"] -= meta["cost_energy"]
                        cur_floor["props"].append({"prop_id": pid, "name_ja": meta["name_ja"], "color": meta["color"]})
                        st.session_state.event_chime = "evo"
                        st.rerun()

        if cur_floor["props"]:
            st.markdown("**設置済みの装置（最大6基）**")
            for i, p in enumerate(cur_floor["props"]):
                rc1, rc2 = st.columns([3, 1])
                rc1.write(f"• {p['name_ja']}")
                if rc2.button("撤去", key=f"rm_{active_floor}_{i}", use_container_width=True):
                    cur_floor["props"].pop(i)
                    st.rerun()

with tab_wave:
    wave = build_wave_preview(st.session_state.wave_num)
    w1, w2, w3 = st.columns(3)
    w1.metric("次回の侵入者", wave["name_ja"])
    w2.metric("侵入者戦力", f"{wave['power']}")
    total_def = sum(calculate_floor_defense(creatures, species_map, f) for f in st.session_state.floors)
    w3.metric("ダンジョン総防衛力", f"{total_def:.0f}")

    st.caption(
        f"撃退報酬：バイオマス `+{wave['rewards']['biomass']}` / エネルギー `+{wave['rewards']['energy']}` / DNA片 `+{wave['rewards']['dna_fragment']}`"
    )
    if st.button("侵入者Waveを迎撃開始！", type="primary", use_container_width=True, disabled=(st.session_state.core_hp <= 0)):
        result = resolve_wave(st.session_state.wave_num, st.session_state.floors, creatures, species_map)
        st.session_state.defense_logs.insert(0, result)
        for rk, rv in result["rewards"].items():
            res[rk] += rv
        st.session_state.core_hp = max(0, st.session_state.core_hp - result["core_damage"])
        st.session_state.last_wave_fx = {
            "floor_match": True,
            "victory": result["victory"],
            "color": result["enemy_color"],
        }
        if result["victory"]:
            st.session_state.wave_num += 1
            st.session_state.last_banner = ("evo", f"撃退成功！ {result['enemy_name']} を退け、報酬を獲得しました。")
        else:
            st.session_state.last_banner = ("err", f"突破されました…コアHP -{result['core_damage']}%（生物を増やすか上位進化させて再挑戦！）")
        st.rerun()

    st.markdown("**階層別 防衛戦力**")
    def_rows = [
        {
            "階層": st.session_state.floors[fid]["name"],
            "配置個体数": sum(1 for c in creatures if int(c.get("floor_id", 1)) == fid),
            "防衛戦力": calculate_floor_defense(creatures, species_map, fid),
        }
        for fid in sorted(st.session_state.floors.keys())
    ]
    st.dataframe(pd.DataFrame(def_rows), use_container_width=True, hide_index=True)

    if st.session_state.defense_logs:
        st.markdown("**過去のWave迎撃ログ**")
        d_rows = [
            {
                "時刻": r["timestamp"],
                "Wave": r["wave"],
                "侵入者": r["enemy_name"],
                "結果": "撃退成功" if r["victory"] else f"突破（コア-{r['core_damage']}%）",
                "敵残存": r["remaining_enemy"],
            }
            for r in st.session_state.defense_logs
        ]
        st.dataframe(pd.DataFrame(d_rows), use_container_width=True, hide_index=True)

with tab_breed:
    if len(floor_creatures) < 2:
        st.info("交配には現在フロアに2体以上の個体が必要です。野生個体を補充するか、他フロアから移動させてください。")
    else:
        c_by_uid = {c["uid"]: c for c in floor_creatures}
        opts = [c["uid"] for c in floor_creatures]
        fmt = lambda uid: f"{c_by_uid[uid]['name_ja']} ({uid}) / 第{c_by_uid[uid]['generation']}世代 / 適合度{round(c_by_uid[uid]['fitness']*100)}%"
        ca, cb = st.columns(2)
        pa_id = ca.selectbox("親個体 A", options=opts, index=0, format_func=fmt)
        pb_id = cb.selectbox("親個体 B", options=opts, index=(2 if len(opts) > 2 else 1), format_func=fmt)
        pa, pb = c_by_uid[pa_id], c_by_uid[pb_id]
        mut_rate = evaluate_mutation_rate(pa, pb)
        evo = preview_evolution(pa, pb, eff_env, evolution_rules)

        p1, p2, p3 = st.columns(3)
        p1.metric("予測突然変異率", f"{mut_rate*100:.1f}%")
        if evo:
            shown = species_map[evo["target_species_id"]]["name_ja"] if evo["target_species_id"] in st.session_state.discovered else "？？？"
            p2.metric("進化候補", shown)
            p3.metric("進化発生率", f"{evo['chance']*100:.0f}%")
            if evo["condition_met"]:
                st.success(f"進化条件を達成中: {evo['hint']}")
            else:
                st.caption("不足条件: " + " / ".join(evo["missing"]))
        else:
            p2.metric("進化候補", "なし（遺伝子交叉）")
            p3.metric("進化発生率", "0%")

        dna_cost = 10
        can_breed = (pa_id != pb_id) and (res["dna_fragment"] >= dna_cost)
        if st.button(f"交配を実行する（DNA片 {dna_cost}）", type="primary", use_container_width=True, disabled=not can_breed):
            res["dna_fragment"] -= dna_cost
            child, report = breed_creatures(
                pa, pb, eff_env, species_map, evolution_rules, st.session_state.uid_seq, floor_id=active_floor
            )
            st.session_state.creatures.append(child)
            st.session_state.uid_seq += 1
            st.session_state.breed_logs.insert(0, report)
            if child["species_id"] not in st.session_state.discovered:
                st.session_state.discovered.append(child["species_id"])
                st.session_state.event_chime = "evo"
                st.session_state.last_banner = ("evo", f"新種発見！『{child['name_ja']}』（{child['uid']}）が誕生しました！")
            elif report["is_evolution"]:
                st.session_state.event_chime = "evo"
                st.session_state.last_banner = ("evo", f"上位進化！『{child['name_ja']}』（{child['uid']}）が誕生しました。")
            elif report["is_mutation"]:
                st.session_state.last_banner = ("mut", f"突然変異！『{child['name_ja']}』（{child['uid']}）が誕生しました。")
            else:
                st.session_state.last_banner = ("info", f"交配完了：『{child['name_ja']}』（{child['uid']}）が誕生しました。")
            st.rerun()

with tab_apex:
    ready_evolve = [c for c in creatures if c.get("can_evolve")]
    st.caption(f"適合度72%以上（繁栄）を**連続{APEX_COMFORT_THRESHOLD}日**維持すると、生態系頂点種（Tier 3）へ進化可能です。")
    if ready_evolve:
        for cr in ready_evolve:
            sp_cur = species_map[cr["species_id"]]
            sp_target = species_map[apex_map[sp_cur["shape"]]]
            with st.container(border=True):
                c_l, c_r = st.columns([3, 1])
                c_l.markdown(f"**{cr['name_ja']} ({cr['uid']})** [第{cr['floor_id']}階層] → **`{sp_target['name_ja']}`**")
                if c_r.button("頂点進化", key=f"evo_{cr['uid']}", type="primary", use_container_width=True):
                    evolved, report = evolve_creature_to_apex(cr, eff_env, species_map, apex_map)
                    idx = next(i for i, x in enumerate(st.session_state.creatures) if x["uid"] == cr["uid"])
                    st.session_state.creatures[idx] = evolved
                    st.session_state.breed_logs.insert(0, report)
                    if evolved["species_id"] not in st.session_state.discovered:
                        st.session_state.discovered.append(evolved["species_id"])
                    st.session_state.event_chime = "evo"
                    st.session_state.last_banner = ("evo", f"頂点進化完了！『{evolved['name_ja']}』へ覚醒しました！")
                    st.rerun()
    else:
        st.info("現在、進化条件を達成した個体はいません。")

with tab_dex:
    st.subheader("個体一覧（全階層）")
    df = pd.DataFrame(
        [
            {
                "ID": c["uid"],
                "階層": f"第{c['floor_id']}階層",
                "種族名": c["name_ja"],
                "Tier": species_map[c["species_id"]].get("tier", 1),
                "適合度(%)": round(c["fitness"] * 100, 1),
                "状態": status_label_ja(c["status"]),
                "快適日数": f"{c['comfort_days']}/{APEX_COMFORT_THRESHOLD}" if species_map[c["species_id"]].get("tier", 1) < 3 else "頂点",
            }
            for c in creatures
        ]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.subheader(f"生物図鑑（{len(st.session_state.discovered)} / {len(species_list)} 種）")
    discovered_set = set(st.session_state.discovered)
    cols = st.columns(3)
    for idx, sp in enumerate(species_list):
        with cols[idx % 3]:
            with st.container(border=True):
                tier = sp.get("tier", 1)
                if sp["species_id"] in discovered_set:
                    tag = "頂点" if tier == 3 else ("上位" if tier == 2 else "初期")
                    st.markdown(f"**{sp['name_ja']}** `[{tag}]`")
                    st.caption(sp["description"])
                else:
                    if tier == 3:
                        st.markdown("**？？？** `[頂点・未発見]`")
                        st.caption("快適状態（適合度72%以上）を5日連続維持")
                    else:
                        rule = next((r for r in evolution_rules if r["target_species_id"] == sp["species_id"]), None)
                        st.markdown("**？？？** `[上位・未発見]`")
                        st.caption(f"ヒント：{rule['hint'] if rule else '未知の条件'}")

with tab_tree:
    st.graphviz_chart(build_evolution_dot(), use_container_width=True)
    if st.session_state.breed_logs:
        st.subheader("発見・進化ログ")
        l_df = pd.DataFrame(
            [
                {
                    "時刻": r["timestamp"],
                    "個体": f"{r['child_name']} ({r['child_uid']})",
                    "経路": f"{r['parent_a']} × {r['parent_b']}",
                    "結果": "頂点進化" if r.get("is_apex") else ("上位進化" if r["is_evolution"] else ("突然変異" if r["is_mutation"] else "通常継承")),
                }
                for r in st.session_state.breed_logs
            ]
        )
        st.dataframe(l_df, use_container_width=True, hide_index=True)

with tab_guide:
    st.subheader("現在のおすすめアクション")
    tips: list[str] = []
    ready_now = [c for c in creatures if c.get("can_evolve")]
    next_wave = build_wave_preview(st.session_state.wave_num)
    cur_total_def = sum(calculate_floor_defense(creatures, species_map, f) for f in st.session_state.floors)

    if ready_now:
        tips.append(f"**頂点進化のチャンス**：`{len(ready_now)}体` が快適継続5日を達成しています。「快適進化（頂点種）」タブで覚醒させると戦力が大幅に上がります。")
    if res["dna_fragment"] < 10:
        tips.append("**DNA片が不足**：サイドバーの「＋5日進める」で上位種に産出させるか、「侵入者Wave防衛」で撃退報酬を獲得しましょう。")
    if cur_total_def >= next_wave["power"] * 1.08:
        tips.append(f"**Wave {next_wave['wave']} 迎撃可能**：現在の総防衛力（`{cur_total_def:.0f}`）が敵戦力（`{next_wave['power']}`）を上回っています。報酬回収の好機です。")
    else:
        tips.append(f"**防衛力を強化中**：次Wave（戦力 `{next_wave['power']}`）に対して現在 `{cur_total_def:.0f}` です。適合度アップ・交配で上位種（2.1倍戦力）を増やすのが近道です。")
    if len(st.session_state.floors) == 1 and res["biomass"] >= 120 and res["energy"] >= 60:
        tips.append("**第2階層を開削可能**：「フロア・装置運営」タブから新しい階層を作ると、高温系と冷湿系を分けて効率的に育てられます。")

    for tip in tips:
        st.info(tip)

    g1, g2 = st.columns(2)
    with g1:
        st.subheader("序盤の進め方（最短ルート）")
        st.markdown(
            """
            1. **プリセットで初期生物を繁栄させる**  
               まずはサイドバーの「深淵の湿地」などを押し、第1階層の適合度72%以上（繁栄）の個体を増やします。
            2. **「＋5日進める」で資源を貯める**  
               繁栄中の個体が多いほどバイオマス・エネルギーが効率よく増え、**快適日数**も自動で貯まります。
            3. **最初のWaveを迎撃してDNA片を稼ぐ**  
               初期12体いれば Wave 1 は十分撃退できます。得たDNA片で「交配ラボ」を回しましょう。
            4. **第2階層を開削して環境を分ける**  
               1つのフロアで全種を快適にするのは難しいため、**湿潤・熱水・氷結・瘴気・天窓**と階層ごとに役割分担させるのが鉄則です。
            """
        )

        st.subheader("頂点進化（Tier 3）のコツ")
        st.markdown(
            """
            - 適合度 **72%以上（繁栄）** のまま **連続5日** 過ごすと、個体に金色のパルス輪が出て頂点種へ進化できます。
            - **安定（48〜71%）** では日数は増減せず、**ストレス・休眠（47%以下）** では `-1日` 戻ります。
            - 頂点種になると **戦力倍率4.0倍** ＆ 毎日DNA片を安定産出するようになるため、運営が一気に楽になります。
            """
        )

    with g2:
        st.subheader("交配・進化・突然変異のテクニック")
        st.markdown(
            """
            - **上位進化（15種）は環境条件が鍵**：親の組み合わせが合っていても、条件未達だと発生率が大きく下がります。「交配ラボ」で不足条件を確認してからプリセットや装置で調整してください。
            - **突然変異はあえてストレス下で**：両親の平均適合度が低いほど突然変異率（最大65%）が上昇し、環境耐性が大きくずれた個体が生まれます。
            - **環境装置で微調整する**：基本スライダーに加えて装置（発光苔・熱水孔・氷結結晶柱など）を置くと、複数条件を同時に満たしやすくなります。
            """
        )

        st.subheader("戦力倍率と防衛のポイント")
        st.dataframe(
            pd.DataFrame(
                [
                    {"階層ランク": "Tier 1（初期種）", "戦力倍率": "1.0 倍", "日次DNA産出": "0"},
                    {"階層ランク": "Tier 2（交配上位種）", "戦力倍率": "2.1 倍", "日次DNA産出": "+1 / 繁栄時"},
                    {"階層ランク": "Tier 3（生態系頂点種）", "戦力倍率": "4.0 倍", "日次DNA産出": "+3 / 繁栄時"},
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    with st.expander("上位進化レシピ一覧（環境グループ別・全15種）"):
        recipe_rows = []
        for rule in evolution_rules:
            t_id = rule["target_species_id"]
            discovered_flag = "発見済" if t_id in st.session_state.discovered else "未発見"
            name_disp = species_map[t_id]["name_ja"] if t_id in st.session_state.discovered else "？？？"
            recipe_rows.append(
                {
                    "状態": discovered_flag,
                    "上位種": name_disp,
                    "親組み合わせ・発生条件ヒント": rule["hint"],
                }
            )
        st.dataframe(pd.DataFrame(recipe_rows), use_container_width=True, hide_index=True)
