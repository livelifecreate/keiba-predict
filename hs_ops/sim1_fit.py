"""SIM1（第13次 フェーズ2・3）の学習済みモデルを、研究時と同じデータ・同じ設定で作り直して書き出す（1回だけ実行・係数は変えない）。

  研究用の仮想環境（lightgbm・scikit-learn 入り）で実行する:
    cd research/next_gen/v13 && source .py.env && $PY ../../../hs_ops/sim1_fit.py
  出力: hs_ops/sim1_models.json（木は LightGBM の dump、線形モデルは係数）。本番は numpy だけで計算する（sim1_core.py）。
  確認: 作り直したモデルの予測が、研究時に保存した予測（v13/ckpt の pred.pkl・p3_race.pkl・p3_goal.pkl・p3_upset.pkl）と一致すること。

中身（すべて第13次の定義のまま）
  位置（SIM1-C・学習〜2025-06）: 最初のコーナー・3角・4角の位置、残り600m地点の先頭差（秒/1000m）、上がり3位以内の確率
  ペース（3区分・学習〜2025-06）: 基準ラップ（芝ダ×距離の中央値＋クラス・馬場の補正）からのずれ → スロー/平均/ハイの確率、ずれ（秒）の予測
  ゴール（T5・学習 2025-07〜12）: 600m地点差（秒）と上がり3F（レース平均との差・秒）。ペース3区分それぞれに固定して予測し、確率で加重平均（シナリオ統合）
  波乱度（市場なし・学習 2025-07〜12）: U1〜U4 のロジスティック、段階（U2 の 2025後半の三分位）"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

BASE = Path(__file__).resolve().parents[1]; V13 = BASE / "research" / "next_gen" / "v13"
sys.path[:0] = [str(V13), str(V13 / "b")]
import s2_models13 as S2            # noqa: E402
import p3_13 as P3                  # noqa: E402
from sklearn.linear_model import LogisticRegression, Ridge   # noqa: E402

OUT = Path(__file__).resolve().parent / "sim1_models.json"
CK = V13 / "ckpt"


def dump(M):
    js = M.booster_.dump_model()
    return dict(kind="binary" if js.get("objective", "").startswith("binary") else "reg", features=js["feature_names"],
                trees=[t["tree_structure"] for t in js["tree_info"]])


def check(name, a, b):
    a = np.asarray(a, float); b = np.asarray(b, float); m = np.isfinite(a) & np.isfinite(b)
    d = np.abs(a[m] - b[m]).max() if m.any() else np.nan
    print(f"  {name}: 一致の確認 最大差 {d:.2e}（{m.sum()}件）"); assert d < 1e-6, name
    return float(d)


def main():
    import sim1_core as C
    # 読み込む pickle はすべてこのシステム自身が作ったチェックポイント（外部由来ではない）
    out = dict(版="SIM1-v13 (第13次 フェーズ2 SIM1-C・フェーズ3 ペース3区分・T5 シナリオ統合・波乱度 U1〜U4)", 確認={})
    # ---------------- 位置（s2_models13.main と同じ）
    T = pd.read_pickle(CK / "target.pkl"); T = T[T.n_run >= 5].copy()
    H = pd.read_pickle(CK / "hist.pkl")[["hid", "dt", "track"]].rename(columns={"track": "track_h"})
    T = T.merge(H, on=["hid", "dt"], how="left")
    T["track_h"] = T.groupby("rid").track_h.transform(lambda s: s.mode().iloc[0] if s.notna().any() else "")
    T["track"] = T.track_h
    T = S2.add_relative(T); fit = T.dt <= S2.FIT_END
    P = pd.read_pickle(CK / "pred.pkl")
    pos = {}
    for key, cols, y, prm, ref in (("cf", S2.C_POS, "y_cfn", S2.P_REG, "p_cf_C"), ("c3", S2.C_POS, "y_c3n", S2.P_REG, "p_c3_C"),
                                   ("c4", S2.C_POS, "y_c4n", S2.P_REG, "p_c4_C"),
                                   ("gap600", S2.C_POS + ["gap600_mean5", "l3rn_mean5"], "y_gap600", S2.P_REG, "p_gap600_C"),
                                   ("l3", S2.C_L3, "y_l3top3", S2.P_CLS, "p_l3_C")):
        p, M = S2.fit_pred(T, cols, y, prm, fit)
        mrg = T[["rid", "num"]].assign(_p=p).merge(P[["rid", "num", ref]], on=["rid", "num"])
        out["確認"][f"位置 {key}"] = check(f"位置 {key}", mrg._p, mrg[ref])
        pos[key] = dump(M)
        out["確認"][f"位置 {key} numpy"] = check(f"位置 {key}（numpy で再計算）", C.tree_predict(pos[key], T), p)
    out["位置"] = pos
    out["adv_curve"] = json.loads((CK / "adv_curve.json").read_text())
    # ---------------- ペース（p3_13.pace_stage と同じ）
    T = pd.read_pickle(CK / "p3_prep.pkl")
    R = P3.race_feats(T); fit = (R.dt <= P3.FIT_END) & R.pace_diff.notna()
    key = R.surf + R.dist.astype(int).astype(str)
    med = R[fit].groupby(key[fit]).pace_diff.median(); smed = R[fit].groupby(R.surf[fit]).pace_diff.median()
    R["course_base"] = key.map(med).fillna(R.surf.map(smed))
    X0 = np.c_[R.cls.clip(2, 5) - 2, R.wet_now]
    rg = Ridge(alpha=1.0).fit(X0[fit], (R.pace_diff - R.course_base)[fit])
    R["base"] = R.course_base + rg.predict(X0); R["pace_res"] = R.pace_diff - R.base
    q3 = np.nanquantile(R.pace_res[fit], [1 / 3, 2 / 3])
    R["S3"] = np.where(R.pace_res.isna(), np.nan, 3 - np.searchsorted(q3, R.pace_res.fillna(0)))
    Xf = R[P3.RACE_F].astype(float); mu, sd = Xf[fit].mean(), Xf[fit].std().replace(0, 1)
    Z = ((Xf - mu) / sd).fillna(0).values
    m3 = LogisticRegression(C=0.5, max_iter=3000).fit(Z[fit], R.S3[fit].astype(int))
    rr = Ridge(alpha=1.0).fit(Z[fit], R.pace_res[fit])
    zc = R[fit].groupby("S3").pace_res.mean().to_dict()
    pace = dict(course_med=med.to_dict(), surf_med=smed.to_dict(), base_ridge=dict(coef=rg.coef_.tolist(), b=float(rg.intercept_)),
                feats=P3.RACE_F, mu=mu.tolist(), sd=sd.tolist(), cls3=[int(c) for c in m3.classes_], logit_coef=m3.coef_.tolist(), logit_b=m3.intercept_.tolist(),
                res_coef=rr.coef_.tolist(), res_b=float(rr.intercept_), q3=list(q3), s3_mean={int(k): float(v) for k, v in zc.items()},
                説明="pS3_1=スロー・pS3_2=平均・pS3_3=ハイ。pace_pred=基準からのずれ（秒・プラスがスロー）")
    Rr = pd.read_pickle(CK / "p3_race.pkl")
    pp = C.pace_predict(pace, R)
    for k in (1, 2, 3): out["確認"][f"ペース pS3_{k}"] = check(f"ペース pS3_{k}", pp[f"pS3_{k}"], Rr.loc[R.index, f"pS3_{k}"])
    out["確認"]["ペース pace_pred"] = check("ペース ずれの予測", pp.pace_pred, Rr.loc[R.index, "pace_pred"])
    out["ペース"] = pace
    # ---------------- ゴール T5（p3_13.goal_stage と同じ。乱数の分割も研究時と同じ順で引く）
    T = P3.add_horse(T, Rr); tr = T.per == "2025後半"
    rng = np.random.default_rng(13); rids = T.loc[tr, "rid"].unique()
    for _ in ("T1", "T2", "T3", "T4"): rng.integers(0, 5, len(rids))
    fold = dict(zip(rids, rng.integers(0, 5, len(rids)))); f = T.rid.map(fold)
    cols = P3.FS["T5"]; oof = pd.Series(np.nan, index=T.index)
    for k in range(5):
        a = tr & (f != k); b = tr & (f == k); oof[b] = P3.lgbm(T[a], cols, "y_gaps").predict(T.loc[b, cols])
    Mg5 = P3.lgbm(T[tr], cols, "y_gaps")
    Ml5 = P3.lgbm(T[tr].assign(gap_T5=oof[tr]), cols + ["gap_T5"], "y_l3dev")
    G = pd.read_pickle(CK / "p3_goal.pkl")
    goal = dict(gap=dump(Mg5), l3=dump(Ml5), feats=cols, s3_mean=pace["s3_mean"])
    sc = C.scenario_predict(goal, T)
    for k in (1, 2, 3): out["確認"][f"ゴール sc_goal_{k}"] = check(f"ゴール シナリオ{k}", sc[f"sc_goal_{k}"], G.loc[T.index, f"sc_goal_{k}"])
    out["確認"]["ゴール goal_SC"] = check("ゴール シナリオ統合", sc.goal_SC, G.loc[T.index, "goal_SC"])
    out["ゴール"] = goal
    # ---------------- 波乱度（p3_13.upset_stage と同じ・市場なしのモデルだけ）
    d = pd.read_pickle(CK / "p3_scen.pkl")
    PAY = pd.read_pickle(BASE / "research" / "next_gen" / "v7" / "ckpt" / "pay.pkl")
    d = d[d.rid.isin(PAY.keys()) & d["s:BL50"].notna()].copy(); d = d[d.groupby("rid").hid.transform("size") == d.n_run]
    U = pd.read_pickle(CK / "p3_upset.pkl")
    F = ["ent", "pz", "n_lead", "h7_gap", "goal_gap13", "spl_max", "dis_spl", "dis_sim", "vol", "low_exp", "wet", "n", "turf"]
    Rf = C.upset_feats(d.rename(columns={"z:BL50": "zax"}), axcol="s:BL50", zcol="zax", p1col="p1")
    Rf = Rf.loc[U.index]
    trm = U.per == "2025後半"; up = dict(feats=F, models={})
    X = Rf[F].astype(float); mu, sd = X[trm].mean(), X[trm].std().replace(0, 1); Zu = ((X - mu) / sd).fillna(0)
    for k in ("U1", "U2", "U3", "U4"):
        m = LogisticRegression(C=0.5, max_iter=3000).fit(Zu[trm], U[k][trm].astype(int))
        up["models"][k] = dict(coef=m.coef_[0].tolist(), b=float(m.intercept_[0]))
    up["mu"] = mu.tolist(); up["sd"] = sd.tolist()
    pu = C.upset_predict(up, Rf)
    out["確認"]["波乱度 U2"] = check("波乱度 U2 の確率", pu.U2, U.p_up)
    q = np.quantile(pu.U2[trm.values], [1 / 3, 2 / 3]); up["tier_q"] = q.tolist()
    t = np.where(pu.U2 < q[0], "低波乱", np.where(pu.U2 < q[1], "中波乱", "高波乱")); assert (t == U.tier.values).all(); print("  波乱度の段階: 一致")
    up["参考実績"] = {tt: dict(R数=int(((U.per == "2026") & (U.tier == tt)).sum()), 三連複1万円以上=float(U.U4[(U.per == "2026") & (U.tier == tt)].mean())) for tt in ("低波乱", "中波乱", "高波乱")}
    out["波乱度"] = up
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"→ {OUT}（{OUT.stat().st_size / 1e6:.1f}MB）")


if __name__ == "__main__":
    main()
