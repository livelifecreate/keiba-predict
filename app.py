"""
競馬予想ビューア — Streamlit アプリ
"""
import csv
import io
import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="競馬予想",
    page_icon="🏇",
    layout="wide",
    initial_sidebar_state="expanded",
)
# タブが画面の幅に入りきらないとき、右側が隠れずに折り返して全部見えるようにする（表示のみ）
try:
    import sys as _sys, pathlib as _pl
    _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent / "hs_ops"))
    from pin_cols import pin as _pin          # 横スクロールの表で馬名の列を左に固定（表示のみ）
except Exception:
    _pin = lambda h: h
st.markdown("""<style>
div[data-baseweb="tab-list"]{flex-wrap:wrap;row-gap:2px;overflow-x:visible}
div[data-baseweb="tab-list"] button[data-baseweb="tab"]{flex:0 0 auto}
div[data-baseweb="tab-highlight"],div[data-baseweb="tab-border"]{display:none}
div[data-baseweb="tab-list"] button[aria-selected="true"]{border-bottom:2px solid #ff4b4b}
</style>""", unsafe_allow_html=True)

# ── パスワード認証 ────────────────────────────────────────────────────────────
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.title("🏇 競馬予想システム")
    pwd = st.text_input("パスワード", type="password", placeholder="パスワードを入力")
    if st.button("ログイン", type="primary"):
        correct = st.secrets.get("password", "")
        if correct and pwd == correct:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("パスワードが違います")
    st.stop()
# ─────────────────────────────────────────────────────────────────────────────

RESULTS_DIR = Path(__file__).parent / "results"

SIGN_ORDER = {"★三連単A+B": 0, "★三連複1軸相手": 1, "★三連複4頭BOX": 1, "★三連複5頭BOX": 2, "": 3}
SIGN_COLOR = {
    "★三連単A+B":   "#c0392b",
    "★三連複1軸相手": "#e67e22",
    "★三連複4頭BOX": "#e67e22",
    "★三連複5頭BOX": "#2980b9",
    "":            "#7f8c8d",
}
SIGN_LABEL = {
    "★三連単A+B":   "🏇 三連単A+B (24点)",
    "★三連複1軸相手": "★ 三連複1軸-相手",
    "★三連複4頭BOX": "三連複4頭BOX (4点)",
    "★三連複5頭BOX": "三連複5頭BOX (10点)",
    "":            "⚠ 見送り",
}


# ── CSV パーサー ──────────────────────────────────────────────────────────────

