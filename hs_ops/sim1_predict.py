"""SIM1（レース展開予測）の予想を作って固定する。H7・SPL の予想（results/{日付}/hs/）を読むだけで、書き換えない。

  python3 hs_ops/sim1_predict.py --date 2026-12-27          発走前（HS の予想の後）。results/{日付}/sim1/ に固定（上書きしない）
  python3 hs_ops/sim1_predict.py --date D --replay          研究データ（第13次・〜2026-12-13）から過去日を再現する表示テスト（hs_ops/out/sim1_replay/{日付}/）
  python3 hs_ops/sim1_predict.py --date D --exclude 202606050711:3,202606050711:9
                                                           出走取消が出たときの再計算。元の記録は残し、sim1/再計算_{時刻}/ に別に保存

役割（平均しない・統合点は作らない）
  H7  = 最終順位・軸・相手（HS が固定したもの）
  SPL = 勝率・連対率・3着内率（HS が固定したもの）
  SIM1 = 展開（位置・ペース・シナリオ別の着順・Q2・波乱度）。sim1_models.json（第13次の学習済みモデル・係数は変えない）
レースの評価: S = HS-A かつ H7 の軸が Q2 / A = HS-A で軸が Q2 でない / B = それ以外 / 判定保留 = HS-A だが軸のデータ不足で Q2 を判定できない
失敗しても H7・SPL の予想には影響しない（別プログラム・別フォルダ）。"""
import argparse, hashlib, json, math, re, sys, traceback
from datetime import datetime
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent; NG = BASE / "research" / "next_gen"
sys.path[:0] = [str(HERE), str(BASE)]
import sim1_core as C   # noqa: E402

JRA_LEFT = ("東京", "中京", "新潟")
INNER_OUTER = (("京都", "芝"), ("阪神", "芝"), ("新潟", "芝"))
PACE_JP = {1: "スロー", 2: "平均", 3: "ハイ"}
# 第13次の実績（2026-01〜12-13・過去の成績。このレースの確率ではない）
GRADE_REF = {"S": "75R 勝率46.7%・連対64.0%・3着内80.0%・三連複6点 的中45.3%・回収率120.2%（上位3件除外97.2%）",
             "A": "238R 三連複6点 的中27.3%・回収率97.3%",
             "B": "HS-A 対象外（買い条件外または H7 の軸と SPL 勝率1位が不一致）"}
TIER_REF = {"低波乱": 19.0, "中波乱": 33.8, "高波乱": 52.6}   # 三連複1万円以上の割合（第13次 2026年）
MARKS = ["◎", "○", "▲", "△", "△"]


def _f(v, nd=3):
    try:
        v = float(v)
        return None if not np.isfinite(v) else round(v, nd)
    except Exception:
        return None


def cls_label(s, c):
    """HS の記録のクラス表記（GI は "7" のように数字のまま）を読める形に"""
    g = {"5": "GIII", "6": "GII", "7": "GI"}.get(str(s))
    if g: return g
    if str(s) == "重賞": return {5: "GIII", 6: "GII", 7: "GI"}.get(int(c) if c == c else 5, "重賞")
    return str(s)


def cls_num(name, s, graded):
    s = str(s)
    for k, v in (("2勝", 2), ("3勝", 3), ("1勝", 1), ("新馬", 0), ("未勝利", 0), ("障害", -1)):
        if k in s: return v
    if graded or s == "重賞":
        try:
            from scorer_turf import parse_race_class
            g = parse_race_class(str(name)); return g if g >= 5 else 5
        except Exception:
            return 5
    return 4


