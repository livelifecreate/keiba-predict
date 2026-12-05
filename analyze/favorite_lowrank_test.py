"""
1番人気を案Gが低く見たレースの成績（2026-12-05）

実戦で「1番人気が案G8位（醍醐S・中京11R飛騨S）」「外国馬の1番人気が10位で勝った（ジャパンC）」が続き、
ユーザーから「ランクと人気の食い違いを見直すタイミングでは」という指摘。
区分は結果を見る前に固定: 1番人気の案G順位 = 1位 / 2〜3位 / 4〜5位 / 6〜8位 / 9位以下。
見るもの:
  1. 1番人気の3着内率・連対率（同じオッズ帯の1番人気全体と比べる）
  2. 案Gの買い目（馬連5頭BOX・三連複1軸6点）の的中率・ROI（学習/テスト・上位3除外）
  3. 参考: 1番人気を5頭目と入れ替えた馬連5頭BOX（1番人気が6位以下のときのみ意味がある）
使い方: python3 analyze/favorite_lowrank_test.py
"""
import sys
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B

BUCKETS = [("1位", 1, 1), ("2〜3位", 2, 3), ("4〜5位", 4, 5), ("6〜8位", 6, 8), ("9位以下", 9, 99)]


def odds_band(o):
    return "〜2.0" if o < 2 else "2.0〜3.0" if o < 3 else "3.0〜4.5" if o < 4.5 else "4.5〜"


def pay_of(tbl, key, bets):
    c, a = tbl[key]
    return sum(x for cc, x in zip(c, a) if cc in bets)


def main():
    df = FA.build()
    trio, uma, _ = FA.payouts()
    u, w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    df["r"] = pd.Series(-u, index=df.index).groupby(df["rid"]).rank(method="first")
    print(f"重み {w}")
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        if key not in trio or key not in uma:
            continue
        g = g.sort_values("r")
        nums = [int(x) for x in g["馬番"]]
        pop = g["市場人気"].astype(float).values
        if len(set(nums)) != len(nums) or len(nums) < 8 or (pop == 1).sum() != 1:
            continue
        fi = int(np.where(pop == 1)[0][0])
        fin = g["実着順"].astype(float).values
        top5 = nums[:5]
        box = {frozenset(c) for c in combinations(top5, 2)}
        alt5 = top5[:4] + [nums[fi]] if fi >= 5 else top5          # 5頭目を1番人気に入れ替え
        box_alt = {frozenset(c) for c in combinations(alt5, 2)}
        tri = {frozenset((nums[0],) + c) for c in combinations(top5[1:], 2)}
        rows.append(dict(
            dt=g["dt"].iloc[0], n=len(g), grade=g["クラス"].iloc[0] == "重賞",
            fav_rank=fi + 1, fav_odds=float(g["単勝オッズ"].values[fi]),
            fav_top3=fin[fi] <= 3, fav_top2=fin[fi] <= 2,
            box=pay_of(uma, key, box), box_alt=pay_of(uma, key, box_alt), tri=pay_of(trio, key, tri)))
    d = pd.DataFrame(rows)
    d["band"] = d.fav_odds.map(odds_band)
    # 同じオッズ帯の1番人気の平均（＝人気から見た見込み）
    base3 = d.groupby("band").fav_top3.mean(); base2 = d.groupby("band").fav_top2.mean()
    d["exp3"] = d.band.map(base3); d["exp2"] = d.band.map(base2)
    tr = d.dt < FA.TRAIN_END

    def roi(pay, inv, m):
        return pay[m].sum() / inv[m].sum() * 100 if inv[m].sum() else float("nan")

    def ex3(pay, inv):
        k = pay.nlargest(3).index
        return pay.drop(k).sum() / inv.drop(k).sum() * 100

    for title, m0 in (("買い条件（10〜13頭・重賞以外）", d.n.between(10, 13) & ~d.grade),
                      ("2勝以上 全レース", d.n >= 8)):
        e0 = d[m0]
        print(f"\n■ {title} n={len(e0)}R（学習{(e0.dt < FA.TRAIN_END).sum()} / テスト{(e0.dt >= FA.TRAIN_END).sum()}）")
        print("  1番人気の案G順位 |   R数  平均オッズ | 1人気 3着内（見込み差 学習/テスト） 連対（見込み差） |"
              " 馬連5頭BOX 的中/ROI（学習/テスト・除3） | 三連複1軸6点 的中/ROI（学習/テスト） | 参考:5頭目を1人気に BOX 的中/ROI")
        for lab, lo, hi in BUCKETS:
            e = e0[e0.fav_rank.between(lo, hi)]
            if len(e) < 10:
                print(f"  {lab:<8} n={len(e)} 少なすぎ"); continue
            t = e.dt < FA.TRAIN_END
            dif = lambda m: (e.fav_top3[m].mean() - e.exp3[m].mean()) * 100
            inv10, inv6 = pd.Series(1000, index=e.index), pd.Series(600, index=e.index)
            print(f"  {lab:<8} | {len(e):5d}  {e.fav_odds.mean():5.1f} | "
                  f"{e.fav_top3.mean()*100:5.1f}%（{dif(slice(None)):+5.1f}: {dif(t):+5.1f}/{dif(~t):+5.1f}）"
                  f" {e.fav_top2.mean()*100:5.1f}%（{(e.fav_top2.mean()-e.exp2.mean())*100:+5.1f}） | "
                  f"{(e.box>0).mean()*100:5.1f}% {roi(e.box, inv10, e.index==e.index):4.0f}%"
                  f"（{roi(e.box, inv10, t):.0f}/{roi(e.box, inv10, ~t):.0f}・{ex3(e.box, inv10):.0f}） | "
                  f"{(e.tri>0).mean()*100:5.1f}% {roi(e.tri, inv6, e.index==e.index):4.0f}%"
                  f"（{roi(e.tri, inv6, t):.0f}/{roi(e.tri, inv6, ~t):.0f}） | "
                  f"{(e.box_alt>0).mean()*100:5.1f}% {roi(e.box_alt, inv10, e.index==e.index):4.0f}%"
                  f"（{roi(e.box_alt, inv10, t):.0f}/{roi(e.box_alt, inv10, ~t):.0f}）")


if __name__ == "__main__":
    main()
