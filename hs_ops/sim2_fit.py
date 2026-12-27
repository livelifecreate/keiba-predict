"""SIM2（第17次 時系列修正版）の学習済みモデルを作る（研究用の仮想環境で1回だけ実行。本番の予想のたびには動かさない）。
  cd research/next_gen/v13 && source .py.env && $PY ../../../hs_ops/sim2_fit.py

作るもの（hs_ops/sim2_models/）
  sim1_models_V3.json … SIM1-V3（第15次 v15/v3sim/V3 の学習データで、本番 SIM1 と同じ手順で作り直し・研究時の予測と一致を確認）
  sim2_models.json    … M5・M6 の残差モデル（第16次の設定・第17次の基礎 base17_wf の 2025後半で学習）を木の形で、T1・U1 のリッジ係数
  sim2_static.json    … 予測に使う固定の表（ペースの基準値＝2025-07 より前の芝ダ×距離帯の中央値・短評の分類）
  res_hist.csv.gz     … 過去の上がり予測残差（第17次の時系列外の予測がある走のみ・res_m の計算に使う）
確認: M5・M6 は numpy で計算した値が LightGBM・第17次の保存値（ckpt/sim2_wf.pkl）と一致すること（差 1e-9 未満でなければ止まる）。
"""
import ast, json, re, sys
from pathlib import Path
import numpy as np, pandas as pd, lightgbm as lgb

HERE = Path(__file__).resolve().parent; BASE = HERE.parent; NG = BASE / "research/next_gen"; OUT = HERE / "sim2_models"; OUT.mkdir(exist_ok=True)
sys.path[:0] = [str(HERE)]
import sim1_core as C  # noqa: E402
import sim1_fit as F   # noqa: E402

PRM = dict(objective="regression_l1", num_leaves=7, min_data_in_leaf=200, learning_rate=0.05, n_estimators=200, verbose=-1, random_state=16)


def feature_sets():
    src = (NG / "v16/s3_sim2_16.py").read_text(encoding="utf-8"); ns = {}
    exec(src[src.index("CAL = "):src.index("FS = ")], ns)        # 第16次の特徴量の一覧（コードのその部分をそのまま使う）
    return ns["F5"], ns["F6"]