# ------------------------------------------------------------------ 入力
def inputs_from_hs(d, hs=None):
    """HS が固定したファイル → 1行=1頭。sim1_input.csv（12/27 以降の HS が保存）が無い日は horses.csv・entries.json・本番CSV から作る"""
    hs = Path(hs) if hs else BASE / "results" / d / "hs"
    RJ = json.loads((hs / "races.json").read_text(encoding="utf-8"))
    races = {r["race_id"]: r for r in RJ["races"]}
    f = hs / "sim1_input.csv"
    if f.exists():
        E = pd.read_csv(f, dtype={"rid": str, "hid": str}); src = "sim1_input.csv（HS と同じ出馬表）"
    else:
        H = pd.read_csv(hs / "horses.csv", dtype={"rid": str, "hid": str})
        ent = json.loads((hs / "entries.json").read_text(encoding="utf-8"))
        import hs_core as HC
        csvs = HC.prod_csvs(d); rows = []
        for r in H.itertuples(index=False):
            e = ent.get(r.rid, {}); rc = races.get(r.rid, {})
            h = next((x for x in e.get("horses", []) if int(x.get("num", -1)) == int(r.num)), {})
            rows.append(dict(rid=r.rid, num=int(r.num), venue=e.get("venue") or rc.get("場"), surf=(e.get("surface") or rc.get("芝ダ") or "")[:1],
                             dist=float(re.sub(r"\D", "", str(e.get("distance") or rc.get("距離") or 0)) or 0), track=e.get("track") or "",
                             race=e.get("race") or rc.get("レース名"), st=e.get("start") or rc.get("発走"), jockey=h.get("jockey", ""),
                             cls=cls_num(rc.get("レース名"), rc.get("クラス"), rc.get("重賞"))))
        E = H.merge(pd.DataFrame(rows), on=["rid", "num"], how="left")
        fr = {}
        for rid, p in csvs.items():
            try:
                t = pd.read_csv(p).dropna(subset=["馬番"]); t = t[pd.to_numeric(t["順位"], errors="coerce").notna()]
                fr.update({(rid, int(n)): float(w) for n, w in zip(t.馬番, t.枠)})
            except Exception:
                pass
        E["frame"] = [fr.get((a, int(b)), np.nan) for a, b in zip(E.rid, E.num)]
        src = "horses.csv・entries.json・本番CSV（sim1_input.csv が無い日）"
    E["dt"] = pd.Timestamp(d); E["num"] = E.num.astype(int)
    E["n_run"] = E.groupby("rid").num.transform("size")
    return E, races, RJ["meta"], src


def inputs_replay(d):
    """研究データ（第13次 p3_scen・v7 SPL）から過去日を再現（表示テスト用・確定オッズ）"""
    S = pd.read_pickle(NG / "v13" / "ckpt" / "p3_scen.pkl")        # 自作のチェックポイント
    S = S[(S.dt == pd.Timestamp(d)) & S["s:BL50"].notna()].copy()
    S = S[S.groupby("rid").hid.transform("size") == S.n_run]
    if S.empty: raise SystemExit(f"{d} の研究データが無い")
    M = pd.read_pickle(NG / "v7" / "ckpt" / "prob_marg.pkl"); M = M[(M.model == "SPL") & M.rid.isin(set(S.rid))].sort_values(["rid", "ix"])
    M["k"] = M.groupby("rid").cumcount()                       # レース内は馬番の順に並んでいる（勝率の一致で確認）
    S = S.sort_values(["rid", "num"]); S["k"] = S.groupby("rid").cumcount()
    S = S.merge(M[["rid", "k", "p1", "pt2"]].rename(columns={"p1": "_p1m"}), on=["rid", "k"], how="left")
    assert (S.p1 - S._p1m).abs().max() < 1e-5, "SPL の対応づけが合わない"
    E = S[["rid", "dt", "st", "venue", "surf", "dist", "cls", "race", "track", "n_run", "num", "frame", "horse", "hid", "jockey", "odds", "pop"]].copy()
    E["ax:H7"] = S["z:BL50"].values; E["pt:H7"] = S["z:TG"].values; E["p1:SPL"] = S.p1.values; E["pt3:SPL"] = S.pt3.values
    E["pt2:SPL"] = S.pt2.values
    E["朝オッズ"] = E.odds; E["朝人気"] = E["pop"]
    races = {}
    for rid, g in E.groupby("rid"):
        ax = int(g.loc[g["ax:H7"].idxmax(), "num"]); s1 = int(g.loc[g["p1:SPL"].idxmax(), "num"])
        order = [ax] + [int(n) for n in g[g.num != ax].sort_values("pt:H7", ascending=False).num]
        n = len(g); cls = int(g.cls.iloc[0]); B = 10 <= n <= 13 and 2 <= cls < 5
        a = g[g.num == ax].iloc[0]
        import itertools
        tk = [dict(組="-".join(map(str, sorted({ax, x, y}))), H7順位=f"1-{order.index(x) + 1}-{order.index(y) + 1}") for x, y in itertools.combinations(order[1:5], 2)]
        races[rid] = dict(race_id=rid, 場=g.venue.iloc[0], R=int(rid[-2:]), レース名=g.race.iloc[0], 発走=str(g.st.iloc[0]), 芝ダ=g.surf.iloc[0],
                          距離=int(g.dist.iloc[0]), クラス={2: "2勝クラス", 3: "3勝クラス", 4: "OP"}.get(cls, "重賞"), 重賞=cls >= 5, 予想時点頭数=n,
                          購入条件=B, 発走後=False, H7軸=ax, SPL勝率1位=s1, 一致=ax == s1, HS_A=B and ax == s1,
                          HS_A理由="" if B and ax == s1 else ("購入条件外" if not B else "H7の軸とSPL勝率1位が不一致"),
                          HS_B=None, H7順=order, SPL順=[int(x) for x in g.sort_values("p1:SPL", ascending=False).num],
                          軸勝率=float(a["p1:SPL"]), 軸連対率=_f(a["pt2:SPL"], 6), 軸3着内率=float(a["pt3:SPL"]), 買い目=tk,
                          オッズ取得時刻="確定オッズ（研究データ・再現テスト）")
    meta = dict(テスト=True, 注="研究データ（第13次・〜2026-12-13）からの再現。オッズは確定オッズで、予想時点の情報ではない。")
    return E, races, meta, "研究データ（p3_scen・prob_marg）"


