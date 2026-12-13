"""
第8章用: 過去に不採用にしたモデルの採点を馬ごとに作り直して保存する（予想時点の情報のみ・重みは〜2025/06で推定）。
  python3 ch8_scores.py            → out/ch8_scores_base.csv（案G・能力指数のみ・着差入り・距離入り・調教師入り）
  <venv>/bin/python ch8_scores.py --lgbm → out/ch8_scores_lgbm.csv（LightGBM L2）
キー: 日付・馬名（同じ馬は1日に1回しか走らない）。
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
BASE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(BASE / "analyze"))
import front_ace_blend_test as FA       # noqa: E402
import ability_blend_backtest as B      # noqa: E402
OUT = Path(__file__).resolve().parent / "out"


def hid_map():
    out = {}
    for q in (BASE / "cache" / "race_result").glob("*.json"):
        d = json.loads(q.read_text())
        for e in d["entries"]:
            if e.get("horse_id"):
                out[(e["horse_name"], d.get("date"))] = (e["horse_id"], d["race_id"])
    return out


def base_scores():
    import ability_index as A
    import ability_index_v3 as V
    import ability_margin_test as MG
    import margin_blend_test as MB
    import distance_blend_test as DB
    import trainer_test as TT
    df = FA.build()
    hm = hid_map()
    df["race_id"] = [hm.get((n, d), (None, None))[1] for n, d in zip(df["馬名"], df["日付"])]
    df["hid"] = [hm.get((n, d), (None, None))[0] for n, d in zip(df["馬名"], df["日付"])]
    out = df[["日付", "馬名", "馬番", "race_id", "dt"]].copy()
    out["G"], _ = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    out["能力指数のみ"] = df["v3_c"].values
    # 着差入り能力指数（着順0.5＋秒差0.5）を案Gに入れた版
    races = A.load_races()
    th = MB.theta_table(0.5, races, V.prev_map(), V.going_map(races), V.sire_map(), MG.load_margins())
    v = df.join(th.rename("v3n"), on=["馬名", "dt"])["v3n"]; m = v.groupby(df["rid"]).transform("mean")
    d2 = df.copy(); d2["v3_c"] = (v.fillna(m) - m).fillna(0.0)
    out["着差モデル"], w = B.fit_util(d2, ["v3_c", "rest_sum", "ace"], 0.5); print("着差", w)
    # 距離指数を案Gに足した版
    dist_of = DB.distance_feature()
    da = pd.Series([dist_of.get((h, t), np.nan) for h, t in zip(df["hid"], df["dt"])], index=df.index)
    mm = da.groupby(df["rid"]).transform("mean")
    d3 = df.copy(); d3["dist_c"] = (da.fillna(mm) - mm).fillna(0.0)
    out["距離モデル"], w = B.fit_util(d3, ["v3_c", "rest_sum", "ace", "dist_c"], 0.5); print("距離", w)
    # 調教師成績を案Gに足した版
    d4 = TT.attach(df.copy()); d4["tr_t3"] = d4.tr_t3.fillna(d4.tr_t3.mean())
    out["調教師モデル"], w = B.fit_util(d4, ["v3_c", "rest_sum", "ace", "tr_t3"], 0.5); print("調教師", w)
    out.to_csv(OUT / "ch8_scores_base.csv", index=False, encoding="utf-8-sig")
    print(len(out), out.race_id.notna().mean())


def lgbm_scores():
    import lgbm_rank_test as LG
    df = FA.build()
    facs = LG.factor_cols(df); rest = [c for c in facs if c not in B.ABILITY_FACTORS]
    df["n_run"] = df["出走頭数"].astype(int); df["cls"] = df["クラス"].map(LG.CLS).fillna(2)
    df["turf"] = df["コース"].astype(str).str.startswith("芝").astype(int)
    df["dist"] = df["距離"].astype(str).str.extract(r"(\d+)")[0].astype(float)
    for c in ("v3_c", "rest_sum", "ace"):
        df[c + "_rel"] = df[c] - df.groupby("rid")[c].transform("mean")
    feats2 = ["v3_c", "ace", "v3_c_rel", "rest_sum_rel"] + rest + ["n_run", "cls", "turf", "dist"]
    s, _ = LG.lgbm_score(df, feats2)
    out = df[["日付", "馬名"]].copy(); out["LightGBM"] = s.values
    out.to_csv(OUT / "ch8_scores_lgbm.csv", index=False, encoding="utf-8-sig")
    print(len(out))


if __name__ == "__main__":
    lgbm_scores() if "--lgbm" in sys.argv else base_scores()
