"""SIM2 の本番計算（numpy・pandas だけで動く。LightGBM は不要）。学習済みモデルは hs_ops/sim2_models/（sim2_fit.py が作る）。
  - SIM1-V3: 本番 SIM1 と同じ build() に、4角・上がりの近走平均を 0.7^i 加重の全過去走平均へ置き換えて（第15次 V3 の定義）V3 のモデルを当てる
  - SIM2-M5（前半の消耗・残存余力）・SIM2-M6（M5＋調教評価・短評）: V3 の上がり予測に残差の予測を足す（第17次 時系列修正版）
  - T1（最終追い切り時計）・U1（うましる記事評価）: 重賞で、うましるの記事が取れたときだけ（研究用の参考）
特徴量の定義は research/next_gen/v17/s2_build17.py と同じ。違い（本番の事情）は MANUAL に書く:
  ・前半の消耗の「過去の上がりのレース平均との差」は、全出走馬の表（runs.pkl・週次で更新）のレース平均で計算する（研究は hist.pkl の登録馬の平均）
  ・過去の上がり予測残差（res_m）は第17次の時系列外の予測がある走（2025後半〜2026-12-13）のみ
"""
import json, re
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent; MD = HERE / "sim2_models"
import sim1_core as C  # noqa: E402
B = C.B
RANKS = {"A": 3, "B": 2, "C": 1, "D": 0}
NG13 = BASE / "research/next_gen/v13/ckpt"
_CACHE = {}


def _hist13():
    """研究の過去走表（自作のチェックポイント）。上がりの差はその表の中のレース平均との差（学習時の定義）"""
    if "h13" not in _CACHE:
        H = pd.read_pickle(NG13 / "hist.pkl"); H["hid"] = H.hid.astype(str); H["dt"] = pd.to_datetime(H.dt)
        H["l3f"] = pd.to_numeric(H.l3f, errors="coerce"); H["l3dev"] = H.l3f - H.groupby("rid").l3f.transform("mean")
        _CACHE["h13"] = H[["hid", "dt", "l3dev"]].drop_duplicates(["hid", "dt"])
    return _CACHE["h13"]


def load():
    if "m" not in _CACHE:
        _CACHE["m"] = json.loads((MD / "sim2_models.json").read_text(encoding="utf-8"))
        _CACHE["v3"] = json.loads((MD / "sim1_models_V3.json").read_text(encoding="utf-8"))
        _CACHE["st"] = json.loads((MD / "sim2_static.json").read_text(encoding="utf-8"))
        r = pd.read_csv(MD / "res_hist.csv.gz", dtype={"hid": str}, parse_dates=["dt"]).sort_values("dt")
        _CACHE["res"] = {h: g for h, g in r.groupby("hid")}
    return _CACHE["m"], _CACHE["v3"], _CACHE["st"], _CACHE["res"]


def wmean(vals):
    v = np.asarray(vals, float); v = v[np.isfinite(v)]
    if len(v) == 0: return np.nan
    w = 0.7 ** np.arange(len(v)); return float((v * w).sum() / w.sum())


def build_v3(E, R):
    """C.build と同じ手順。V3 の2つの入力だけ置き換える（他は SIM1-V0 と同じ）"""
    _, MV3, _, _ = load()
    of, om = B.feats_one, C.m5_feats

    def f1(P, r, curve):
        f = of(P, r, curve)
        if len(P): f["c4n_mean5"] = wmean(P.c4n.values)          # P は予想日より前の全過去走（新しい順）
        return f

    def m5(E_, R_, before):
        out = om(E_, R_, before)
        Rv = R_[(pd.to_datetime(R_.dt) < before) & R_.l3f.between(30, 45) & R_.time.notna()].copy()
        Rv["l3dev"] = Rv.l3f - Rv.groupby("rid").l3f.transform("mean"); Rv = Rv.sort_values("dt", ascending=False)
        G = {h: g.l3dev.values for h, g in Rv[Rv.hid.isin(set(out.hid))].groupby("hid")}
        out["l3dev_m5_V0"] = out.l3dev_m5; out["l3dev_m5"] = [wmean(G.get(h, [])) for h in out.hid]
        return out
    B.feats_one, C.m5_feats = f1, m5
    try:
        return C.build(E, MV3, R)
    finally:
        B.feats_one, C.m5_feats = of, om


