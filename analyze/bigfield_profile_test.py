"""
頭数の多いレース（見送り区分）で当たりやすい形はあるか（2026-12-05・ユーザー依頼）

きっかけ: 12/5 中京10R 中京日経賞（16頭・見送り）で 予想2位-5位-1位 の決着、三連複275倍・馬連30倍が両方当たっていた。
「こういうレースを取りたい」→ 14頭以上・重賞以外で、事前に決めた区分ごとに買い条件と同じ買い方の成績を見る。
区分（結果を見る前に固定）:
  頭数 14〜15 / 16以上、芝/ダ、クラス（2勝/3勝/OP）
  予想1位の人気 1〜3 / 4〜6 / 7以上（中京10Rは10番人気）
  上位5頭の平均人気 〜5 / 5〜7 / 7〜（案Gが人気薄を多く上位に置いたレース）
  1番人気の案G順位 1 / 2〜5 / 6以下
  1位と5位の総合点差 小（下位1/3）/ 中 / 大（上位1/3）＝上位が混戦か
買い方: 三連複1軸-2〜5位（6点）・馬連5頭BOX（10点）。学習〜2025/06 / テスト2025/07〜。
指標: R数・的中率・ROI（学習/テスト）・上位3除外。両期間100%超かつ上位3除外も高いものだけを候補とする。
使い方: python3 analyze/bigfield_profile_test.py
"""
import sys
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B


def per_race(df, trio, uma):
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        if key not in trio or key not in uma:
            continue
        g = g.sort_values("u", ascending=False)
        P = [int(x) for x in g["馬番"]]
        if len(set(P)) != len(P) or len(P) < 8:
            continue
        pop = g["市場人気"].astype(float).values
        fav = np.where(pop == 1)[0]
        tb = {frozenset((P[0],) + c) for c in combinations(P[1:5], 2)}
        ub = {frozenset(c) for c in combinations(P[:5], 2)}
        ct, at = trio[key]; cu, au = uma[key]
        cls = g["クラス"].iloc[0]
        rows.append(dict(dt=g["dt"].iloc[0], n=len(P), grade=cls == "重賞", cls=cls,
                         turf="芝" if str(g["コース"].iloc[0]).startswith("芝") else "ダ",
                         p1pop=pop[0], top5pop=pop[:5].mean(),
                         favrank=(fav[0] + 1) if len(fav) == 1 else np.nan,
                         gap=g["u"].iloc[0] - g["u"].iloc[4],
                         trio=sum(a for c, a in zip(ct, at) if c in tb),
                         uma=sum(a for c, a in zip(cu, au) if c in ub)))
    return pd.DataFrame(rows)


def line(lab, e):
    if len(e) < 20:
        print(f"   {lab:<22} n={len(e):4d}（少数のため省略）"); return
    tr = e.dt < FA.TRAIN_END
    out = f"   {lab:<22} n={len(e):4d}（学{tr.sum()}/テ{(~tr).sum()}）"
    for col, pts in (("trio", 6), ("uma", 10)):
        pay = e[col]; inv = pts * 100
        roi = lambda m: pay[m].sum() / (m.sum() * inv) * 100 if m.sum() else float("nan")
        k = pay.nlargest(3).index
        ex3 = pay.drop(k).sum() / ((len(e) - 3) * inv) * 100
        out += f" | {'三連複' if col=='trio' else '馬連BOX'} {(pay>0).mean()*100:4.1f}% {pay.sum()/(len(e)*inv)*100:4.0f}%（{roi(tr):.0f}/{roi(~tr):.0f}）除3 {ex3:3.0f}%"
    print(out)


def report(e, title):
    print(f"\n■ {title}")
    line("全体", e)
    for lab, m in (("14〜15頭", e.n.between(14, 15)), ("16頭以上", e.n >= 16), ("芝", e.turf == "芝"), ("ダート", e.turf == "ダ"),
                   ("2勝クラス", e.cls == "2勝クラス"), ("3勝クラス", e.cls == "3勝クラス"), ("OP", e.cls == "OP"),
                   ("予想1位 1〜3番人気", e.p1pop <= 3), ("予想1位 4〜6番人気", e.p1pop.between(4, 6)), ("予想1位 7番人気以下", e.p1pop >= 7),
                   ("上位5頭の平均人気〜5", e.top5pop < 5), ("上位5頭の平均人気5〜7", e.top5pop.between(5, 7)), ("上位5頭の平均人気7〜", e.top5pop > 7),
                   ("1番人気が案G1位", e.favrank == 1), ("1番人気が案G2〜5位", e.favrank.between(2, 5)), ("1番人気が案G6位以下", e.favrank >= 6)):
        line(lab, e[m])
    q1, q2 = e.gap.quantile([1/3, 2/3])
    for lab, m in (("1位と5位の差 小（混戦）", e.gap <= q1), ("1位と5位の差 中", e.gap.between(q1, q2)), ("1位と5位の差 大", e.gap > q2)):
        line(lab, e[m])


def main():
    df = FA.build()
    u, w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    df["u"] = u
    print(f"重み {w}")
    trio, uma, _ = FA.payouts()
    e = per_race(df, trio, uma)
    report(e[(e.n >= 14) & ~e.grade], "14頭以上・重賞以外（見送り区分）")
    report(e[e.n.between(10, 13) & ~e.grade], "参考: 買い条件（10〜13頭・重賞以外）")


if __name__ == "__main__":
    main()
