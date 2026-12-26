"""SIM1 の計算（本番用・numpy と pandas だけ）。モデルは hs_ops/sim1_models.json（sim1_fit.py が第13次の設定で作り直したもの）。

計算の流れ（第13次の定義を変えない）
  1. 出走馬の過去走（通算成績 cache/horse_full_history ＋ レース結果 runs.pkl の上がり順位・残り600m差）→ 予想時点の特徴（s1_build13.feats_one）
  2. メンバーとの関係（先行馬の数・内外の先行馬など）→ SIM1-C: 最初のコーナー・3角・4角の位置、残り600m地点の先頭差、上がり3位以内の確率
  3. ペース3区分（スロー/平均/ハイ）の確率と、基準ラップからのずれ（秒）
  4. ゴール（T5）: ペース3区分それぞれに固定して「600m地点差＋上がり3F」（レース平均との差・秒）を予測し、ペースの確率で加重平均（シナリオ統合）
  5. 展開タイプ（①〜⑦）、Q2、波乱度（市場なし U1〜U4・段階は U2）
予想日より前の過去走だけを使う。結果・払戻は読まない。"""
import json, math, re, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent; V13 = BASE / "research" / "next_gen" / "v13"
sys.path[:0] = [str(V13), str(V13 / "b")]
import s1_build13 as B          # noqa: E402  （json・numpy・pandas だけを使う研究側の関数。feats_one をそのまま使う）
from course_phys13 import phys  # noqa: E402

MODEL_FILE = HERE / "sim1_models.json"
PACE_NAME = {1: "スロー", 2: "平均", 3: "ハイ"}
CLASS_NOTE = {"①展開に左右されにくい安定型": "", "②スローで浮上": "第13次では実際のペースとの整合が低い（参考）", "③ハイで浮上": "第13次では2026年だけ見込みどおり（参考）",
              "④単騎逃げで浮上": "第13次: 両期間とも SPL の見込みより3着内 +11pt（32・53頭と少数・自動加点なし）",
              "⑤展開次第で崩れる上位評価馬": "", "⑥複数の展開で厳しい": "", "⑦判断材料不足": "過去走2走未満", "その他": ""}