# ------------------------------------------------------------------ 1レース分
def race_out(rid, T, U, rc, recs):
    import l3_caution as L3
    n = len(T); lim4, liml = C.q2_limits(n)
    T = T.sort_values("num").copy()
    h7 = {int(x): i + 1 for i, x in enumerate(rc["H7順"])}
    # SPL の順位は丸める前の確率の降順・同率は馬番の小さい方（2026-12-27 修正: 従来は HS の「SPL順」＝3着内率順を勝率順として表示していた）
    for col, nm in (("sp1", "SPL順位"), ("sp2", "SPL連対率順位"), ("sp3", "SPL3着内率順位")):
        o = T.assign(_k=-T[col].fillna(-1)).sort_values(["_k", "num"]).num.astype(int).tolist()
        T[nm] = T.num.map({x: i + 1 for i, x in enumerate(o)})
    T["H7順位"] = T.num.map(h7)
    T["SIM1順位"] = T.rSC.astype(int)
    T["予測着差"] = T.goal_SC - T.goal_SC.min()
    # データ不足（欠けを Q2 非該当とみなさない）
    def lack(r):
        why = []
        if np.nan_to_num(r.n_hist) < 1: why.append("過去走なし")
        if not np.isfinite(r.cfn_mean5) and not np.isfinite(r.c4n_mean5): why.append("通過順の記録なし")
        if not np.isfinite(r.l3rn_mean5): why.append("上がり順位の記録なし")
        return "・".join(why)
    T["欠け"] = [lack(r) for r in T.itertuples()]
    T["Q2表示"] = np.where(T.欠け != "", "不明", np.where(T.Q2, "○", "×"))
    ax = int(rc["H7軸"]); a = T[T.num == ax].iloc[0]
    q2 = None if a.欠け else bool(a.Q2)
    if not rc.get("HS_A"):
        grade, why = "B", rc.get("HS_A理由") or "HS-A 対象外"
    elif q2 is None:
        grade, why = "判定保留", f"H7 の軸 {ax}番のデータ不足（{a.欠け}）で Q2 を判定できない"
    else:
        grade = "S" if q2 else "A"
        why = (f"HS-A かつ軸 {ax}番が Q2（予想4角 {a.pc4r}番手≦{lim4}・予想上がり {a.pl3r}位≦{liml}）" if q2 else
               f"HS-A・軸 {ax}番は Q2 でない（予想4角 {a.pc4r}番手／上限{lim4}・予想上がり {a.pl3r}位／上限{liml}）")
    if int(T.cls.iloc[0]) < 2: grade, why = "対象外", "新馬・未勝利・1勝クラス・障害は対象外"
    sim1_top = int(T.loc[T.rSC.idxmin(), "num"])
    # ペース
    pS = {k: float(T[f"pS3_{k}"].iloc[0]) for k in (1, 2, 3)}
    lead = T.sort_values("p_cf_C").num.astype(int).tolist()
    lone = [int(x) for x in T[(T.lead1) & (T.n_lead <= 1)].num]
    nfront = int((T.front_ab <= 0.25).sum())
    top5 = T.nsmallest(5, "goal_SC")
    m4 = float(((top5.pc4r - 1) / max(n - 1, 1)).mean())
    prospect = ("上位5頭の多くが前寄り（前残りの見込み）" if m4 <= 0.35 else "上位5頭の多くが後方（差しの見込み）" if m4 >= 0.6 else "上位5頭は前と後ろが混在")
    pace = dict(スロー=round(pS[1] * 100, 1), 平均=round(pS[2] * 100, 1), ハイ=round(pS[3] * 100, 1),
                想定=PACE_JP[max(pS, key=pS.get)], 基準からのずれ秒=_f(T.pace_pred.iloc[0], 2),
                逃げ候補=lead[:3], 単騎逃げ候補=lone, 先行馬の数=nfront, 逃げ馬の数=int(T.n_lead.iloc[0]), 見込み=prospect)
    form = {"最初のコーナー": T.sort_values("p_cf_C").num.astype(int).tolist(), "3角": T.sort_values("p_c3_C").num.astype(int).tolist(),
            "4角": T.sort_values("p_c4_C").num.astype(int).tolist(), "残り600m": T.sort_values("gap_SC").num.astype(int).tolist(),
            "ゴール": T.sort_values("goal_SC").num.astype(int).tolist()}
    scen = {PACE_JP[k]: T.sort_values(f"sc_goal_{k}").num.astype(int).tolist()[:5] for k in (1, 2, 3)}
    scen["統合"] = form["ゴール"][:5]
    v, s = rc["場"], rc["芝ダ"]
    ph = C.phys(v, s)
    import course_info as CI   # 第18次: 表示はコースマスタ（JRA 公式・全10場）から。SIM1 の入力（C.phys）は学習時のまま変えない
    ci = CI.info(v, s, rc["距離"], note=rc.get("コース表記"))
    course = dict(回り="左" if v in JRA_LEFT else "右", 直線m=ci["最終直線m"] if ci["最終直線m"] is not None else "不明",
                  高低差m=ci["高低差m"] if ci["高低差m"] is not None else "不明",
                  ゴール前の上り坂={1: "あり", 0: "なし"}.get(ph["slope_goal"], "不明"),
                  内回り外回り=f"{ci['内外']}（{ci['内外の根拠']}）" if ci["内外"] not in ("区別なし",) else "区別なし（この競馬場・芝ダには内外がない）",
                  最初のコーナーまでの距離=(f"{ci['最初のコーナーまで']}（{ci['最初のコーナーまでの種類']}）" if ci["最初のコーナーまで"] else "不明（公式の表に記載なし）"),
                  経路=ci.get("経路") or "", モデルの入力=f"直線 {ph['straight'] or '空欄'}・高低差 {ph['elev'] or '空欄'}（学習時の値のまま）",
                  出典=ci.get("出典") or "JRA公式 コース紹介")
    # 波乱度（市場の情報なし）
    u = U.loc[rid] if rid in U.index else None
    upset = None if u is None else dict(U1_1番人気3着外=round(float(u.U1) * 100, 1), U2_上位人気2頭以上3着外=round(float(u.U2) * 100, 1),
                                         U3_人気薄が3着内=round(float(u.U3) * 100, 1), U4_三連複1万円以上=round(float(u.U4) * 100, 1),
                                         段階=str(u.tier), 参考_三連複1万円以上の実績=f"{TIER_REF[str(u.tier)]}%（第13次 2026年・{u.tier}のレース）")
    # 馬ごと
    hsn = {int(h["馬番"]): (h.get("注目") or "", h.get("注目詳細") or "") for h in rc.get("horses", [])}
    hs = []
    for r in T.sort_values("H7順位").itertuples():
        rk = [int(r.r1), int(r.r2), int(r.r3)]
        note_g, note_b = [], []
        if r.Q2 and not r.欠け: note_g.append(f"Q2（予想4角{r.pc4r}番手・上がり{r.pl3r}位）")
        if max(rk) <= 3: note_g.append("どのペースでも SIM1 の3位以内")
        if int(r.num) in lone: note_g.append("単騎逃げ候補（第13次: SPL の見込みより3着内が多い傾向・少数）")
        pop = r.朝人気 if np.isfinite(r.朝人気) else None
        if pop and pop >= 6 and min(rk) <= 3: note_g.append(f"{int(pop)}番人気だが{PACE_JP[rk.index(min(rk)) + 1]}なら SIM1 {min(rk)}位")
        if r.H7順位 <= 3 and (r.SPL順位 or 99) <= 3: note_g.append("H7・SPL ともに3位以内")
        if pop and pop <= 3 and r.SIM1順位 > math.ceil(n / 2): note_b.append(f"{int(pop)}番人気だが SIM1 {r.SIM1順位}位")
        if max(rk) - min(rk) >= 5: note_b.append(f"ペースで順位が大きく動く（{min(rk)}〜{max(rk)}位）")
        if r.分類 == "⑤展開次第で崩れる上位評価馬": note_b.append("H7 上位だが展開次第で崩れる型（⑤）")
        if r.欠け: note_b.append(f"データ不足: {r.欠け}")
        lc = L3.caution(getattr(r, "hid", None), str(r.dt)[:10], s, rc["距離"])   # 表示のみ（第14次）
        if lc: note_b.append(lc)
        hs.append(dict(馬番=int(r.num), 馬名=r.horse, 枠=_f(r.frame, 0), 騎手=r.jockey, 人気=pop, オッズ=_f(r.朝オッズ, 1),
                       H7順位=int(r.H7順位), H7軸点=_f(r.axh7), H7相手点=_f(r.pth7),
                       SPL順位=r.SPL順位, SPL勝率順位=int(r.SPL順位), SPL連対率順位=int(r.SPL連対率順位), SPL3着内率順位=int(r.SPL3着内率順位), 勝率=_f(r.sp1, 4), 連対率=_f(r.sp2, 4), 三着内率=_f(r.sp3, 4),
                       SIM1順位=int(r.SIM1順位), 予想最初=int(r.pc_cf_r), 予想3角=int(r.pc_c3_r), 予想4角=int(r.pc4r), 予想上がり順位=int(r.pl3r),
                       上がり3位以内確率=_f(r.p_l3_C), 残り600m差秒=_f(r.gap_SC, 2), 上がり偏差秒=_f(r.l3_SC, 2), 予測着差秒=_f(r.予測着差, 2),
                       Q2=r.Q2表示, スロー順位=rk[0], 平均順位=rk[1], ハイ順位=rk[2], 最高=min(rk), 最低=max(rk), 振れ幅=max(rk) - min(rk),
                       型=r.分類, 型の注=C.CLASS_NOTE.get(r.分類, ""), 注目=note_g, 注意=note_b, 欠け=r.欠け,
                       条件の注意=hsn.get(int(r.num), ("", ""))[0], 条件の注意詳細=hsn.get(int(r.num), ("", ""))[1]))
    final = []
    for i, x in enumerate(rc["H7順"][:5]):
        h = next(z for z in hs if z["馬番"] == int(x))
        reason = ("H7 の軸" if i == 0 else f"H7 の相手 {i + 1}番手") + (f"・SPL 勝率{h['SPL順位']}位" if h["SPL順位"] else "") + f"・SIM1 {h['SIM1順位']}位"
        final.append(dict(印=MARKS[i], 馬番=h["馬番"], 馬名=h["馬名"], H7順位=h["H7順位"], SPL順位=h["SPL順位"], SIM1順位=h["SIM1順位"],
                          勝率=h["勝率"], 三着内率=h["三着内率"], Q2=h["Q2"], 理由=reason))
    att_g = [f"{z['馬番']} {z['馬名']}: {'・'.join(z['注目'])}" for z in hs if z["注目"]]
    att_b = [f"{z['馬番']} {z['馬名']}: {'・'.join(z['注意'])}" for z in hs if z["注意"]]
    import elim as EL   # 初条件は主の注意＋詳細から分類（履歴不足で不明なものは数えない）
    first = [f"{z['馬番']} {z['馬名']}: {'・'.join(t for k, t in EL.first_items(z) if k not in EL.UNKNOWN)}" for z in hs if EL._first(z)]
    longshot = [z["馬番"] for z in hs if z["人気"] and z["人気"] >= 6 and z["最高"] <= 3]
    pop_warn = [z["馬番"] for z in hs if z["人気"] and z["人気"] <= 3 and z["SIM1順位"] > math.ceil(n / 2)]
    if rc.get("一致"): att_g.insert(0, f"H7 の軸と SPL 勝率1位が一致（{ax}番）")
    if sim1_top == ax: att_g.insert(0, f"H7 の軸 {ax}番は SIM1 でも1位")
    T0 = T.track.iloc[0]
    T0 = "" if (T0 is None or (isinstance(T0, float) and math.isnan(T0)) or str(T0).strip().lower() in ("nan", "none", "null")) else str(T0).strip()
    if T0[:1] in ("重", "不"): att_b.insert(0, f"馬場が{T0}（重・不良）")
    return dict(race_id=rid, 場=v, R=rc["R"], レース名=rc["レース名"], 発走=rc["発走"], 芝ダ=s, 距離=rc["距離"], クラス=cls_label(rc["クラス"], T.cls.iloc[0]), 重賞=rc["重賞"],
                頭数=n, 馬場=T0 or ("未発表" if str(T.dt.iloc[0])[:10] > f"{datetime.now():%Y-%m-%d}" else "取得不可"), 購入条件=rc.get("購入条件"), HS_A=rc.get("HS_A"), HS_A理由=rc.get("HS_A理由"), HS_B=rc.get("HS_B"),
                H7軸=ax, SPL勝率1位=rc.get("SPL勝率1位"), SIM1の1位=sim1_top, H7とSPL一致=rc.get("一致"), 三者一致=bool(rc.get("一致") and sim1_top == ax),
                軸Q2={True: "○", False: "×", None: "不明"}[q2], 評価=grade, 評価理由=why, 評価の過去実績=GRADE_REF.get(grade, ""),
                軸勝率=_f(rc.get("軸勝率"), 4), 軸連対率=_f(rc.get("軸連対率"), 4), 軸3着内率=_f(rc.get("軸3着内率"), 4),
                オッズ取得時刻=rc.get("オッズ取得時刻"), コース=course, ペース=pace, 隊列=form,
                隊列の注="途中の位置（最初のコーナー・3角・4角）はペースによらず共通の予測。シナリオで変わるのは残り600mの差と上がり。最初のコーナーは記録上の最初の通過順位。",
                シナリオ上位5頭=scen, 波乱度=upset, 注目=att_g, 注意=att_b, 初条件の馬=first, 注目穴馬=longshot, 注意の人気馬=pop_warn, 最終予想=final, 買い目=rc.get("買い目"), horses=hs, 記録=recs, 状態="ok")