def train_history(cache_file=None):
    """調教評価の履歴（cache/race_result × cache/netkeiba_training）。作り直しは race_result が増えたときだけ（週次の取り込み後）"""
    cache_file = Path(cache_file or HERE / "cache" / "sim2_train_hist.pkl"); cache_file.parent.mkdir(exist_ok=True)
    rr = BASE / "cache" / "race_result"; newest = max((p.stat().st_mtime for p in rr.glob("*.json")), default=0)
    if cache_file.exists() and cache_file.stat().st_mtime >= newest:
        return pd.read_pickle(cache_file)                 # 自作のキャッシュ
    _, _, st, _ = load(); c2cat = {w: k for k, v in st["CAT"].items() for w in v.split()}
    rows = []
    for fp in sorted(rr.glob("*.json")):
        tp = BASE / "cache/netkeiba_training" / fp.name
        if not tp.exists(): continue
        try: d = json.loads(fp.read_text()); t = json.loads(tp.read_text())
        except Exception: continue
        m = re.match(r"(\d+)年(\d+)月(\d+)日", d.get("date", ""))
        if not m or not t: continue
        dt = pd.Timestamp(int(m[1]), int(m[2]), int(m[3]))
        for e in d.get("entries", []):
            x = t.get(e.get("horse_name"))
            if not x: continue
            try: fin = int(e.get("rank"))
            except (TypeError, ValueError): fin = np.nan
            rows.append(dict(hid=str(e.get("horse_id")), dt=dt, rid=fp.stem, trk=RANKS.get(x.get("rank")), cm=x.get("comment", ""), fin=fin, pop=e.get("popularity")))
    TH = pd.DataFrame(rows).sort_values("dt"); TH["cat"] = TH.cm.map(c2cat).fillna("中立")
    TH["good"] = (TH.fin <= 3) | (TH.fin <= pd.to_numeric(TH["pop"], errors="coerce") - 3); TH["bad"] = TH.fin >= pd.to_numeric(TH["pop"], errors="coerce") + 3
    TH.to_pickle(cache_file); return TH