def load_models():
    return json.loads(MODEL_FILE.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ LightGBM の木を numpy で計算（dump_model の形式）
def _tree(node, X, idx, out):
    if "leaf_value" in node or "split_feature" not in node:
        out[idx] += node.get("leaf_value", 0.0); return
    x = X[idx, node["split_feature"]]; mt = node.get("missing_type", "None"); dl = node.get("default_left", True)
    thr = node["threshold"]; nan = np.isnan(x)
    if mt == "NaN":
        left = np.where(nan, dl, x <= thr)
    elif mt == "Zero":
        xz = np.where(nan, 0.0, x); left = np.where(np.abs(xz) <= 1e-35, dl, xz <= thr)
    else:
        left = np.where(nan, 0.0, x) <= thr
    li, ri = idx[left], idx[~left]
    if len(li): _tree(node["left_child"], X, li, out)
    if len(ri): _tree(node["right_child"], X, ri, out)


def tree_predict(m, df):
    X = np.column_stack([pd.to_numeric(df[c], errors="coerce").astype(float).values if c in df else np.full(len(df), np.nan) for c in m["features"]])
    out = np.zeros(len(df)); idx = np.arange(len(df))
    for t in m["trees"]: _tree(t, X, idx, out)
    return 1 / (1 + np.exp(-out)) if m["kind"] == "binary" else out


# ------------------------------------------------------------------ メンバーとの関係（s2_models13.add_relative と同じ式）
def add_relative(T):
    T = T.sort_values(["rid", "num"]).copy()
    g = T.groupby("rid")
    T["front_ab"] = T.cfn_mean5.fillna(g.cfn_mean5.transform("mean")).fillna(0.5)
    T["rank_cf"] = (g.front_ab.rank(method="average") - 1) / (T.n_run.clip(lower=2) - 1)
    T["race_mean_cf"] = g.front_ab.transform("mean"); T["cf_vs_race"] = T.front_ab - T.race_mean_cf
    T["is_front"] = (T.front_ab <= 0.25).astype(float)
    T["n_front"] = g.is_front.transform("sum")
    T["n_front_in"] = g.is_front.cumsum() - T.is_front
    T["n_front_out"] = T.n_front - T.n_front_in - T.is_front
    T["n_better_front"] = g.front_ab.rank(method="min") - 1
    prev = g.front_ab.shift(1); nxt = g.front_ab.shift(-1)
    T["nb_front"] = pd.concat([prev, nxt], axis=1).mean(axis=1)
    T["num_rel"] = T.num / T.n_run; T["lead_comp"] = g.lead_rate5.transform(lambda s: s.fillna(0).sum()) - T.lead_rate5.fillna(0)
    T["l3_ab"] = T.l3rn_mean5.fillna(g.l3rn_mean5.transform("mean"))
    T["rank_l3"] = (g.l3_ab.rank(method="average") - 1) / (T.n_run.clip(lower=2) - 1)
    T["rank_l3top3r"] = g.l3top3_rate5.rank(ascending=False, method="average")
    T["wet_now"] = T.track.isin(["稍重", "重", "不良", "稍", "重", "不"]).astype(float)
    T["turf"] = (T.surf == "芝").astype(float)
    T["wet_x_front"] = T.wet_now * T.front_ab
    return T


# ------------------------------------------------------------------ ペース（p3_13.race_feats・pace_stage と同じ式）
def race_feats(T):
    g = T.groupby("rid")
    R = g.agg(venue=("venue", "first"), surf=("surf", "first"), dist=("dist", "first"), cls=("cls", "first"), n_run=("n_run", "first"),
              wet_now=("wet_now", "first"), turf=("turf", "first"), straight=("straight", "first"), elev=("elev", "first"))
    R["n_lead"] = g.lead_rate5.apply(lambda s: (s.fillna(0) >= 0.4).sum())
    R["n_front"] = g.front_ab.apply(lambda s: (s <= 0.25).sum())
    R["lead_gap"] = g.front_ab.apply(lambda s: np.sort(s.values)[1] - np.sort(s.values)[0] if len(s) > 1 else 0)
    R["front_sd"] = g.front_ab.std(); R["lead_sum"] = g.lead_rate5.apply(lambda s: s.fillna(0).sum())
    R["front_frame"] = T[T.front_ab <= 0.25].groupby("rid").num_rel.mean().reindex(R.index).fillna(0.5)
    R["n_short"] = g.dist_change.apply(lambda s: (s < 0).sum()); R["n_ext"] = g.dist_change.apply(lambda s: (s > 0).sum())
    R["simcf3"] = g.p_cf_C.apply(lambda s: np.sort(s.values)[:3].mean())
    return R


def pace_predict(pm, R):
    R = R.copy()
    key = R.surf + R.dist.astype(int).astype(str)
    R["course_base"] = key.map(pm["course_med"]).fillna(R.surf.map(pm["surf_med"]))
    Xf = R[pm["feats"]].astype(float); Z = ((Xf - np.array(pm["mu"])) / np.array(pm["sd"])).fillna(0).values
    L = Z @ np.array(pm["logit_coef"]).T + np.array(pm["logit_b"]); L = L - L.max(1, keepdims=True)
    P = np.exp(L); P = P / P.sum(1, keepdims=True)
    for j, c in enumerate(pm["cls3"]): R[f"pS3_{c}"] = P[:, j]
    R["pace_pred"] = Z @ np.array(pm["res_coef"]) + pm["res_b"]
    return R


def add_horse(T, R):
    """p3_13.add_horse と同じ（R はペースの予測を持つレース単位の表）"""
    T = T.merge(R[["pace_pred", "pS3_1", "pS3_2", "pS3_3", "n_lead", "lead_gap"]], left_on="rid", right_index=True, how="left")
    T["pace_ent"] = -sum(T[f"pS3_{k}"] * np.log(T[f"pS3_{k}"]) for k in (1, 2, 3))
    T["pace_x_front"] = T.pace_pred * (0.5 - T.front_ab)
    T["dev_pos"] = T.p_cf_C - T.cfn_mean5.fillna(T.p_cf_C)
    T["dev_x_pace"] = T.dev_pos * T.pace_pred
    T["move_pred"] = T.p_c3_C - T.p_c4_C
    T["ext"] = (T.dist_change > 0).astype(float); T["ext_x_front"] = T.ext * (0.5 - T.front_ab)
    T["st_x_l3"] = T.straight * T.l3dev_m5; T["el_x_dc"] = T.elev * T.dist_change.fillna(0); T["sl_x_front"] = T.slope_goal * (0.5 - T.front_ab)
    T["wet_x_l3"] = T.wet_now * T.l3dev_m5; T["wet_x_gap"] = T.wet_now * T.gaps_m5
    T["gap_pred_s0"] = T.p_gap600_C * T.dist / 1000
    return T


def scenario_predict(gm, T):
    """ペース3区分を固定した T5 の予測（秒・レース平均との差・小さいほど速い）と、ペースの確率で加重平均した統合"""
    out = pd.DataFrame(index=T.index)
    for k_, z in gm["s3_mean"].items():
        k = int(k_)
        Tk = T.assign(pace_pred=z, pace_x_front=z * (0.5 - T.front_ab), dev_x_pace=T.dev_pos * z)
        gap = tree_predict(gm["gap"], Tk); Tk = Tk.assign(gap_T5=gap)
        l3 = tree_predict(gm["l3"], Tk)
        out[f"sc_gap_{k}"] = gap; out[f"sc_l3_{k}"] = l3; out[f"sc_goal_{k}"] = gap + l3
    out["goal_SC"] = sum(T[f"pS3_{int(k)}"] * out[f"sc_goal_{int(k)}"] for k in gm["s3_mean"])
    for c in ("gap", "l3"): out[f"{c}_SC"] = sum(T[f"pS3_{int(k)}"] * out[f"sc_{c}_{int(k)}"] for k in gm["s3_mean"])
    return out


# ------------------------------------------------------------------ 展開タイプ（p3_13.scen_stage と同じ規則）
def classes(d, axcol):
    d = d.copy(); g = d.groupby("rid")
    for k in (1, 2, 3): d[f"r{k}"] = g[f"sc_goal_{k}"].rank(method="first")
    d["rSC"] = g.goal_SC.rank(method="first")
    d["h7top3"] = (g[axcol].rank(ascending=False) <= 3) & d[axcol].notna()
    d["lead1"] = g.p_cf_C.rank(method="first") == 1
    rmax = d[["r1", "r2", "r3"]].max(1); bad = (d[["r1", "r2", "r3"]] >= 8).sum(1)
    d["分類"] = np.select([d.n_hist.fillna(0) < 2,
                         d.lead1 & (d.n_lead <= 1) & (d.r1 <= 3) & (d.r1 < d.r2),
                         d.h7top3 & (rmax >= 7),
                         (d.r1 <= d.r2 - 3) & (d.r1 <= 5),
                         (d.r3 <= d.r2 - 3) & (d.r3 <= 5),
                         rmax <= 5,
                         bad >= 2],
                        ["⑦判断材料不足", "④単騎逃げで浮上", "⑤展開次第で崩れる上位評価馬", "②スローで浮上", "③ハイで浮上", "①展開に左右されにくい安定型", "⑥複数の展開で厳しい"], "その他")
    return d


# ------------------------------------------------------------------ 波乱度（p3_13.upset_stage と同じ特徴・市場の情報は使わない）
def upset_feats(d, axcol, zcol, p1col):
    d = d.copy(); g = d.groupby("rid")
    R = g.agg(n=("n_run", "first"), cls=("cls", "first"), wet=("wet_now", "first"), turf=("turf", "first"), ent=("pace_ent", "first"),
              pz=("pace_pred", "first"), n_lead=("n_lead", "first"))
    srt = lambda s, k: np.sort(s.values)[::-1][k] if len(s) > k else np.nan
    R["h7_gap"] = g[zcol].apply(lambda s: srt(s, 0) - srt(s, 1))
    R["goal_gap13"] = g.goal_SC.apply(lambda s: np.sort(s.values)[2] - np.sort(s.values)[0])
    R["spl_max"] = g[p1col].max()
    if "r1" not in d:
        for k in (1, 2, 3): d[f"r{k}"] = g[f"sc_goal_{k}"].rank(method="first")
    d["rSC"] = g.goal_SC.rank(method="first")
    d["h7ax"] = g[axcol].rank(ascending=False, method="first") == 1
    d["spl1"] = g[p1col].rank(ascending=False, method="first") == 1
    ax = d[d.h7ax].set_index("rid")
    R["dis_spl"] = ~ax.spl1.reindex(R.index).fillna(False).astype(bool); R["dis_sim"] = (ax.rSC.reindex(R.index) > 2)
    top3 = d[g[axcol].rank(ascending=False, method="first") <= 3]
    R["vol"] = top3.assign(v=top3[["r1", "r2", "r3"]].max(1) - top3[["r1", "r2", "r3"]].min(1)).groupby("rid").v.mean()
    R["low_exp"] = g.n_hist.apply(lambda s: (s.fillna(0) < 3).mean())
    return R


def upset_predict(um, R):
    X = R[um["feats"]].astype(float); Z = ((X - np.array(um["mu"])) / np.array(um["sd"])).fillna(0).values
    out = pd.DataFrame(index=R.index)
    for k, m in um["models"].items(): out[k] = 1 / (1 + np.exp(-(Z @ np.array(m["coef"]) + m["b"])))
    if "tier_q" in um:
        q = um["tier_q"]; out["tier"] = np.where(out.U2 < q[0], "低波乱", np.where(out.U2 < q[1], "中波乱", "高波乱"))
    return out


# ------------------------------------------------------------------ 予想時点の過去走（s1_build13.build_hist と同じ読み方・対象馬だけ）
def hist_for(hids, before, R):
    rows = []
    for hid in hids:
        f = BASE / "cache" / "horse_full_history" / f"{hid}.json"
        try: H = json.loads(f.read_text(encoding="utf-8"))
        except Exception: continue
        for r in H if isinstance(H, list) else []:
            try: dt = pd.Timestamp(r["date_raw"].replace("/", "-"))
            except Exception: continue
            if dt >= before: continue
            dr = r.get("dist_raw") or ""
            if dr[:1] not in ("芝", "ダ"): continue
            ven = next((v for v in B.JRA if v in (r.get("kaisan") or "")), "地方")
            cs = [int(x) for x in re.findall(r"\d+", r.get("corner") or "")]
            pc = re.findall(r"[\d.]+", r.get("pace") or "")
            rows.append(dict(hid=hid, dt=dt, venue=ven, surf=dr[:1], dist=B.num(re.sub(r"\D", "", dr)),
                             field=B.num(r.get("field")), fin=B.num(r.get("pos_raw")), num=B.num(r.get("num")),
                             frame=B.num(r.get("frame")), track=(r.get("track") or "")[:1], jockey=r.get("jockey", ""),
                             l3f=B.num(r.get("last3f")), time=B.tsec(r.get("time")), margin=B.num(r.get("margin")),
                             ncorner=len(cs), cf=cs[0] if cs else np.nan, c3=cs[-2] if len(cs) >= 2 else np.nan,
                             c4=cs[-1] if cs else np.nan, pace1=B.num(pc[0]) if len(pc) == 2 else np.nan,
                             pace2=B.num(pc[1]) if len(pc) == 2 else np.nan, race=r.get("race_raw", "")))
    cols = ["hid", "dt", "venue", "surf", "dist", "field", "fin", "num", "frame", "track", "jockey", "l3f", "time", "margin", "ncorner", "cf", "c3", "c4", "pace1", "pace2", "race"]
    H = pd.DataFrame(rows, columns=cols).drop_duplicates(["hid", "dt"])
    Rs = R[R.started].copy(); Rs["t600"] = Rs.time - Rs.l3f
    Rs["gap600"] = Rs.t600 - Rs.groupby("rid").t600.transform("min"); Rs["l3r"] = Rs.l3f_rank
    H = H.merge(Rs[["hid", "dt", "rid", "l3r", "n_run", "gap600", "cls", "odds", "pop"]], on=["hid", "dt"], how="left")
    n = H.field.clip(lower=2)
    for c in ("cf", "c3", "c4"): H[c + "n"] = (H[c] - 1) / (n - 1)
    H["finn"] = (H.fin - 1) / (n - 1)
    H["l3rn"] = (H.l3r - 1) / (H.n_run.clip(lower=2) - 1)
    return H.sort_values(["hid", "dt"]).reset_index(drop=True)


def m5_feats(E, R, before):
    """p3_13.prep の『過去5走の平均（秒）』: 上がり（レース平均との差）・走破（同）・600m地点差（先頭との差）"""
    R = R[(pd.to_datetime(R.dt) < before) & R.l3f.between(30, 45) & R.time.notna()].copy()
    gr = R.groupby("rid")
    R["l3dev"] = R.l3f - gr.l3f.transform("mean"); R["goal"] = R.time - gr.time.transform("mean")
    R["t6"] = R.time - R.l3f; R["gaps"] = (R.t6 - R.groupby("rid").t6.transform("min")).clip(upper=5)
    R = R[R.hid.isin(set(E.hid))].sort_values(["hid", "dt"])
    last = R.groupby("hid").tail(5).groupby("hid")[["l3dev", "goal", "gaps"]].mean()
    last.columns = ["l3dev_m5", "goal_m5", "gaps_m5"]
    return E.merge(last, left_on="hid", right_index=True, how="left")


def build(E, models, R):
    """E: 1行=1頭（rid, dt, venue, surf, dist, cls, track, n_run, num, frame, horse, hid, jockey ＋ H7・SPL の列）→ SIM1 の全予測"""
    d0 = pd.Timestamp(E.dt.iloc[0])
    H = hist_for(sorted(set(E.hid.astype(str))), d0, R)
    G = {h: g.sort_values("dt", ascending=False) for h, g in H.groupby("hid")}
    curve = {int(k): v for k, v in models["adv_curve"].items()}
    rows = []
    for r in E.itertuples(index=False):
        P = G.get(str(r.hid), H.iloc[:0])
        f = B.feats_one(P, r, curve); f.update(rid=r.rid, num=int(r.num)); rows.append(f)
    T = E.merge(pd.DataFrame(rows), on=["rid", "num"], how="left")
    T = add_relative(T)
    pm = models["位置"]
    T["p_cf_C"] = tree_predict(pm["cf"], T); T["p_c3_C"] = tree_predict(pm["c3"], T); T["p_c4_C"] = tree_predict(pm["c4"], T)
    T["p_gap600_C"] = tree_predict(pm["gap600"], T); T["p_l3_C"] = tree_predict(pm["l3"], T)
    T = m5_feats(T, R, d0)
    ph = {k: [phys(v, s)[k] for v, s in zip(T.venue, T.surf)] for k in ("straight", "elev", "slope_goal")}
    for k, v in ph.items(): T[k] = pd.to_numeric(pd.Series(v, index=T.index), errors="coerce")
    Rr = pace_predict(models["ペース"], race_feats(T))
    T = add_horse(T, Rr)
    S = scenario_predict(models["ゴール"], T); T = pd.concat([T, S], axis=1)
    T = classes(T, "ax:H7")
    g = T.groupby("rid")
    T["pc_cf_r"] = g.p_cf_C.rank(method="first").astype(int); T["pc_c3_r"] = g.p_c3_C.rank(method="first").astype(int)
    T["pc4r"] = g.p_c4_C.rank(method="first").astype(int); T["pl3r"] = g.p_l3_C.rank(ascending=False, method="first").astype(int)
    T["gap600_r"] = g.gap_SC.rank(method="first").astype(int)
    T["Q2"] = (T.pc4r <= np.ceil(0.4 * T.n_run)) & (T.pl3r <= np.ceil(0.25 * T.n_run))
    T["Q1"] = (T.pc4r <= 6) & (T.pl3r <= 3)
    U = upset_predict(models["波乱度"], upset_feats(T, "ax:H7", "ax:H7", "p1:SPL"))
    return T, Rr, U, H


def q2_limits(n):
    return int(math.ceil(0.4 * n)), int(math.ceil(0.25 * n))
