"""第18次: SIM2 の画面（app.py の「🔬 全モデル比較・伏兵」タブ）。results/{日付}/sim2/races.json を読むだけ（計算しない）。
画面1 レース概要 / 画面2 全馬モデル比較 / 画面3 展開シミュレーション / 画面4 調教・状態 / 画面5 注目馬（＋研究用の買い目）
"""
import json
from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parent.parent


def load(d):
    f = BASE / "results" / d / "sim2" / "races.json"
    if not f.exists(): return None
    try: J = json.loads(f.read_text(encoding="utf-8"))
    except Exception: return None
    return dict(meta=J["meta"], races={(r.get("場"), int(r.get("R") or 0)): r for r in J["races"]})


def _v(x, unit="", nd=None):
    if x is None or (isinstance(x, float) and x != x): return "不明"
    if nd is not None and isinstance(x, (int, float)): return f"{x:.{nd}f}{unit}"
    return f"{x}{unit}"


def overview(r):
    c = r.get("コース") or {}; b = r.get("当日の馬場") or {}; p = r.get("ペース_V3") or {}; f = r.get("隊列_V3") or {}
    cu = b.get("クッション値") or {}; mo = b.get("含水率") or {}; s = "芝" if r.get("芝ダ") == "芝" else "ダ"
    rows = [("競馬場", r.get("場")), ("レース", f"{r.get('R')}R {r.get('レース名')}"), ("クラス", r.get("クラス")), ("距離", f"{r.get('芝ダ')}{r.get('距離')}m"),
            ("頭数", r.get("頭数")), ("内回り・外回り", f"{c.get('内外', '不明')}（{c.get('内外の根拠', '')}）"), ("使用コース", c.get("使用コース")),
            ("コース経路", c.get("経路") or "—"), ("最終直線", _v(c.get("最終直線m"), "m")), ("高低差", _v(c.get("高低差m"), "m")),
            ("坂", c.get("坂の記述") or "公式の数値なし（コース紹介の文章は出典を参照）"),
            ("最初のコーナーまで", f"{c.get('最初のコーナーまで')}（{c.get('最初のコーナーまでの種類')}）" if c.get("最初のコーナーまで") else c.get("最初のコーナーまでの種類", "不明")),
            ("コーナー数", "公式の数値なし"), ("馬場状態", r.get("馬場") or "不明"),
            ("クッション値", f"{cu.get('値')}（{cu.get('測定')}測定）" if cu else "取得なし"),
            ("含水率", f"ゴール前 {mo.get(s + '_ゴール前')}%・4角 {mo.get(s + '_4角')}%（{mo.get('測定')}測定）" if mo else "取得なし"),
            ("当日の馬場傾向", ((r.get("当日の馬場傾向") or {}).get("内容") or "確定レースなし／未集計")),
            ("予測ペース（V3）", f"スロー {p.get('スロー')}%・平均 {p.get('平均')}%・ハイ {p.get('ハイ')}%"),
            ("逃げ候補（V3）", "・".join(map(str, f.get("逃げ候補") or [])) or "—"), ("単騎逃げ候補（V3）", "・".join(map(str, f.get("単騎逃げ候補") or [])) or "なし"),
            ("出典", c.get("出典") or "—"), ("コース表記の取得元", c.get("表記の取得元", "—"))]
    try:                                                       # 第18.5次: コースの形（表示のみ・確度つき）。失敗しても概要は出す
        import course_display as CD
        cr = CD.rows(r.get("場"), r.get("芝ダ"), r.get("距離"), c.get("内外"), skip=("最終直線", "高低差", "使用コース（A〜D）"))
    except Exception:
        cr = []
    if cr:
        drop = {"坂", "最初のコーナーまで", "コーナー数"}
        rows = [x for x in rows if x[0] not in drop] + [("―― コースの形（表示のみ・予想の計算には使っていない）", "【】の中は確度。V は JRA-VAN の解説で公式ではない。E は未確認（0 や「なし」の意味ではない）")] + cr
    return pd.DataFrame([(k, "不明" if v is None else str(v)) for k, v in rows], columns=["項目", "内容"])