def sim2_feats(T, H, R, tr_today, d, TH):
    """T: build_v3 の出力（1行=1頭）。H: build の過去走。tr_today: {馬番: {rank, comment}}。d: 予想日"""
    _, _, st, RG = load(); d0 = pd.Timestamp(d)
    c2cat = {w: k for k, v in st["CAT"].items() for w in v.split()}; c2sub = {w: k for k, v in st["SUB"].items() for w in v.split()}
    TH = TH[TH.dt < d0]; TG = {h: g for h, g in TH[TH.hid.isin(set(T.hid.astype(str)))].groupby("hid")}
    rows = []
    for r in T.itertuples(index=False):
        h = str(r.hid); o = {}
        g = TG.get(h)
        if g is not None and len(g):
            rr = g.trk.dropna()
            o.update(tr_prev=rr.iloc[-1] if len(rr) else np.nan, tr_m3=rr.tail(3).mean() if len(rr) else np.nan, tr_m5=rr.tail(5).mean() if len(rr) else np.nan,
                     tr_max=rr.max() if len(rr) else np.nan, tr_n=len(rr))
            gg = g[g.good].trk.dropna(); bb = g[g.bad].trk.dropna()
            o.update(tr_good_m=gg.mean() if len(gg) else np.nan, tr_bad_m=bb.mean() if len(bb) else np.nan, tr_good_n=len(gg))
            gc = g[g.good].cat; o["good_cat_up"] = (gc == "上昇").mean() if len(gc) else np.nan; o["prev_cat"] = g.cat.iloc[-1]
        q = RG.get(h)
        if q is not None:
            p = q[q.dt < d0].res_l3; o["res_m"] = p.tail(5).mean() if len(p) else np.nan; o["res_n"] = len(p)
        t = tr_today.get(int(r.num)) or {}
        o["tr_now"] = RANKS.get(t.get("rank")); o["tcomment"] = t.get("comment") or ""
        rows.append(o)
    T = T.join(pd.DataFrame(rows, index=T.index))
    for c in ("prev_cat", "tr_good_m", "tr_bad_m", "tr_prev", "tr_m3", "tr_m5", "tr_max"):
        if c not in T: T[c] = np.nan
    T["cat"] = T.tcomment.map(c2cat).fillna("中立"); T["sub"] = T.tcomment.map(c2sub).fillna("")
    for k in ("上昇", "平行", "好調", "不安"): T[f"cat_{k}"] = (T.cat == k).astype(float)
    for k in st["SUB"]: T[f"sub_{k}"] = (T["sub"] == k).astype(float)
    for a, b in (("prev", "tr_prev"), ("m3", "tr_m3"), ("m5", "tr_m5"), ("max", "tr_max"), ("good", "tr_good_m"), ("bad", "tr_bad_m")):
        T[f"tr_d_{a}"] = T.tr_now - T[b]
    T["tr_same_as_good"] = np.where(T.tr_good_m.notna(), (T.tr_now >= T.tr_good_m.round()).astype(float), np.nan)
    T["rest_x_tr"] = (T.days >= 90).astype(float) * T.tr_now
    TH2 = TH.dropna(subset=["fin"]).copy(); TH2["t3"] = (TH2.fin <= 3).astype(float); br = TH2.t3.mean() if len(TH2) else np.nan
    cmg = TH2.groupby("cm").t3.agg(["sum", "count"])
    T["cm_rate"] = [((cmg.loc[c, "sum"] + 30 * br) / (cmg.loc[c, "count"] + 30)) if c in cmg.index else np.nan for c in T.tcomment]
    for k in ("上昇", "平行", "好調", "不安"): T[f"prev_{k}"] = (T.prev_cat == k).astype(float).where(T.prev_cat.notna())
    T["up2"] = ((T.cat == "上昇") & (T.prev_cat == "上昇")).astype(float)
    # 前半の消耗・残存余力（予想日より前の過去走）
    Hs = H.copy(); Hs["hid"] = Hs.hid.astype(str); Hs["dt"] = pd.to_datetime(Hs.dt)
    Rm = R[R.started & R.l3f.notna()].copy(); Rm["l3m"] = Rm.groupby("rid").l3f.transform("mean"); Rm["hid"] = Rm.hid.astype(str)
    Hs = Hs.merge(Rm[["hid", "dt", "l3m"]].assign(dt=lambda x: pd.to_datetime(x.dt)).drop_duplicates(["hid", "dt"]), on=["hid", "dt"], how="left")
    Hs["l3dev"] = pd.to_numeric(Hs.l3f, errors="coerce") - Hs.l3m
    # 学習時の定義（研究の過去走表 v13/ckpt/hist.pkl の中でのレース平均との差）がある走はその値を優先する
    hp = NG13 / "hist.pkl"
    if hp.exists():
        HR = _hist13()
        HR = HR[HR.hid.isin(set(Hs.hid))][["hid", "dt", "l3dev"]].rename(columns={"l3dev": "l3dev13"})
        Hs = Hs.merge(HR, on=["hid", "dt"], how="left"); Hs["l3dev_src"] = np.where(Hs.l3dev13.notna(), "研究表", np.where(Hs.l3dev.notna(), "全出走馬の平均", ""))
        Hs["l3dev"] = Hs.l3dev13.where(Hs.l3dev13.notna(), Hs.l3dev)
    Hs["pdiff"] = pd.to_numeric(Hs.pace1, errors="coerce") - pd.to_numeric(Hs.pace2, errors="coerce")
    med = st["pz_median"]

    def pzmed(s, ds):
        for m in med:
            if m["surf"] == s and m["lo"] < ds <= m["hi"]: return m["med"]
        return np.nan
    Hs["pz"] = Hs.pdiff - [pzmed(s, ds) for s, ds in zip(Hs.surf, Hs.dist)]
    Hs["wet"] = Hs.track.astype(str).str[:1].isin(["重", "不"])
    if "c4n" not in Hs: Hs["c4n"] = (Hs.c4 - 1) / (Hs.field - 1).clip(lower=1)
    if "cfn" not in Hs: Hs["cfn"] = (Hs.cf - 1) / (Hs.field - 1).clip(lower=1)
    if "finn" not in Hs: Hs["finn"] = (Hs.fin - 1) / (Hs.field - 1).clip(lower=1)
    HG = {h: g.sort_values("dt") for h, g in Hs[Hs.dt < d0].groupby("hid")}

    def stamina(h, dist):
        g = HG.get(h)
        if g is None: return {}
        p = g[g.l3dev.notna()].tail(10)
        if not len(p): return {}
        fr = p[p.c4n <= 0.33]; hp = p[p.pz <= -1.0]; hpf = p[(p.pz <= -1.0) & (p.cfn <= 0.33)]; wt = p[p.wet]; sd = p[(p.dist - dist).abs() <= 200]
        w = 0.7 ** np.arange(len(p))[::-1]
        return dict(st_l3_front=fr.l3dev.mean() if len(fr) else np.nan, st_n_front=len(fr), st_l3_hp=hp.l3dev.mean() if len(hp) else np.nan,
                    st_l3_hpfront=hpf.l3dev.mean() if len(hpf) else np.nan, st_n_hpfront=len(hpf), st_l3_wet=wt.l3dev.mean() if len(wt) else np.nan,
                    st_l3_sd=sd.l3dev.mean() if len(sd) else np.nan, st_fade=(p.c4n - p.finn).mean(), st_l3_w=(p.l3dev.values * w).sum() / w.sum())
    T = T.join(pd.DataFrame([stamina(str(h), ds) for h, ds in zip(T.hid, T.dist)], index=T.index))
    for c in ("st_l3_front", "st_l3_hpfront", "st_l3_wet", "st_l3_w"):
        if c not in T: T[c] = np.nan
    T["l3P"] = T.l3_SC; T["gapP"] = T.gap_SC; T["goalP"] = T.goal_SC
    T["hp_prob"] = T.pS3_3; T["front_pred"] = T.p_cf_C; T["fwd_need"] = T.dev_pos
    T["hp_x_front"] = T.hp_prob * (0.5 - T.front_pred); T["hp_x_fwd"] = T.hp_prob * (-T.fwd_need); T["out_x_front"] = T.num_rel * (0.5 - T.front_pred)
    T["hpfront_gap"] = T.st_l3_hpfront - T.st_l3_w; T["front_gap"] = T.st_l3_front - T.st_l3_w
    T["wet_gap"] = np.where(T.wet_now > 0, T.st_l3_wet - T.st_l3_w, np.nan)
    return T


def predict_m56(T):
    M, _, _, _ = load()
    for nm in ("M5", "M6"):
        T[f"r_{nm}"] = C.tree_predict(M[nm], T); T[f"l3_{nm}"] = T.l3P + T[f"r_{nm}"]; T[f"g_{nm}"] = T.gapP + T[f"l3_{nm}"]
    return T


def predict_tu(T, X):
    """X: うましるの調教特徴（num ごと・research/next_gen/v17 と同じ定義）。無い列は欠損（0 で埋めない＝標準化後に 0＝平均として扱うのは研究と同じ）"""
    M, _, _, _ = load(); T = T.merge(X, on="num", how="left")
    for k in ("T1", "U1"):
        m = M[k]; Z = np.nan_to_num((T.reindex(columns=m["features"]).to_numpy(float) - np.array(m["mu"])) / np.array(m["sd"]))
        T[f"r_{k}"] = Z @ np.array(m["b"]) + m["c"]; T[f"l3_{k}"] = T.l3_M6 + T[f"r_{k}"]; T[f"g_{k}"] = T.gapP + T[f"l3_{k}"]
    return T