def parse_csv(path: Path) -> dict:
    """CSV を読んでレース情報を辞書で返す"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        raw = f.read()

    lines = raw.splitlines()
    horse_lines = []
    sign_type = sign_detail = ""
    formb_header = formb_combos = []
    form10_header = form10_combos = []
    form7_header = form7_combos = []
    eval_comments = []
    horse_notes = []
    race_surface_dist = ""
    race_id = ""
    race_track = ""
    section = "horses"

    for line in lines:
        line = line.strip()
        if not line:
            continue
        parts = next(csv.reader([line]))

        if parts[0] == "■買いサイン":
            sign_type   = parts[1] if len(parts) > 1 else ""
            sign_detail = parts[2] if len(parts) > 2 else ""
            section = "sign"
        elif parts[0] == "■レース情報":
            race_surface_dist = parts[1] if len(parts) > 1 else ""
            race_id = parts[2] if len(parts) > 2 else ""
            race_track = parts[3] if len(parts) > 3 else ""
            section = "raceinfo"
        elif parts[0] == "■評価コメント":
            eval_comments = []
            section = "eval"
        elif parts[0] in ("■三連複BOX", "■三連複フォームB"):  # 旧CSV互換
            formb_header = parts[1:]
            formb_combos = []
            section = "formb"
        elif parts[0] == "■三連複10点":
            form10_header = parts[1:]
            form10_combos = []
            section = "form10"
        elif parts[0] == "■三連複7点":
            form7_header = parts[1:]
            form7_combos = []
            section = "form7"
        elif parts[0] == "■強み弱み":
            section = "notes"
        elif section == "notes" and parts[0] == "" and len(parts) >= 5:
            horse_notes.append({"馬番": parts[1], "馬名": parts[2], "強み": parts[3], "弱み": parts[4],
                                "脚質": parts[5] if len(parts) > 5 else ""})
        elif parts[0] == "■三連複1軸-相手":      # 2026-08-02〜の主買い目
            form10_header = parts[1:]
            form10_combos = []
            section = "form10"
        elif parts[0].startswith("■参考:2軸型"):
            form7_header = parts[1:]
            form7_combos = []
            section = "form7"
        elif parts[0].startswith("■") and section in ("eval", "notes"):
            section = "other"          # 未知の見出しの行を評価コメントに混ぜない
        elif section == "horses" and not parts[0].startswith("■"):
            horse_lines.append(line)
        elif section == "eval" and parts[0] == "" and len(parts) > 1 and parts[1].strip():
            eval_comments.append(parts[1].strip())
        elif section == "formb" and parts[0] == "" and len(parts) > 1 and parts[1].strip():
            formb_combos.append(parts[1].strip())
        elif section == "form10" and parts[0] == "" and len(parts) > 1 and parts[1].strip():
            form10_combos.append(parts[1].strip())
        elif section == "form7" and parts[0] == "" and len(parts) > 1 and parts[1].strip():
            form7_combos.append(parts[1].strip())

    df = pd.read_csv(io.StringIO("\n".join(horse_lines))) if horse_lines else pd.DataFrame()

    return {
        "df": df,
        "sign_type": sign_type,
        "sign_detail": sign_detail,
        "eval_comments": eval_comments,
        "horse_notes": horse_notes,
        "race_surface_dist": race_surface_dist,
        "race_id": race_id,
        "race_track": race_track,
        "formb_header": formb_header,
        "formb_combos": formb_combos,
        "form10_header": form10_header,
        "form10_combos": form10_combos,
        "form7_header": form7_header,
        "form7_combos": form7_combos,
    }


# ── ファイル一覧取得 ──────────────────────────────────────────────────────────

@st.cache_data(ttl=60)
def load_race_index() -> list[dict]:
    races = []
    for p in sorted(RESULTS_DIR.glob("*/*/score_*.csv"), reverse=True):
        fname = p.stem  # score_2026613_函館_11R_函館スプリントS_★三連複5頭BOX
        date_dir = p.parent.parent.name   # 2026-06-13
        venue    = p.parent.name          # 函館

        # ★タグ抽出
        sign_tag = ""
        if "★" in fname:
            sign_tag = "★" + fname.split("★", 1)[1]

        # Rナンバー・馬場・レース名（新形式: _9R_芝1600m_日野特別 / 旧形式: _9R_日野特別）
        m_new = re.search(r'_(\d+)R_(芝\d+m|ダート\d+m|障害\d+m)_(.+?)(?:_★|$)', fname)
        m_old = re.search(r'_(\d+)R_(.+?)(?:_★|$)', fname)
        if m_new:
            race_num       = int(m_new.group(1))
            surface_dist   = m_new.group(2)
            race_name      = m_new.group(3).replace("_", " ")
        elif m_old:
            race_num       = int(m_old.group(1))
            surface_dist   = ""
            race_name      = m_old.group(2).replace("_", " ")
        else:
            race_num, surface_dist, race_name = 0, "", fname

        races.append({
            "date":          date_dir,
            "venue":         venue,
            "race_num":      race_num,
            "race_name":     race_name,
            "surface_dist":  surface_dist,
            "sign_tag":      sign_tag,
            "path":          p,
            "label":         f"{venue} {race_num}R {race_name}",
        })

    races.sort(key=lambda r: (
        r["date"],
        r["venue"],
        SIGN_ORDER.get(r["sign_tag"], 3),
        r["race_num"],
    ), reverse=True)
    return races


# ── サイドバー ────────────────────────────────────────────────────────────────

st.sidebar.title("🏇 競馬予想")

all_races = load_race_index()
if not all_races:
    st.warning("results/ にCSVが見つかりません。weekend_predict.py を実行してください。")
    st.stop()

dates = sorted({r["date"] for r in all_races}, reverse=True)
sel_date = st.sidebar.selectbox("📅 日付", dates)

day_races = [r for r in all_races if r["date"] == sel_date]

venues = sorted({r["venue"] for r in day_races})
sel_venues = st.sidebar.multiselect("🏟 会場", venues, default=venues)

# H7・SPL のメイン予想（hs_ops/hs_predict.py が results/<日付>/hs/races.json に書く・2026-12-20〜）
try:
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).parent / "hs_ops"))
    if str(Path(__file__).parent) not in _sys.path:
        _sys.path.insert(0, str(Path(__file__).parent))
    import hs_view
except Exception:
    hs_view = None


@st.cache_data(ttl=60)
def load_hs(d: str):
    f = RESULTS_DIR / d / "hs" / "races.json"
    if not f.exists():
        return None
    try:
        js = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return None
    return {"meta": js["meta"], "races": {(r["場"], int(r["R"])): r for r in js["races"]}}


hs_day = load_hs(sel_date) if hs_view else None

# 買い目カードと H7・SPL の2つの順位表（表示だけ・2026-12-31〜）。重賞専用（14頭以上）の選び方は hs_ops/graded.py
try:
    import race_top
except Exception:
    race_top = None

# SIM1（展開予測・評価 S/A/B）。hs_ops/sim1_predict.py が results/<日付>/sim1/races.json に書く（2026-12-27〜）。無ければ従来どおり
try:
    import sim1_view
except Exception:
    sim1_view = None


@st.cache_data(ttl=60)
def load_sim1(d: str):
    f = RESULTS_DIR / d / "sim1" / "races.json"
    if not f.exists():
        return None
    try:
        js = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return None
    return {"raw": js, "races": {(r["場"], int(r["R"])): r for r in js["races"]}}


s1_day = load_sim1(sel_date) if sim1_view else None

# SIM2（第18次: SIM1-V3・SIM2-M5・M6・伏兵・参考買い目）。hs_ops/sim2_predict.py が results/<日付>/sim2/races.json に書く（2026-12-27〜）
try:
    import sim2_view
except Exception:
    sim2_view = None


@st.cache_data(ttl=60)
def load_sim2(d: str):
    return sim2_view.load(d) if sim2_view else None


s2_day = load_sim2(sel_date)


def _s1_of(r):
    return (s1_day or {}).get("races", {}).get((r["venue"], r["race_num"])) if s1_day else None


def _hs_of(r):
    return (hs_day or {}).get("races", {}).get((r["venue"], r["race_num"])) if hs_day else None


if hs_day:
    sign_options = (["評価S のみ"] if s1_day else []) + ["HS-A 対象のみ", "全レース", "案G の買いサインのみ（比較用）"]
else:
    sign_options = ["買いサインのみ", "全レース"]
sel_filter = st.sidebar.radio("フィルタ", sign_options, index=1 if s1_day else 0)


def _keep(r):
    if sel_filter == "全レース":
        return True
    if sel_filter == "評価S のみ":
        return (_s1_of(r) or {}).get("評価") == "S"
    if sel_filter == "HS-A 対象のみ":
        return bool((_hs_of(r) or {}).get("HS_A"))
    return bool(r["sign_tag"])


filtered = [r for r in day_races if r["venue"] in sel_venues and _keep(r)]

if not filtered:
    st.info("該当レースなし")
    st.stop()

st.sidebar.markdown("---")
st.sidebar.markdown(f"**{len(filtered)} レース**")

def _label(r):
    h = _hs_of(r)
    if h:
        tag = "🎯HS-A＋◎B" if h.get("HS_B") else ("🎯HS-A" if h.get("HS_A") else ("🏆重賞専用" if (race_top and race_top.GR.is_target(h)) else "見送り"))
        g = (_s1_of(r) or {}).get("評価")
        return f"{('[' + g + '] ') if g else ''}{tag}  {r['label']}"
    return f"{SIGN_LABEL.get(r['sign_tag'], r['sign_tag'] or '⚠')}  {r['label']}"


labels = [_label(r) for r in filtered]
sel_idx = st.sidebar.radio("レース選択", range(len(filtered)), format_func=lambda i: labels[i])

race = filtered[sel_idx]


# ── メイン画面 ────────────────────────────────────────────────────────────────

if s1_day:
    with st.expander(f"📋 {sel_date} の一覧（評価 S/A/B・H7 の軸・SPL 1位・SIM1 1位・ペース・波乱度）", expanded=False):
        st.html(_pin(sim1_view.render_day(s1_day["raw"])))

data = parse_csv(race["path"])
df   = data["df"]

sign_tag    = race["sign_tag"]
sign_color  = SIGN_COLOR.get(sign_tag, "#e67e22" if sign_tag else "#7f8c8d")
sign_label  = SIGN_LABEL.get(sign_tag, sign_tag or "⚠ 見送り")
sign_detail = data["sign_detail"]

# 馬場・距離（ファイル名優先、なければCSV内■レース情報から）
surface_dist = race.get("surface_dist") or data.get("race_surface_dist", "")
if surface_dist.startswith("ダート"):
    surface_bg = "#a0785a"
elif surface_dist.startswith("障害"):
    surface_bg = "#7f8c8d"
else:
    surface_bg = "#27ae60"
surface_badge = (
    f"<span style='background:{surface_bg};color:white;padding:2px 8px;"
    f"border-radius:4px;font-size:0.8em;margin-left:8px'>{surface_dist}</span>"
    if surface_dist else ""
)

# タイトル
st.markdown(
    f"<h2 style='margin-bottom:4px'>{race['venue']} {race['race_num']}R　{race['race_name']}{surface_badge}</h2>",
    unsafe_allow_html=True,
)

_hs_race = _hs_of(race)
if _hs_race:
    _s1_race = _s1_of(race)
    _s2_race = (s2_day or {}).get("races", {}).get((race["venue"], race["race_num"])) if s2_day else None
    if _s1_race:
        _tabs = st.tabs(["🎯 H7・SPL の予想（メイン）", f"🧭 展開・評価 {_s1_race.get('評価', '')}（SIM1）"]
                        + (["🔬 全モデル比較・伏兵"] if _s2_race else []) + ["案G の予想（比較用）"])
        tab_main, tab_s1, tab_g0 = _tabs[0], _tabs[1], _tabs[-1]
        if _s2_race:
            with _tabs[2]:
                try:
                    sim2_view.draw(st, _s2_race, s2_day["meta"])
                except Exception as _e:
                    st.warning(f"SIM2 の表示に失敗（{type(_e).__name__}）。H7・SPL の予想はメインのタブにあります。")
        with tab_s1:
            # 消去候補（表示だけの絞り込み。順位・確率・正式な買い目は変えない・初期値はすべて未選択）
            _rid = _s1_race["race_id"]
            try:
                _J = sim1_view.load_elim(sel_date, _s1_race) if _s1_race.get("状態") == "ok" else None
            except Exception:
                _J = None
            _X = sim1_view.load_tens(sel_date, _rid) if _J else None   # SPL の着順確率（2026-12-27 以降の記録だけ）
            _hide, _drop, _keep, _ax, _ax2 = set(), [], [], _s1_race.get("H7軸"), None
            if _J:
                _hrs = sorted(_s1_race.get("horses") or [], key=lambda h: h["H7順位"])
                _nm = {int(h["馬番"]): f'{h["馬番"]} {h["馬名"]}' for h in _hrs}
                _keys = [f"elh_{_rid}_{c}" for c in sim1_view.EL.HIDE_KEYS] + [f"eld_{_rid}", f"elk_{_rid}", f"ela_{_rid}", f"elb_{_rid}"]
                st.markdown("**消去候補の絞り込み（表示だけ・再計算しない）**")
                if st.button("すべての絞り込みを解除", key=f"elr_{_rid}"):
                    for _k in _keys:
                        st.session_state.pop(_k, None)
                _cc = st.columns(4)
                for _i, _c in enumerate(sim1_view.EL.HIDE_KEYS):
                    if _cc[_i].checkbox(f"{sim1_view.EL.LABEL[_c]}を非表示", value=False, key=f"elh_{_rid}_{_c}"):
                        _hide.add(_c)
                _c1, _c2 = st.columns(2)
                _drop = _c1.multiselect("個別に外す馬", list(_nm), format_func=_nm.get, key=f"eld_{_rid}")
                _hid = [n for n in _nm if _J[n]["判定"] in _hide and n not in _drop]
                _keep = _c2.multiselect("区分で外れた馬を個別に残す（復活）", _hid, format_func=_nm.get, key=f"elk_{_rid}")
                st.caption("優先順位: 個別に外す ＞ 個別に残す ＞ 区分の非表示。")
                _a1, _a2 = st.columns(2)
                _axo = [None] + list(_nm)
                _d2 = (_s1_race.get("H7順") or [None, None])[1] if len(_hrs) > 1 else None
                _ax = _a1.selectbox("個人検討の軸（初期値 H7 の軸）", _axo, index=_axo.index(_s1_race.get("H7軸")) if _s1_race.get("H7軸") in _axo else 0,
                                    format_func=lambda n: "（なし）" if n is None else _nm[n], key=f"ela_{_rid}")
                _ax2 = _a2.selectbox("2頭目（2軸・1着2着固定用・初期値 H7 2位）", _axo, index=_axo.index(_d2) if _d2 in _axo else 0,
                                     format_func=lambda n: "（なし）" if n is None else _nm[n], key=f"elb_{_rid}")
                st.caption("軸の変更は個人検討用のシミュレーションで、本番の固定予想・記録には入れない。")
            st.html(_pin(sim1_view.render_race(_s1_race, J=_J, hide=_hide, hsr=_hs_race, meta=s1_day["raw"].get("meta"), tens=_X,
                                          drop=_drop, keep=_keep, ax=_ax, ax2=_ax2)))
            st.caption(f"SIM1 作成 {s1_day['raw']['meta'].get('作成時刻', '')}・{s1_day['raw']['meta'].get('モデル版', '')}"
                       + (f"・{s1_day['raw']['meta'].get('注')}" if s1_day['raw']['meta'].get('注') else ""))
    else:
        tab_main, tab_g0 = st.tabs(["🎯 H7・SPL の予想（メイン）", "案G の予想（比較用）"])
    with tab_main:
        # 本番CSVの表示専用の情報（馬場・ペース想定・馬場傾向・強み弱み・案G の注記）を H7 の画面にも出す
        _ec = data.get("eval_comments", [])
        _pace = [c for c in _ec if c.lstrip("　 ").startswith(("【ペース想定】", "前に行きそう:", "後方から:"))]
        _g0n = [c for c in _ec if c not in _pace and not c.startswith(("案D", "【案D", "案G", "【案G"))]
        _bias_line = ""
        try:
            _bj = json.loads((RESULTS_DIR / race["date"] / "track_bias.json").read_text(encoding="utf-8"))
            _sf = "ダ" if surface_dist.startswith("ダート") else ("芝" if surface_dist.startswith("芝") else "")
            _keys = list((_bj.get("summary") or {}).keys())
            if f"{race['venue']}{_sf}" in _keys:
                _bias_line = f"{(_bj.get('lines') or [])[_keys.index(race['venue'] + _sf)]}（{_bj.get('updated', '')}時点）"
        except Exception:
            pass
        _extra = {"馬場": data.get("race_track", ""), "ペース": _pace, "馬場傾向": _bias_line, "案G注記": _g0n,
                  "強み弱み": {str(x["馬番"]): x for x in data.get("horse_notes", [])}}
        if race_top:
            try:
                _s1r = _s1_of(race)
                try:
                    _Jt = sim1_view.load_elim(sel_date, _s1r) if (_s1r and sim1_view and _s1r.get("状態") == "ok") else None
                except Exception:
                    _Jt = None
                try:
                    _d20 = race_top.load_dark20(sel_date, _hs_race["race_id"])
                except Exception:
                    _d20 = None
                st.html(race_top.render(_hs_race, _s1r, _Jt, _d20))
                st.markdown("#### 詳細（従来の表示）")
            except Exception as _e:
                st.warning(f"買い目カードの表示に失敗（{type(_e).__name__}）。下の詳細はそのまま見られます。")
        st.html(_pin(hs_view.render_race(_hs_race, hs_day["meta"], _extra)))
        try:
            _sum = json.loads((RESULTS_DIR / "hs_summary.json").read_text(encoding="utf-8"))
        except Exception:
            _sum = None
        if _sum and _sum.get("方式"):
            st.html(_pin(hs_view.render_summary(_sum)))
        st.caption(f"記録時刻 {hs_day['meta'].get('記録時刻', '')}・{hs_day['meta'].get('モデル版', '')}")
    _g0_ctx = tab_g0
else:
    import contextlib
    _g0_ctx = contextlib.nullcontext()

with _g0_ctx:
    st.markdown(
        f"<span style='background:{sign_color};color:white;padding:4px 12px;"
        f"border-radius:6px;font-weight:bold'>{sign_label}</span>"
        f"&nbsp;&nbsp;<span style='color:#555;font-size:0.9em'>{sign_detail}</span>",
        unsafe_allow_html=True,
    )
    st.markdown("")

    # 当日の馬場傾向（track_bias.py が results/<日付>/track_bias.json に書く・表示のみ）
    _bias_file = RESULTS_DIR / race["date"] / "track_bias.json"
    if _bias_file.exists():
        try:
            _bias = json.loads(_bias_file.read_text(encoding="utf-8"))
        except Exception:
            _bias = {}
        _surf = "ダ" if surface_dist.startswith("ダート") else ("芝" if surface_dist.startswith("芝") else "")
        _mine = (_bias.get("summary") or {}).get(f"{race['venue']}{_surf}")
        _idx = list((_bias.get("summary") or {}).keys())
        _lines = _bias.get("lines") or []
        if _mine:
            _line = _lines[_idx.index(f"{race['venue']}{_surf}")]
            st.warning(f"**本日の馬場傾向**（{_bias.get('updated', '')}時点）　{_line}\n\n"
                       "※当日の確定レースの3着内馬が4角でどこにいたか。順位づけには使っていません。", icon="🏟")
        if _lines:
            with st.expander("本日の馬場傾向（全場）"):
                for _l in _lines:
                    st.text(_l)

    # 馬スコア表
    if not df.empty:
        # 案D導入後のCSV（総合点列あり）: 順位の根拠は「総合点」。従来の合計スコアは「旧スコア(参考)」として表示
        if "総合点" in df.columns:
            df = df.rename(columns={"合計スコア": "旧スコア(参考)"})
        show_cols = [c for c in ["順位", "馬番", "馬名", "総合点", "能力指数", "合計スコア", "旧スコア(参考)", "旧順位",
                                 "単勝オッズ", "人気", "調教コメント"] if c in df.columns]
        notes = {str(x["馬番"]): x for x in data.get("horse_notes", [])}
        if notes:
            # 強み・弱みがあるCSV: 調教コメントの右に「強み」「弱み」列を置き、セル内で折り返す表にする
            import html as _html

            def _bullets(text: str, color: str) -> str:
                items = [t.strip() for t in str(text).split("／") if t.strip() and t.strip() != "—"]
                if not items:
                    return "<span style='color:#999'>—</span>"
                return "".join(f"<div style='color:{color};margin:1px 0'>・{_html.escape(t)}</div>" for t in items)

            def _v(r, c):
                v = r.get(c, "")
                return "" if str(v) == "nan" else _html.escape(str(v))

            # 横幅を抑えるため列を整理: 旧スコア・旧順位は総合点の下に小さく、単勝と人気は1列に
            cols = [("順位", "5%"), ("馬番", "5%"), ("馬名", "15%"), ("総合点", "8%"), ("能力", "6%"),
                    ("単勝", "7%"), ("調教", "8%"), ("強み", "25%"), ("弱み", "21%")]
            head = "".join(f"<th style='padding:6px 6px;text-align:left;width:{w};white-space:nowrap;border-bottom:2px solid #ccc'>{c}</th>" for c, w in cols)
            body = []
            for i, (_, r) in enumerate(df.iterrows()):
                x = notes.get(str(r.get("馬番")), {})
                score = _v(r, "総合点") or _v(r, "合計スコア")
                sub = ""
                if "旧順位" in df.columns:
                    sub = f"<div style='color:#999;font-size:0.8em;font-weight:normal'>旧{_v(r, '旧順位')}位 ({_v(r, '旧スコア(参考)')})</div>"
                td = "padding:6px 6px;vertical-align:top"
                cells = (f"<td style='{td}'>{_v(r, '順位')}</td><td style='{td}'>{_v(r, '馬番')}</td>"
                         f"<td style='{td};font-weight:bold'>{_v(r, '馬名')}"
                         f"<div style='color:#555;font-size:0.8em;font-weight:normal'>{_html.escape(x.get('脚質', ''))}</div></td>"
                         f"<td style='{td};font-weight:bold'>{score}{sub}</td>"
                         f"<td style='{td}'>{_v(r, '能力指数')}</td>"
                         f"<td style='{td}'>{_v(r, '単勝オッズ')}<div style='color:#666;font-size:0.85em'>{_v(r, '人気')}</div></td>"
                         f"<td style='{td}'>{_v(r, '調教コメント')}</td>"
                         f"<td style='{td}'>{_bullets(x.get('強み', ''), '#1a7f37')}</td>"
                         f"<td style='{td}'>{_bullets(x.get('弱み', ''), '#b3261e')}</td>")
                bg = "#ffffff" if i % 2 == 0 else "#f7f7f7"
                body.append(f"<tr style='background:{bg};border-bottom:1px solid #e5e5e5'>{cells}</tr>")
            st.markdown(
                "<table style='border-collapse:collapse;width:100%;table-layout:fixed;font-size:0.86em;color:#222;line-height:1.45'>"
                f"<thead><tr style='background:#eef1f4'>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>",
                unsafe_allow_html=True,
            )
        else:
            st.dataframe(
                df[show_cols].set_index("順位"),
                use_container_width=True,
                column_config={"馬名": st.column_config.Column("馬名", pinned=True)} if "馬名" in show_cols else None,
                height=min(50 + len(df) * 38, 520),
            )

    # ペース想定（【ペース想定】行と、前に行きそう/後方からの行）は目立つ位置に分けて出す
    _pace_lines = [c for c in data["eval_comments"]
                   if c.startswith(("【ペース想定】", "前に行きそう:", "後方から:"))]
    data["eval_comments"] = [c for c in data["eval_comments"] if c not in _pace_lines]
    if _pace_lines:
        st.info("\n\n".join(_pace_lines), icon="🏁")

    # 軸の参考（axis_hint.py・1番人気が予想2〜3位のとき）
    _axis_lines = [c for c in data["eval_comments"] if c.startswith(("【軸の参考】", "軸を替えるなら:"))]
    data["eval_comments"] = [c for c in data["eval_comments"] if c not in _axis_lines]
    if _axis_lines:
        st.info("\n\n".join(_axis_lines), icon="🔄")

    # 1番人気を案Gが低く見たときの参考買い目（fav_lowrank_hint.py・1番人気が案G6位以下のとき）
    _fav_lines = [c for c in data["eval_comments"] if c.startswith(("【1番人気の参考】", "1・2位から流すなら:"))]
    data["eval_comments"] = [c for c in data["eval_comments"] if c not in _fav_lines]
    if _fav_lines:
        st.info("\n\n".join(_fav_lines), icon="💡")

    # 評価コメント（案D/案Gの明細行は出走表と重複するので畳む）
    _plan_d_lines = [c for c in data["eval_comments"] if c.startswith(("案D", "【案D", "案G", "【案G"))]
    data["eval_comments"] = [c for c in data["eval_comments"] if c not in _plan_d_lines]
    if _plan_d_lines:
        with st.expander("順位の明細（総合点の内訳）"):
            for c in _plan_d_lines:
                st.text(c)
    if data["eval_comments"]:
        box_color = sign_color
        comment_html = "".join(f"<li>{c}</li>" for c in data["eval_comments"])
        st.markdown(
            f"<div style='background:{box_color}18;border-left:4px solid {box_color};"
            f"padding:10px 14px;border-radius:4px;margin:8px 0'>"
            f"<ul style='margin:0;padding-left:18px;color:#333'>{comment_html}</ul></div>",
            unsafe_allow_html=True,
        )

    # 買い目（想定オッズは bet_odds.py が予想時に書き出した results/.../odds_{race_id}.json）
    _odds_file = race["path"].parent / f"odds_{data.get('race_id', '')}.json"
    try:
        odds_info = json.loads(_odds_file.read_text(encoding="utf-8")) if data.get("race_id") else None
    except Exception:
        odds_info = None


    def _fmt(v):
        return f"{v:.1f}倍" if isinstance(v, (int, float)) else "—"


    def _odds_block(title, block, fallback_combos=None):
        """買い目と、各組み合わせの倍率・想定倍率の範囲を表示"""
        st.markdown(f"**{title}**")
        if block and block.get("組み合わせ"):
            lo, hi, n = block.get("最低"), block.get("最高"), block.get("点数", 0)
            st.markdown(
                f"<div style='background:#fff4e0;border-radius:4px;padding:4px 8px;margin:2px 0 6px'>"
                f"想定倍率 <b>{_fmt(lo)} 〜 {_fmt(hi)}</b>（{n}点）"
                + (f"<br><span style='color:#c0392b;font-size:0.85em'>当たっても元が取れない（{n}倍未満）: {block.get('トリガミ', 0)}点</span>"
                   if block.get("トリガミ") else "")
                + "</div>",
                unsafe_allow_html=True,
            )
            rows = sorted(block["組み合わせ"], key=lambda r: (r["倍率"] is None, r["倍率"] or 0))
            st.text("\n".join(f"{r['組']:<9}{_fmt(r['倍率']):>8}" for r in rows))
        elif fallback_combos:
            st.caption("オッズ未記録")
            chunks = [fallback_combos[i:i+6] for i in range(0, len(fallback_combos), 6)]
            for chunk in chunks:
                st.text("  ".join(chunk))


    if odds_info and odds_info.get("取得時刻"):
        st.caption(f"倍率は {odds_info['取得時刻'][5:16].replace('-', '/')} 時点（予想時）のオッズ。発走までに変わります。")

    col1, col2, col3 = st.columns(3)

    with col1:
        if data["form10_combos"]:
            h = data["form10_header"]
            _odds_block("■ 三連複（1軸-相手）", (odds_info or {}).get("三連複1軸"), data["form10_combos"])
            if h:
                st.caption("  ".join(h))
        elif data["formb_combos"]:      # 旧CSV
            st.markdown("**■ 三連複BOX**")
            if data["formb_header"]:
                st.caption("  ".join(data["formb_header"]))
            chunks = [data["formb_combos"][i:i+6] for i in range(0, len(data["formb_combos"]), 6)]
            for chunk in chunks:
                st.text("  ".join(chunk))

    with col2:
        # 馬連は買いサインの有無に関係なく常に出す（予想1〜5位のBOX・10点）
        box = (odds_info or {}).get("馬連5頭BOX")
        fallback = []
        if not box and not df.empty and "馬番" in df.columns:
            top5 = [int(x) for x in df["馬番"].head(5)]
            fallback = [f"{min(a, b)}-{max(a, b)}" for i, a in enumerate(top5) for b in top5[i + 1:]]
        if box or fallback:
            _odds_block("■ 馬連5頭BOX（予想1〜5位）", box, fallback)
            if odds_info and odds_info.get("馬連1-2") is not None:
                st.caption(f"参考: 馬連1-2（予想1位×2位）{_fmt(odds_info['馬連1-2'])}")
        # 1番人気が案G6位以下のときだけ: 参考の馬連1・2位から流し
        _fav_bet = next((c for c in _fav_lines if c.startswith("1・2位から流すなら:")), "")
        if _fav_bet:
            import fav_lowrank_hint
            _fb = [f"{a}-{b}" for a, b in fav_lowrank_hint.parse_bet(_fav_bet)]
            _odds_block("💡 参考: 馬連1・2位から流し", (odds_info or {}).get("馬連1・2位流し"), _fb)

    with col3:
        if data["form7_combos"]:
            h = data["form7_header"]
            st.markdown(f"**■ 参考:2軸型**")
            if h:
                st.caption("  ".join(h))
            chunks = [data["form7_combos"][i:i+6] for i in range(0, len(data["form7_combos"]), 6)]
            for chunk in chunks:
                st.text("  ".join(chunk))

    # 加点・減点詳細（展開式）
    if not df.empty and "加点内訳" in df.columns:
        with st.expander("加点・減点詳細"):
            detail_cols = [c for c in ["馬番", "馬名", "合計スコア", "旧スコア(参考)", "加点内訳", "減点内訳"] if c in df.columns]
            st.dataframe(df[detail_cols].set_index("馬番"), use_container_width=True,
                         column_config={"馬名": st.column_config.Column("馬名", pinned=True)} if "馬名" in detail_cols else None)

    # ── HTML レースレポート ────────────────────────────────────────────────────────
    report_dir   = RESULTS_DIR / race["date"] / race["venue"]
    report_files = sorted(report_dir.glob(f"report_{race['race_num']}R_*.html"))
    if report_files:
        st.markdown("---")
        with st.expander("📊 詳細レースレポート（採点・調教・展開分析・バックテスト収支）", expanded=False):
            html_content = report_files[0].read_text(encoding="utf-8")
            components.html(html_content, height=1600, scrolling=True)