def compare(r):
    cols = ["馬番", "馬名", "騎手", "人気", "オッズ", "H7順位", "H7軸点", "H7相手点", "SPL勝率", "SPL連対率", "SPL3着内率", "SPL勝率順位", "SPL連対率順位", "SPL3着内率順位",
            "V0順位", "V3順位", "M5順位", "M6順位", "V3からM5", "M5からM6", "T1順位", "U1順位", "消去"]
    D = pd.DataFrame(r["horses"])[cols].copy()
    for c in ("SPL勝率", "SPL連対率", "SPL3着内率"): D[c] = (D[c] * 100).round(1)
    D["注意事項"] = ["／".join((h.get("伏兵") and ["伏兵"] or []) + (h.get("危険な人気馬") and ["危険な人気馬"] or []) + (h.get("見落とし注意") and ["見落とし注意"] or [])) for h in r["horses"]]
    if D.T1順位.isna().all(): D = D.drop(columns=["T1順位", "U1順位"])
    return D.rename(columns={"SPL勝率": "SPL勝率%", "SPL連対率": "SPL連対率%", "SPL3着内率": "SPL3着内率%", "V0順位": "SIM1-V0順位", "V3順位": "SIM1-V3順位",
                             "M5順位": "SIM2-M5順位", "M6順位": "SIM2-M6順位", "V3からM5": "V3→M5の変化", "M5からM6": "M5→M6の変化"})


def tenkai(r):
    n = r["頭数"]
    def zone(k):
        return "前（逃げ・先行）" if k <= max(2, round(n * 0.25)) else "中団" if k <= round(n * 0.6) else "後方"
    D = pd.DataFrame([dict(馬番=h["馬番"], 馬名=h["馬名"], 位置=zone(h["V3予想4角"]), 予想4角=h["V3予想4角"], 残り600m予測位置=h["V3予想600m"],
                           残り600m差秒=h["V3_600m差秒"], 予測上がり順位_V3=h["V3上がり順位"], 上がり平均比秒_V3=h["V3上がり秒"],
                           消耗補正秒_M5=h["消耗補正秒"], 調教補正秒_M6=h["調教補正秒"], スロー=h["V3_スロー順位"], 平均=h["V3_平均順位"], ハイ=h["V3_ハイ順位"],
                           統合_V3=h["V3順位"], M5=h["M5順位"], M6=h["M6順位"], 最良=h["V3最良"], 最悪=h["V3最悪"]) for h in r["horses"]])
    return D.sort_values("予想4角")


def chokyo(r):
    rows = []
    for h in r["horses"]:
        good, bad = [], []
        if h.get("netkeiba調教評価") == "A": good.append("netkeiba A")
        if h.get("短評分類") in ("上昇", "好調"): good.append(f"短評が{h['短評分類']}の分類")
        if h.get("うましる評価") in ("S", "A"): good.append(f"うましる {h['うましる評価']}")
        if h.get("短評分類") == "不安": bad.append("短評が不安の分類")
        if h.get("netkeiba調教評価") in ("C", "D"): bad.append(f"netkeiba {h['netkeiba調教評価']}")
        lack = [] if h.get("netkeiba調教評価") else ["netkeiba 評価なし（不調とはみなさない）"]
        rows.append(dict(馬番=h["馬番"], 馬名=h["馬名"], netkeiba評価=h.get("netkeiba調教評価") or "—", 短評=h.get("調教短評") or "—", 短評の分類=h.get("短評分類") or "—",
                         前回の分類=h.get("前回の短評分類") or "—", うましる=h.get("うましる評価") or "—", 最終4F=h.get("最終4F"), 最終1F=h.get("最終1F"), 一週前4F=h.get("一週前4F"),
                         前走最終4F=h.get("前走最終4F"), 脚色=h.get("脚色") or "—", 好材料="・".join(good) or "—", 心配材料="・".join(bad) or "—",
                         初条件など="／".join(h.get("条件の注意") or []) or "—", データ不足="・".join(lack) or "—"))
    return pd.DataFrame(rows)


