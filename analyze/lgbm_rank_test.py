"""
LightGBM のランキング学習で案Gを作り直す検証（2026-12-05）

web調査（国内個人開発・韓国の研究: 着順の並びを直接学習する LambdaRank が回帰より良い）から。
今の案Gは「能力指数 v3_c・能力以外の合計 rest_sum・コース巧者 ace」の線形和（重みは条件付きロジットで学習）。
条件の組み合わせ（昇級初戦×能力指数など）を拾えるかを見る。市場（オッズ・人気）は入れない（案Gと同じく市場と独立に順位をつける）。

順位づけ（結果を見る前に固定）:
  G  : 現行の案G（3変数の線形和）
  L1 : LightGBM lambdarank・入力は G と同じ3変数
  L2 : LightGBM lambdarank・v3_c, ace ＋ 能力以外の因子を個別に ＋ レース条件（頭数・クラス・芝ダ・距離）
学習 〜2025/06、評価 2025/07〜（テスト期間のみ。L は学習期間の成績が当てはまりすぎるため出さない）。
LightGBM の設定は控えめに固定（葉15・葉あたり最低100頭・学習率0.05・300回・特徴の8割を使用）。テスト結果を見て調整しない。
ラベル: 1着3 / 2着2 / 3着1 / それ以外0。

実行（LightGBM は作業用の仮想環境に入れている。libomp は scikit-learn 同梱のものを使う）:
  DYLD_LIBRARY_PATH=<venv>/lib/python3.14/site-packages/sklearn/.dylibs <venv>/bin/python analyze/lgbm_rank_test.py
"""
import sys
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
import lightgbm as lgb
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B

TRAIN_END = FA.TRAIN_END
PARAMS = dict(objective="lambdarank", num_leaves=15, min_data_in_leaf=100, learning_rate=0.05,
              n_estimators=300, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1,
              lambdarank_truncation_level=5, random_state=0, verbose=-1)
CLS = {"2勝クラス": 2, "3勝クラス": 3, "OP": 4, "重賞": 5}


def factor_cols(df):
    cols = list(df.columns)
    return cols[cols.index("前走重賞近差"):cols.index("競馬場巧者") + 1]


def lgbm_score(df, feats):
    d = df.sort_values(["rid"]).copy()
    tr = d[d.dt < TRAIN_END]
    rank = tr["実着順"].astype(float)
    label = np.select([rank == 1, rank == 2, rank == 3], [3, 2, 1], 0)
    grp = tr.groupby("rid", sort=False).size().values
    m = lgb.LGBMRanker(**PARAMS)
    m.fit(tr[feats].astype(float).values, label, group=grp)
    s = pd.Series(m.predict(d[feats].astype(float).values), index=d.index)
    imp = sorted(zip(feats, m.booster_.feature_importance("gain")), key=lambda x: -x[1])
    return s.reindex(df.index), imp


def evaluate(df, col, uma, trio):
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        if key not in uma or key not in trio:
            continue
        g = g.sort_values(col, ascending=False)
        P = [int(x) for x in g["馬番"]]
        if len(set(P)) != len(P) or len(P) < 8:
            continue
        fin = g["実着順"].astype(float).values
        pop = g["市場人気"].astype(float).values
        box = {frozenset(c) for c in combinations(P[:5], 2)}
        tri = {frozenset((P[0],) + c) for c in combinations(P[1:5], 2)}
        cu, au = uma[key]; ct, at = trio[key]
        fav = np.where(pop == 1)[0]
        rows.append(dict(dt=g["dt"].iloc[0], n=len(P), grade=g["クラス"].iloc[0] == "重賞",
                         win1=fin[0] == 1, top3_1=fin[0] <= 3, pop1=pop[0],
                         tan=float(g["単勝オッズ"].values[0]) * 100 if fin[0] == 1 else 0.0,
                         box=sum(x for c, x in zip(cu, au) if c in box),
                         tri=sum(x for c, x in zip(ct, at) if c in tri),
                         fav_low=(fav[0] + 1 >= 6) if len(fav) == 1 else False))
    return pd.DataFrame(rows)


def report(name, e):
    def roi(col, pts):
        return e[col].sum() / (len(e) * pts * 100) * 100
    def ex3(col, pts):
        k = e[col].nlargest(3).index
        return e[col].drop(k).sum() / ((len(e) - 3) * pts * 100) * 100
    print(f"   {name:<4} {len(e):5d}R | 1位 勝率{e.win1.mean()*100:5.1f}% 3着内{e.top3_1.mean()*100:5.1f}% 平均人気{e.pop1.mean():4.1f} 単勝{roi('tan',1):4.0f}%"
          f" | 馬連5頭BOX {(e.box>0).mean()*100:5.1f}% {roi('box',10):4.0f}%（除3 {ex3('box',10):.0f}）"
          f" | 三連複1軸6点 {(e.tri>0).mean()*100:5.1f}% {roi('tri',6):4.0f}%（除3 {ex3('tri',6):.0f}）"
          f" | 1人気を6位以下 {e.fav_low.mean()*100:4.1f}%")


def main():
    df = FA.build()
    trio, uma, _ = FA.payouts()
    facs = factor_cols(df)
    rest = [c for c in facs if c not in B.ABILITY_FACTORS]
    df["n_run"] = df["出走頭数"].astype(int)
    df["cls"] = df["クラス"].map(CLS).fillna(2)
    df["turf"] = df["コース"].astype(str).str.startswith("芝").astype(int)
    df["dist"] = df["距離"].astype(str).str.extract(r"(\d+)")[0].astype(float)
    # レース内で中心化した値も入れる（LightGBM は馬ごとに見るため、相手との比較を明示する）
    for c in ("v3_c", "rest_sum", "ace"):
        df[c + "_rel"] = df[c] - df.groupby("rid")[c].transform("mean")

    u, w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    df["G"] = u
    print(f"案G 重み {w}")
    df["L1"], imp1 = lgbm_score(df, ["v3_c", "rest_sum", "ace", "v3_c_rel", "rest_sum_rel", "ace_rel"])
    feats2 = ["v3_c", "ace", "v3_c_rel", "rest_sum_rel"] + rest + ["n_run", "cls", "turf", "dist"]
    df["L2"], imp2 = lgbm_score(df, feats2)
    print("L2 の重要度 上位12:", [(k, round(v)) for k, v in imp2[:12]])

    te = df[df.dt >= TRAIN_END]
    res = {k: evaluate(te, k, uma, trio) for k in ("G", "L1", "L2")}
    for title, f in (("テスト期間・買い条件（10〜13頭・重賞以外）", lambda e: e[e.n.between(10, 13) & ~e.grade]),
                     ("テスト期間・2勝以上全体", lambda e: e)):
        print(f"\n■ {title}")
        for k, e in res.items():
            report(k, f(e))
    # 案G と L2 の上位5頭の一致
    same = []
    for rid, g in te.groupby("rid"):
        a = set(g.nlargest(5, "G")["馬番"]); b = set(g.nlargest(5, "L2")["馬番"])
        same.append(len(a & b))
    print(f"\n案G と L2 の上位5頭の一致: 平均{np.mean(same):.2f}頭（5頭一致 {np.mean(np.array(same)==5)*100:.0f}%）")


if __name__ == "__main__":
    main()
