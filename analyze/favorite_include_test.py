"""
1番人気を必ず買い目に入れるべきか（2026-12-12・ユーザー依頼「そもそも1番人気を外す理由がないのでは」）

12/5〜12/12で「1番人気を案G6位以下にしたレース」の1番人気が6回中5勝。買い方を事前固定して比べる（F=1番人気）:
  A 現行: 三連複 1位軸-2〜5位（6点）/ 馬連 上位5頭BOX（10点）
  B 入替: Fが上位5頭にいなければ5位をFに入れ替え（点数は同じ）
  C F軸: 三連複はFを軸に、相手＝案G上位からFを除いた4頭（6点）。馬連は B と同じになるので三連複のみ
  D 追加: Fが上位5頭にいなければFを足す（三連複 1位軸-2〜5位+F 10点 / 馬連 6頭BOX 15点）。Fが上位5頭にいれば A と同じ
あわせて、Fの案G順位ごとの 1番人気の勝率・3着内率（全レース）を出す。
範囲: 買い条件（10〜13頭・重賞以外）と 2勝以上・重賞以外。学習〜2025/06 / テスト2025/07〜。
使い方: python3 analyze/favorite_include_test.py
"""
import sys
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B


def trio_axis(ax, others):
    return {frozenset((ax,) + c) for c in combinations(others, 2)}


def box2(h):
    return {frozenset(c) for c in combinations(h, 2)}


def per_race(df, trio, uma):
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        if key not in trio or key not in uma:
            continue
        g = g.sort_values("u", ascending=False)
        P = [int(x) for x in g["馬番"]]
        pop = g["市場人気"].astype(float).values
        fin = g["実着順"].astype(float).values
        if len(set(P)) != len(P) or len(P) < 8 or (pop == 1).sum() != 1:
            continue
        fi = int(np.where(pop == 1)[0][0]); F = P[fi]
        top5 = P[:5]; inside = F in top5
        B5 = top5 if inside else top5[:4] + [F]
        others_c = [h for h in P if h != F][:4]
        bets = {
            "A": (trio_axis(P[0], P[1:5]), box2(top5)),
            "B": (trio_axis(B5[0], B5[1:]) if B5[0] != F else trio_axis(P[0], B5[1:]), box2(B5)),
            "C": (trio_axis(F, others_c), box2(B5)),
            "D": (trio_axis(P[0], P[1:5] + ([] if inside else [F])), box2(top5 + ([] if inside else [F]))),
        }
        ct, at = trio[key]; cu, au = uma[key]
        r = dict(dt=g["dt"].iloc[0], n=len(P), grade=g["クラス"].iloc[0] == "重賞", frank=fi + 1,
                 fwin=fin[fi] == 1, ftop3=fin[fi] <= 3)
        for k, (tb, ub) in bets.items():
            r[k + "_t"] = sum(a for c, a in zip(ct, at) if c in tb); r[k + "_tp"] = len(tb)
            r[k + "_u"] = sum(a for c, a in zip(cu, au) if c in ub); r[k + "_up"] = len(ub)
        rows.append(r)
    return pd.DataFrame(rows)


def stat(e, col, pcol):
    pay, inv = e[col], e[pcol] * 100
    tr = e.dt < FA.TRAIN_END
    roi = lambda m: pay[m].sum() / inv[m].sum() * 100 if m.sum() else float("nan")
    k = pay.nlargest(3).index
    ex3 = pay.drop(k).sum() / inv.drop(k).sum() * 100
    return f"{(pay>0).mean()*100:5.1f}% {pay.sum()/inv.sum()*100:4.0f}%（{roi(tr):.0f}/{roi(~tr):.0f}）除3 {ex3:3.0f}% 1R{(pay-inv).mean():+5.0f}円"


def report(e, title):
    print(f"\n■ {title}（n={len(e)}・1番人気が上位5頭の外 {(e.frank>5).sum()}R）")
    for k, lab in (("A", "現行"), ("B", "入替"), ("C", "F軸"), ("D", "追加")):
        print(f"   {k} {lab}  三連複 {e[k+'_tp'].mean():4.1f}点 {stat(e, k+'_t', k+'_tp')} | 馬連 {e[k+'_up'].mean():4.1f}点 {stat(e, k+'_u', k+'_up')}")
    x = e[e.frank > 5]
    if len(x) >= 20:
        print(f"   └ 1番人気が上位5頭の外のレースだけ（n={len(x)}）")
        for k, lab in (("A", "現行"), ("B", "入替"), ("C", "F軸"), ("D", "追加")):
            print(f"     {k} {lab}  三連複 {stat(x, k+'_t', k+'_tp')} | 馬連 {stat(x, k+'_u', k+'_up')}")


def main():
    df = FA.build()
    df["u"], w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    trio, uma, _ = FA.payouts()
    e = per_race(df, trio, uma)
    print("■ 1番人気の案G順位ごとの成績（2勝以上 全レース）")
    for lab, m in (("1位", e.frank == 1), ("2〜3位", e.frank.between(2, 3)), ("4〜5位", e.frank.between(4, 5)),
                   ("6〜8位", e.frank.between(6, 8)), ("9位以下", e.frank >= 9)):
        x = e[m]; tr = x.dt < FA.TRAIN_END
        print(f"   {lab:<6} n={len(x):4d} 勝率{x.fwin.mean()*100:5.1f}%（{x.fwin[tr].mean()*100:.1f}/{x.fwin[~tr].mean()*100:.1f}） 3着内{x.ftop3.mean()*100:5.1f}%")
    report(e[e.n.between(10, 13) & ~e.grade], "買い条件（10〜13頭・重賞以外）")
    report(e[~e.grade], "2勝以上 重賞以外 全頭数")


if __name__ == "__main__":
    main()