def chumoku(r):
    a = r.get("注目") or {}; out = []
    hs = sorted(r["horses"], key=lambda h: h["H7順位"])
    out.append(("軸候補", [f"{hs[0]['馬番']} {hs[0]['馬名']}（H7 1位・SPL 勝率{hs[0].get('SPL勝率順位')}位・V3 {hs[0]['V3順位']}位・M6 {hs[0]['M6順位']}位）"]))
    out.append(("相手本線（H7 2〜5位）", [f"{h['馬番']} {h['馬名']}（H7 {h['H7順位']}位・V3 {h['V3順位']}・M6 {h['M6順位']}）" for h in hs[1:5]]))
    lab = dict(伏兵="伏兵候補", 危険な人気馬="危険な人気馬", 見落とし注意="見落とし注意・変わり身注意", 消耗で評価が落ちた馬="消耗で評価が落ちた馬（V3→M5で3位以上低下）",
               調教で順位が上がった馬="調教評価で順位が上がった馬（M5→M6で3位以上上昇）")
    both = {x["馬番"] for x in a.get("伏兵", [])} & {x["馬番"] for x in a.get("危険な人気馬", [])}
    for k, nm in lab.items():
        out.append((nm, [f"{x['馬番']} {x['馬名']}: {' ／ '.join(x['理由'])}" + ("（※伏兵と危険な人気馬の両方の条件に当てはまる＝モデルの間で評価が割れている）" if x["馬番"] in both and k in ("伏兵", "危険な人気馬") else "")
                         for x in a.get(k, [])] or ["該当なし"]))
    front = [f"{h['馬番']} {h['馬名']}（全ペースで V3 {h['V3最悪']}位以内）" for h in hs if h["V3最悪"] <= 3]
    out.append(("展開有利馬（V3 の全ペースで3位以内）", front or ["該当なし"]))
    for key, nm in (("A：", "A：消去有力"), ("B：", "B：消去検討"), ("展開注意", "展開注意：展開不利"), ("上がり注意", "上がり注意：末脚予測の不確実性"),
                    ("判断保留", "判断保留：個別確認"), ("判定不能", "判定不能：データ不足")):
        xs = [f"{h['馬番']} {h['馬名']}" for h in hs if key in (h.get("消去") or "")]
        out.append((f"{nm}（既存の消去判定・変更していない）", xs or ["該当なし"]))
    isA = lambda h: "A：" in (h.get("消去") or ""); isB = lambda h: "B：" in (h.get("消去") or ""); isT = lambda h: "展開注意" in (h.get("消去") or "")
    restA = [h["馬番"] for h in hs if not isA(h)]; restAB = [h["馬番"] for h in hs if not (isA(h) or isB(h))]
    restABT = [h["馬番"] for h in hs if not (isA(h) or isB(h) or isT(h))]
    out.append(("消去候補を外した場合の残り（表示だけ・正式な買い目は変えない）", [
        f"A だけ外す: 残り {len(restA)}頭（{'・'.join(map(str, restA))}）",
        f"A＋B を外す: 残り {len(restAB)}頭（{'・'.join(map(str, restAB))}）",
        f"A＋B＋展開注意 を外す: 残り {len(restABT)}頭（{'・'.join(map(str, restABT))}）",
        "過去の1〜3着が全頭残った割合（第15次・ChatGPT 再集計・18頭立て61R）: A のみ除外 95.1%（平均残り15.5頭）／A＋B 67.2%（12.1頭）／A＋B＋展開注意 31.1%（8.8頭）",
        "A と B は意味が違う（B は3着内に来ることも多い）。本番の記録の集計は results/elim_summary.json（12/27 以降の発走前の記録が30R貯まるまで参考）"]))
    return out


