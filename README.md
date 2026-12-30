# Abyssal Terrarium (Phase 1 MVP)

未知の生物を環境変化・交配で進化させるダンジョン運営シミュレーションの **Phase 1（MVP）** です。
Streamlit をホスト基盤にし、生態系シミュレーションと描画を埋め込みの HTML5 Canvas + JavaScript で 60fps 動作させます。

## セットアップ & 起動方法

```bash
pip install -r requirements.txt
streamlit run app.py
```

## ディレクトリ構成

- `app.py` — Streamlit メインUI（サイドバー制御、KPI、図鑑・環境診断タブ）
- `core/biome.py` — 環境パラメータ定義、適合度計算、画像Base64読み込み
- `core/creatures.py` — 生物スポーン、状態更新、アセット収集
- `data/species_master.json` — MVP用の未知生物6種マスタデータ
- `frontend/index.html` — HTML5 Canvas + JS 生態系ビュー（仮描画＆画像スプライト自動切替）
- `assets/` — Gemini事前生成WebP画像の配置先（任意）

## Gemini事前生成画像の組み込み方

画像が未配置でも、内蔵の**プロシージャル発光シルエット**でそのまま起動できます。
Geminiで生成した WebP 画像を以下のパスに置くと、アプリが自動検出して差し替えます（再起動不要またはリロードで反映）。

### 生物スプライト（推奨: 透過WebP 512×512px）
- `assets/creatures/sp_spore_mite.webp`
- `assets/creatures/sp_myco_jelly.webp`
- `assets/creatures/sp_cinder_crab.webp`
- `assets/creatures/sp_frost_moth.webp`
- `assets/creatures/sp_miasma_slug.webp`
- `assets/creatures/sp_lumen_fern.webp`

### バイオーム背景（推奨: WebP 1280×720px）
- `assets/biomes/bg_damp_cavern.webp`
- `assets/biomes/bg_thermal_vent.webp`

## MVPでできること
1. **環境操作**：温度・湿度・照度・栄養度・瘴気濃度の5軸調整＆プリセット切替
2. **リアルタイム生態系ビュー**：環境に応じた霧・光条・色温度・胞子・瘴気演出
3. **個体インスペクター**：Canvas上の生物をクリックして最適環境バーと適合度を確認
4. **栄養胞子ドロップ**：何もない場所をクリックして近くの生物を引き寄せる
5. **生物の追加＆図鑑**：サイドバーからのスポーン、個体一覧テーブル、適合度棒グラフ