def failed(rid, rc, e):
    return dict(race_id=rid, 場=rc.get("場"), R=rc.get("R"), レース名=rc.get("レース名"), 発走=rc.get("発走"), 芝ダ=rc.get("芝ダ"), 距離=rc.get("距離"),
                クラス=rc.get("クラス"), 重賞=rc.get("重賞"), 頭数=rc.get("予想時点頭数"), HS_A=rc.get("HS_A"), H7軸=rc.get("H7軸"),
                SPL勝率1位=rc.get("SPL勝率1位"), 評価=("判定保留" if rc.get("HS_A") else "B"),
                評価理由=("SIM1 の計算に失敗したため Q2 を判定できない" if rc.get("HS_A") else rc.get("HS_A理由")), 軸Q2="不明",
                軸勝率=rc.get("軸勝率"), 軸3着内率=rc.get("軸3着内率"), 状態=f"失敗: {e}", horses=[], 最終予想=[], 買い目=rc.get("買い目"))


# ------------------------------------------------------------------ 確認（§16 の一部・保存前に毎回）
def validate(r, recalc=False):
    bad = []
    if r["状態"] != "ok": return bad
    n = r["頭数"]; H = r["horses"]
    for k in ("H7順位", "SIM1順位", "スロー順位", "平均順位", "ハイ順位", "予想4角", "予想上がり順位"):
        if sorted(h[k] for h in H) != list(range(1, n + 1)): bad.append(f"{k} に重複・欠け")
    nums = [h["馬番"] for h in H]
    if len(set(nums)) != n: bad.append("馬番の重複")
    for h in H:
        p = [h["勝率"], h["連対率"], h["三着内率"]]
        if None in (p[0], p[2]): continue
        if not all(0 <= x <= 1 for x in p if x is not None): bad.append(f"{h['馬番']}番 確率が0〜100%の外")
        if p[1] is not None and not (p[0] <= p[1] + 1e-9 <= p[2] + 2e-9): bad.append(f"{h['馬番']}番 勝率≦連対率≦3着内率 が不成立")
    s1 = sum(h["勝率"] or 0 for h in H)
    if H and H[0]["勝率"] is not None and abs(s1 - 1) > 0.02 and not recalc: bad.append(f"勝率の合計 {s1:.3f}")
    pc = r["ペース"];
    if abs(pc["スロー"] + pc["平均"] + pc["ハイ"] - 100) > 0.5: bad.append("ペース確率の合計が100%でない")
    tk = [t["組"] for t in (r.get("買い目") or [])]
    if len(tk) != 6 or len(set(tk)) != 6: bad.append(f"買い目が6点でない・重複（{len(tk)}点）")
    if r["評価"] == "S" and r["軸Q2"] != "○": bad.append("Q2 不明なのに S")
    return bad


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date", required=True); ap.add_argument("--replay", action="store_true")
    ap.add_argument("--exclude", default="")
    ap.add_argument("--hs-dir", help="動作確認用: HS の記録の場所を変える"); ap.add_argument("--out", help="動作確認用: 書き出し先を変える"); a = ap.parse_args(); d = a.date
    t0 = datetime.now()
    if a.replay:
        out = HERE / "out" / "sim1_replay" / d; E, races, meta0, src = inputs_replay(d)
    else:
        out = BASE / "results" / d / "sim1"
        if a.exclude: out = out / f"再計算_{t0:%H%M}"
        if a.out: out = Path(a.out)
        E, races, meta0, src = inputs_from_hs(d, a.hs_dir)
    if (out / "races.json").exists(): print(f"作成済みのため上書きしない: {out}"); return 0
    ex = {(x.split(":")[0], int(x.split(":")[1])) for x in a.exclude.split(",") if ":" in x}
    if ex:
        E = E[[(r, int(n)) not in ex for r, n in zip(E.rid, E.num)]].copy(); E["n_run"] = E.groupby("rid").num.transform("size")
    M = C.load_models()
    R = pd.read_pickle(NG / "v6" / "ckpt" / "runs.pkl"); R["rid"] = R.rid.astype(str)     # 自作のレース結果表（週次で作り直し）
    R = R[pd.to_datetime(R.dt) < pd.Timestamp(d)].copy()
    log = [f"入力: {src}", f"レース結果（上がり順位・残り600m差）の最終日 {pd.to_datetime(R.dt).max().date()}（予想日より前だけ）",
           f"モデル: {M['版']}・sim1_models.json sha256 {hashlib.sha256(C.MODEL_FILE.read_bytes()).hexdigest()[:12]}"]
    if ex: log.append(f"出走取消の再計算: 除外 {sorted(ex)}")
    outs, allh = [], []
    for rid in sorted(races, key=lambda x: (races[x]["発走"], x)):
        rc = races[rid]; g = E[E.rid == rid].copy()
        try:
            if g.empty: raise RuntimeError("出走馬の入力なし")
            if int(rc.get("予想時点頭数") or len(g)) != len(g) and not ex: raise RuntimeError(f"HS の頭数 {rc.get('予想時点頭数')} と入力 {len(g)} が不一致")
            if ex: rc = dict(rc, H7順=[x for x in rc["H7順"] if (rid, int(x)) not in ex], SPL順=[x for x in rc.get("SPL順", []) if (rid, int(x)) not in ex])
            T, Rr, U, H = C.build(g, M, R)
            T["axh7"] = T["ax:H7"]; T["pth7"] = T.get("pt:H7", np.nan); T["sp1"] = T["p1:SPL"]; T["sp2"] = T.get("pt2:SPL", np.nan); T["sp3"] = T["pt3:SPL"]
            last_jra = R[R.hid.isin(set(g.hid)) & R.started].groupby("hid").dt.max()
            last_cor = H[H.cf.notna()].groupby("hid").dt.max()
            gap = int(sum(1 for h, dt in last_jra.items() if h not in last_cor.index or last_cor[h] < pd.Timestamp(dt)))
            recs = [f"直近の中央の走で通過順の記録が無い馬 {gap}頭（{len(g)}頭中）"] if gap else []
            r = race_out(rid, T, U, rc, recs)
            r["確認"] = validate(r, bool(ex))
            if ex and any(rr == rid for rr, _ in ex):
                r["記録"].append("出走取消の再計算: SIM1 だけ作り直し。H7・SPL の順位・確率・買い目は固定時のまま（取消馬を含む組は返還）")
            outs.append(r)
            keep = ["rid", "num", "horse", "n_hist", "p_cf_C", "p_c3_C", "p_c4_C", "p_gap600_C", "p_l3_C", "pc4r", "pl3r", "Q2", "pS3_1", "pS3_2", "pS3_3",
                    "pace_pred", "sc_goal_1", "sc_goal_2", "sc_goal_3", "goal_SC", "gap_SC", "l3_SC", "r1", "r2", "r3", "rSC", "分類"]
            allh.append(T[[c for c in keep if c in T]])
        except Exception as e:
            traceback.print_exc(); outs.append(failed(rid, rc, f"{type(e).__name__}: {e}"))
    out.mkdir(parents=True, exist_ok=True)
    first_st = min((str(r.get("発走") or "23:59") for r in races.values()), default="23:59")
    late = (not a.replay) and f"{t0:%Y-%m-%d %H:%M}" > f"{d} {first_st}"
    if late: meta0 = dict(meta0, テスト=True, 注=("最初のレースの発走後に作成（予想日より前のデータだけを使用）。正式な発走前の記録ではないため集計に入れない。 " + (meta0.get("注") or "")).strip())
    meta = dict(日付=d, 作成時刻=f"{datetime.now():%Y-%m-%d %H:%M:%S}", 所要秒=round((datetime.now() - t0).total_seconds(), 1),
                テスト=bool(meta0.get("テスト")) or a.replay, HS作成時刻=meta0.get("作成時刻"), モデル版=M["版"], 記録=log, 注=meta0.get("注", ""))
    (out / "races.json").write_text(json.dumps(dict(meta=meta, races=outs), ensure_ascii=False, indent=1, default=_js), encoding="utf-8")
    if allh: pd.concat(allh).to_csv(out / "horses.csv", index=False, encoding="utf-8-sig")
    with open(out / "sha256.txt", "w") as f:
        for fn in ("races.json", "horses.csv"):
            if (out / fn).exists(): f.write(f"{hashlib.sha256((out / fn).read_bytes()).hexdigest()}  {fn}\n")
    import sim1_view as V
    (out / "report.html").write_text(V.page(dict(meta=meta, races=outs)), encoding="utf-8")
    ok = sum(r["状態"] == "ok" for r in outs); bad = [(r["race_id"], r["確認"]) for r in outs if r.get("確認")]
    print("\n".join(log))
    print(f"固定 → {out}  {len(outs)}R（成功 {ok}）・S {sum(r['評価'] == 'S' for r in outs)}R・A {sum(r['評価'] == 'A' for r in outs)}R"
          f"・保留 {sum(r['評価'] == '判定保留' for r in outs)}R・所要 {meta['所要秒']}秒")
    for rid, b in bad: print(f"  ⚠ 確認で問題 {rid}: {b}")
    return 0


def _js(o):
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating,)): return None if np.isnan(o) else float(o)
    if isinstance(o, (np.bool_,)): return bool(o)
    return str(o)


if __name__ == "__main__":
    try: sys.exit(main())
    except SystemExit: raise
    except Exception:
        traceback.print_exc(); print("⚠ SIM1 の予想作成に失敗（H7・SPL の予想には影響なし）"); sys.exit(0)