def tickets(r):
    T = r.get("研究用の買い目") or {}; rows = []
    for p in ("P0", "P1", "P2", "P3"):
        t = T.get(p)
        if not t: continue
        nm = {"P0": "P0 H7 正式6点", "P1": "P1 V3 の伏兵で入替", "P2": "P2 M6 の伏兵で入替", "P3": "P3 V3・M6 両方の伏兵で入替"}[p]
        rows.append(dict(方式=nm, 入替=(f"{t['入替']['外す']}番→{t['入替']['入れる']}番（{t['入替']['理由']}）" if t.get("入替") else "なし（P0 と同じ）"), 組=" ／ ".join(t["組"])))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 列の多い表（右側が見切れないように、列のまとまりを選んで表示する）
ALL = "全部の列（横にスクロール）"
TXT = "文章の項目（馬ごと）"
G_COMPARE = [("基本", ["騎手", "人気", "オッズ"]), ("H7", ["H7順位", "H7軸点", "H7相手点"]),
             ("SPL 確率%", ["SPL勝率%", "SPL連対率%", "SPL3着内率%"]), ("SPL 順位", ["SPL勝率順位", "SPL連対率順位", "SPL3着内率順位"]),
             ("SIM の順位", ["SIM1-V3順位", "SIM2-M5順位", "SIM2-M6順位"]), ("変化", ["V3→M5の変化", "M5→M6の変化", "SIM1-V0順位"]), ("T1・U1（研究）", ["T1順位", "U1順位"])]
T_COMPARE = ["消去", "注意事項"]
G_TENKAI = [("位置", ["位置", "予想4角"]), ("残り600m", ["残り600m予測位置", "残り600m差秒"]), ("上がり", ["予測上がり順位_V3", "上がり平均比秒_V3"]),
            ("補正", ["消耗補正秒_M5", "調教補正秒_M6"]), ("ペース別の着順", ["スロー", "平均", "ハイ"]), ("総合の着順", ["統合_V3", "M5", "M6"]), ("最良・最悪", ["最良", "最悪"])]
G_CHOKYO = [("調教評価", ["netkeiba評価", "短評の分類", "前回の分類"]), ("今回の時計", ["うましる", "最終4F", "最終1F"]), ("前の時計", ["一週前4F", "前走最終4F"])]
# スマホでも収まるよう、表では見出しを短くする（全部の列の表示では元の名前）
SHORT = {"H7順位": "H7", "H7軸点": "軸点", "H7相手点": "相手点", "SPL勝率%": "勝率%", "SPL連対率%": "連対%", "SPL3着内率%": "3着内%",
         "SPL勝率順位": "勝率", "SPL連対率順位": "連対", "SPL3着内率順位": "3着内", "SIM1-V0順位": "V0", "SIM1-V3順位": "V3", "SIM2-M5順位": "M5",
         "SIM2-M6順位": "M6", "V3→M5の変化": "V3→M5", "M5→M6の変化": "M5→M6", "T1順位": "T1", "U1順位": "U1", "残り600m予測位置": "600m位置",
         "残り600m差秒": "600m差秒", "予測上がり順位_V3": "上がり順", "上がり平均比秒_V3": "上がり秒", "消耗補正秒_M5": "消耗秒", "調教補正秒_M6": "調教秒",
         "統合_V3": "V3", "netkeiba評価": "評価", "短評の分類": "分類", "前回の分類": "前回", "一週前4F": "1週前4F", "前走最終4F": "前走4F"}
T_CHOKYO = ["短評", "脚色", "好材料", "心配材料", "初条件など", "データ不足"]


def _blank(v):
    return v is None or (isinstance(v, float) and v != v) or str(v).strip() in ("", "nan", "None", "—")


