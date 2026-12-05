"""
1番人気を案Gが低く見たレースの買い方比較（2026-12-05）

favorite_lowrank_test.py の続き。「5頭目を1番人気に入れ替える」は的中率が上がるが回収率がやや下がる。
1番人気を入れつつ、ほかの部分を変えて回収率と的中率の釣り合いを良くできるかを見る。
買い方は結果を見る前に固定（P=予想順位、F=1番人気）:
  馬連 現行5頭BOX / 4頭+F BOX / 3頭+F BOX / 5頭+F BOX(15点) / F軸-上位4頭 / F軸-上位5頭
       上位5頭BOX + F軸-上位3頭（13点） / 上位2頭軸-[3〜5位+F]（1,2位から流し・9点）
  ワイド F軸-上位4頭 / F軸-上位5頭
  三連複 現行1軸6点 / F軸-上位4頭(6点) / F軸-上位5頭(10点) / 予想1位とFの2頭軸-上位2〜5位(4点)
対象: 1番人気が案G 6位以下 / 4位以下。買い条件（10〜13頭・重賞以外）と2勝以上全体。
指標: 的中率・ROI（学習/テスト）・上位3除外・1R収支・最長連敗。
使い方: python3 analyze/favorite_swap_patterns.py [--all]（--all=全レースと1番人気の順位別）
"""
import sys
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B


def box(xs):
    return {frozenset(c) for c in combinations(xs, 2)}


def axis(a, xs):
    return {frozenset((a, x)) for x in xs if x != a}


def trio_axis(a, xs):
    xs = [x for x in xs if x != a]
    return {frozenset((a,) + c) for c in combinations(xs, 2)}


# (券種, 買い目を作る関数(P=予想順の馬番, F=1番人気の馬番))
PATTERNS = {
    "馬連 現行 上位5頭BOX":        ("馬連", lambda P, F: box(P[:5])),
    "馬連 4頭+F BOX":              ("馬連", lambda P, F: box(P[:4] + [F])),
    "馬連 3頭+F BOX":              ("馬連", lambda P, F: box(P[:3] + [F])),
    "馬連 5頭+F BOX":              ("馬連", lambda P, F: box(P[:5] + [F])),
    "馬連 F軸-上位4頭":            ("馬連", lambda P, F: axis(F, P[:4])),
    "馬連 F軸-上位5頭":            ("馬連", lambda P, F: axis(F, P[:5])),
    "馬連 5頭BOX+F軸-上位3頭":     ("馬連", lambda P, F: box(P[:5]) | axis(F, P[:3])),
    "馬連 1,2位軸-3〜5位+F":       ("馬連", lambda P, F: {frozenset(P[:2])} | {frozenset((a, b)) for a in P[:2] for b in P[2:5] + [F]}),
    "ワイド F軸-上位4頭":          ("ワイド", lambda P, F: axis(F, P[:4])),
    "ワイド F軸-上位5頭":          ("ワイド", lambda P, F: axis(F, P[:5])),
    "三連複 現行 1軸-2〜5位":      ("3連複", lambda P, F: trio_axis(P[0], P[1:5])),
    "三連複 F軸-上位4頭":          ("3連複", lambda P, F: trio_axis(F, P[:4])),
    "三連複 F軸-上位5頭":          ("3連複", lambda P, F: trio_axis(F, P[:5])),
    "三連複 1位F 2頭軸-2〜5位":    ("3連複", lambda P, F: {frozenset((P[0], F, x)) for x in P[1:5]}),
}


def per_race(df, pays):
    trio, uma, wide = pays
    tbl = {"3連複": trio, "馬連": uma, "ワイド": wide}
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        if key not in trio or key not in uma or key not in wide:
            continue
        g = g.sort_values("r")
        P = [int(x) for x in g["馬番"]]
        pop = g["市場人気"].astype(float).values
        if len(set(P)) != len(P) or len(P) < 8 or (pop == 1).sum() != 1:
            continue
        fi = int(np.where(pop == 1)[0][0])
        row = dict(dt=g["dt"].iloc[0], n=len(P), grade=g["クラス"].iloc[0] == "重賞", fav_rank=fi + 1)
        for name, (kind, f) in PATTERNS.items():
            bets = f(P, P[fi])
            c, a = tbl[kind][key]
            row[name] = sum(x for cc, x in zip(c, a) if cc in bets)
            row[name + "_pts"] = len(bets)
        rows.append(row)
    return pd.DataFrame(rows).sort_values("dt").reset_index(drop=True)


def streak(hit):
    best = cur = 0
    for h in hit:
        cur = 0 if h else cur + 1
        best = max(best, cur)
    return best


def report(e, title):
    tr = e.dt < FA.TRAIN_END
    print(f"\n■ {title}（n={len(e)}R・学習{tr.sum()} / テスト{(~tr).sum()}）")
    print("   買い方                        点数 | 的中率   ROI（学習/テスト）  上位3除外  1R収支   最長連敗")
    for name in PATTERNS:
        pay, inv = e[name], e[name + "_pts"] * 100
        roi = lambda m: pay[m].sum() / inv[m].sum() * 100 if inv[m].sum() else float("nan")
        top3 = pay.nlargest(3).index
        ex3 = pay.drop(top3).sum() / inv.drop(top3).sum() * 100
        hit = pay > 0
        print(f"   {name:<26} {inv.mean()/100:4.1f} | {hit.mean()*100:5.1f}%  {pay.sum()/inv.sum()*100:4.0f}%（{roi(tr):.0f}/{roi(~tr):.0f}）"
              f"   {ex3:4.0f}%   {(pay - inv).mean():+5.0f}円   {streak(hit)}")


def main():
    df = FA.build()
    pays = FA.payouts()
    u, w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    df["r"] = pd.Series(-u, index=df.index).groupby(df["rid"]).rank(method="first")
    print(f"重み {w}")
    e = per_race(df, pays)
    buy = e.n.between(10, 13) & ~e.grade
    if "--all" in sys.argv:          # 全レース（2026-12-05 追加: ①②を全レースに当てた場合）
        report(e[buy], "買い条件・全レース")
        report(e[e.n >= 8], "2勝以上・全レース")
        for lab, lo, hi in (("1位", 1, 1), ("2〜3位", 2, 3), ("4〜5位", 4, 5), ("6位以下", 6, 99)):
            report(e[buy & e.fav_rank.between(lo, hi)], f"買い条件・1番人気が案G{lab}")
        return
    for lo in (6, 4):
        report(e[buy & (e.fav_rank >= lo)], f"買い条件・1番人気が案G{lo}位以下")
        report(e[(e.n >= 8) & (e.fav_rank >= lo)], f"2勝以上全体・1番人気が案G{lo}位以下")


if __name__ == "__main__":
    main()