def main():
    # ---- 1) SIM1-V3
    if "--skip-v3" not in sys.argv: F.CK = NG / "v15/v3sim/V3"; F.OUT = OUT / "sim1_models_V3.json"; F.main()
    # ---- 2) M5・M6
    F5, F6 = feature_sets()
    G = pd.read_pickle(NG / "v17/ckpt/base17_wf.pkl")            # 第17次が作った研究用ファイル（自作）
    for k in ("上昇", "平行", "好調", "不安"): G[f"prev_{k}"] = (G.prev_cat == k).astype(float).where(G.prev_cat.notna())
    G["up2"] = ((G.cat == "上昇") & (G.prev_cat == "上昇")).astype(float)
    tr = (G.per == "2025後半") & G.res_l3.notna()
    E = pd.read_pickle(NG / "v17/ckpt/sim2_wf.pkl"); E["rid"] = E.rid.astype(str)
    models, chk = {}, {}
    for nm, cols, ref in (("M5", F5, "l3_M5 前半の消耗・残存余力"), ("M6", F6, "l3_M6 調教＋消耗")):
        M = lgb.LGBMRegressor(**PRM).fit(G.loc[tr, cols], G.loc[tr, "res_l3"])
        d = F.dump(M); models[nm] = d
        a = M.predict(E[cols]); b = C.tree_predict(d, E); c = (E[ref] - E.l3P).values           # 保存値の残差 = 上がり予測 − V3 の上がり予測
        chk[nm] = dict(numpy_vs_lightgbm=float(np.abs(a - b).max()), numpy_vs_第17次保存値=float(np.nanmax(np.abs(b - c))), 件数=len(E))
        print(nm, chk[nm]); assert chk[nm]["numpy_vs_lightgbm"] < 1e-9 and chk[nm]["numpy_vs_第17次保存値"] < 1e-9, nm
    # ---- 3) T1・U1（第17次の方式B: M6 の上がり残差をリッジ λ=20 で予測。学習 = 2026 年の重賞すべて）
    src = (NG / "v17/s3_train17.py").read_text(encoding="utf-8"); ns = dict(np=np)
    exec(src[src.index("def ridge_fit"):src.index("coef = []")], ns)
    TT = pd.read_pickle(NG / "v17/ckpt/train17.pkl"); TT["rid"] = TT.rid.astype(str)
    Eg = E[E.cls >= 5].merge(TT.drop(columns=[c for c in ("dt", "per", "hid") if c in TT]), on=["rid", "num"], how="left")
    Eg["res6"] = Eg.y_l3dev - Eg["l3_M6 調教＋消耗"]; Eg["has_f"] = Eg.f_t1F.notna().astype(float); a = Eg.res6.notna()
    FT = {"T1": ["has_f", "z_t4F", "z_t1F", "z_acc", "f_leg", "f_aw"], "U1": ["has_f", "um_rank"]}
    ridge = {}
    for k, cols in FT.items():
        mu, sd, b, c = ns["ridge_fit"](Eg.loc[a, cols].to_numpy(float), Eg.loc[a, "res6"].to_numpy(float), 20.0)
        ridge[k] = dict(features=cols, mu=np.asarray(mu).tolist(), sd=np.asarray(sd).tolist(), b=np.asarray(b).tolist(), c=float(c),
                        学習頭数=int(a.sum()), 学習R=int(Eg[a].rid.nunique()), 学習期間=f"{Eg[a].dt.min().date()}〜{Eg[a].dt.max().date()}")
    # ---- 4) 固定の表
    H = pd.read_pickle(NG / "v13/ckpt/hist.pkl"); H["dt"] = pd.to_datetime(H.dt)
    H["pdiff"] = pd.to_numeric(H.pace1, errors="coerce") - pd.to_numeric(H.pace2, errors="coerce")
    pre = H[H.dt < "2025-07-01"]; band = pd.cut(pre.dist, [0, 1400, 1800, 2200, 4000])
    med = pre.groupby([pre.surf, band], observed=True).pdiff.median()
    s2 = (NG / "v17/s2_build17.py").read_text(encoding="utf-8")
    CAT = ast.literal_eval(re.search(r"CAT = (\{.*?\n\})", s2, re.S).group(1))     # 第17次のコードにある固定の辞書（自作のコード）
    SUB = ast.literal_eval(re.search(r"SUB = (\{.*?\})\n", s2, re.S).group(1))
    static = dict(pz_median=[dict(surf=s, band=str(b), lo=float(b.left), hi=float(b.right), med=float(v)) for (s, b), v in med.items()],
                  CAT=CAT, SUB=SUB, F5=F5, F6=F6)
    (OUT / "sim2_static.json").write_text(json.dumps(static, ensure_ascii=False, indent=1), encoding="utf-8")
    G[["hid", "dt", "res_l3"]].dropna().assign(hid=lambda x: x.hid.astype(str)).to_csv(OUT / "res_hist.csv.gz", index=False, compression="gzip")
    js = dict(版="SIM2-v17wf（第17次 時系列修正版・M5/M6 は第16次の設定・T1/U1 は第17次 方式B）", 作成="2026-12-27", M5=models["M5"], M6=models["M6"], T1=ridge["T1"], U1=ridge["U1"],
              確認=chk, 学習=dict(M5M6="v17/ckpt/base17_wf.pkl の 2025後半・res_l3 がある行", 行数=int(tr.sum())))
    (OUT / "sim2_models.json").write_text(json.dumps(js, ensure_ascii=False), encoding="utf-8")
    print("保存", OUT)


if __name__ == "__main__":
    main()