def wide(st, df, groups, text, key):
    groups = [(g, [c for c in cs if c in df.columns]) for g, cs in groups]
    names = [g for g, cs in groups if cs] + ([TXT] if text else []) + [ALL]
    ch = st.radio("表示する列", names, horizontal=True, key=key, label_visibility="collapsed")
    if ch == ALL:
        pc = {c: st.column_config.Column(c, pinned=True) for c in ("馬番", "馬名") if c in df.columns}   # 横にずらしても馬番・馬名は左に残す
        st.dataframe(df, hide_index=True, width="stretch", column_config=pc or None); return
    if ch == TXT:
        for _, x in df.iterrows():
            items = [f"{c}: {x[c]}" for c in text if c in df.columns and not _blank(x[c])]
            st.markdown(f"**{x['馬番']} {x['馬名']}**　" + (" ／ ".join(items) if items else "（なし）"))
        return
    cols = ["馬番", "馬名"] + dict(groups)[ch]
    cfg = {"馬番": st.column_config.Column("馬番", width=40, pinned=True), "馬名": st.column_config.Column("馬名", width=96, pinned=True)}
    for c in cols[2:]: cfg[c] = st.column_config.Column(SHORT.get(c, c), width=66 if df[c].dtype == object else 56, help=c)
    st.dataframe(df[cols], hide_index=True, width="stretch", column_config=cfg)


def kv(st, df):
    """2列（項目・内容）の表を、文章が折り返す形で出す"""
    st.markdown("\n".join(f"- **{a}**: {b}" for a, b in zip(df.iloc[:, 0], df.iloc[:, 1])))


def draw(st, r, meta):
    """app.py から呼ぶ（st = streamlit）"""
    if r.get("状態") != "ok":
        st.warning(f"このレースの SIM2 は計算できなかった（{r.get('失敗', '')}）。H7・SPL の予想はメインのタブにあります。"); return
    st.caption("V3・M5・M6 は展開の研究モデル（第17次 時系列修正版）。**正式な順位と買い目は H7**。伏兵・危険な人気馬は注意のための表示で、加点・減点・消去はしない。")
    t1, t2, t3, t4, t5 = st.tabs(["① 概要", "② 全馬比較", "③ 展開", "④ 調教", "⑤ 注目馬・参考買い目"])
    with t1:
        kv(st, overview(r))
        st.caption("数値の無い項目は「不明」（0 にしていない）。コースの数値は JRA 公式 コース紹介（2026-12-27 取得）。クッション値・含水率は JRA 馬場情報の予想日までの最新値。")
    with t2:
        wide(st, compare(r), G_COMPARE, T_COMPARE, key=f"s2c_{r.get('race_id', '')}")
        st.caption("上で表示する列を選ぶ（スマホでも右が切れないように分けている）。列見出しをクリックすると並べ替え。H7 は正式な定義（1位＝軸点、2位以下＝相手点）。SPL は勝率・連対率・3着内率それぞれの順位。"
                   "「V3→M5の変化」＝ M5順位 − V3順位（プラス＝消耗補正で評価が下がった）。T1・U1 は重賞でうましるの記事が取れたときだけ（研究用）。")
    with t3:
        wide(st, tenkai(r), G_TENKAI, [], key=f"s2t_{r.get('race_id', '')}")
        st.caption("位置・ペース別の着順は SIM1-V3 の計算（M5・M6 はペース別に計算していないため、スロー・平均・ハイ・最良・最悪は V3 の値）。"
                   "消耗補正秒＝M5 が V3 の上がり予測に足した秒（プラス＝遅く見た）、調教補正秒＝M6−M5。")
    with t4:
        wide(st, chokyo(r), G_CHOKYO, T_CHOKYO, key=f"s2k_{r.get('race_id', '')}")
        st.caption("netkeiba の調教評価・短評（無料ページ）。時計は重賞でうましるの記事が取れたときだけ。時計が無いことを不調とはみなさない。")
    with t5:
        for nm, xs in chumoku(r):
            st.markdown(f"**{nm}**")
            st.markdown("\n".join(f"- {x}" for x in xs))
        st.markdown("**研究用の比較買い目（三連複6点・購入しない・正式な収支に入れない）**")
        for _, x in tickets(r).iterrows():
            st.markdown(f"- **{x['方式']}**（入替: {x['入替']}）: {x['組']}")
        st.caption(r.get("研究用の買い目の注", ""))
    st.caption(f"SIM2 作成 {meta.get('作成時刻', '')}・{meta.get('版', '')}" + ("・テスト扱い（集計に入れない）" if meta.get("テスト") else "")
               + " ／ " + " ／ ".join(r.get("記録") or []))
