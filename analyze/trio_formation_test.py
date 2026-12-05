"""
三連複のフォーメーション比較（2026-12-05・ユーザー依頼）

これまで: 1軸の相手幅（9/22）・順位を飛ばす1軸（9/25）・BOX（10/4）。2頭軸やフォーメーション型は今の案G（巧者入り）で未比較。
買い方は結果を見る前に固定（数字=予想順位。A-B-C は「Aから1頭・Bから1頭・Cから1頭」で同じ馬なし・順不同）:
  1軸-2〜5 / 1軸-2〜6 / 1軸-2〜7 / 上位4頭BOX / 上位5頭BOX / 上位6頭BOX
  1・2位2頭軸-3〜6 / 1・2位2頭軸-3〜8
  1-2,3-2〜6 / 1,2-1,2,3-1〜6 / 1,2-1〜4-1〜7 / 1〜3-1〜3-1〜6（上位3頭から2頭＋6位まで）
範囲: 買い条件（10〜13頭・重賞以外）と2勝以上 重賞以外。学習〜2025/06 / テスト2025/07〜。
使い方: python3 analyze/trio_formation_test.py
"""
import sys
from itertools import combinations, product
from pathlib import Path
import pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B


def form(a, b, c):
    return {frozenset(x) for x in product(a, b, c) if len(set(x)) == 3}


def box(xs):
    return {frozenset(c) for c in combinations(xs, 3)}


F = {
    "1軸-2〜5":            lambda P: form([P[0]], P[1:5], P[1:5]),
    "1軸-2〜6":            lambda P: form([P[0]], P[1:6], P[1:6]),
    "1軸-2〜7":            lambda P: form([P[0]], P[1:7], P[1:7]),
    "上位4頭BOX":          lambda P: box(P[:4]),
    "上位5頭BOX":          lambda P: box(P[:5]),
    "上位6頭BOX":          lambda P: box(P[:6]),
    "1・2位2頭軸-3〜6":    lambda P: form([P[0]], [P[1]], P[2:6]),
    "1・2位2頭軸-3〜8":    lambda P: form([P[0]], [P[1]], P[2:8]),
    "1-2,3-2〜6":          lambda P: form([P[0]], P[1:3], P[1:6]),
    "1,2-1,2,3-1〜6":      lambda P: form(P[:2], P[:3], P[:6]),
    "1,2-1〜4-1〜7":       lambda P: form(P[:2], P[:4], P[:7]),
    "1〜3-1〜3-1〜6":      lambda P: form(P[:3], P[:3], P[:6]),
}


def streak(h):
    b = c = 0
    for x in h:
        c = 0 if x else c + 1; b = max(b, c)
    return b


def main():
    df = FA.build()
    u, w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    df["r"] = pd.Series(-u, index=df.index).groupby(df["rid"]).rank(method="first")
    trio, _, _ = FA.payouts()
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        if key not in trio:
            continue
        g = g.sort_values("r"); P = [int(x) for x in g["馬番"]]
        if len(set(P)) != len(P) or len(P) < 8:
            continue
        c, a = trio[key]
        row = dict(dt=g["dt"].iloc[0], n=len(P), grade=g["クラス"].iloc[0] == "重賞")
        for k, f in F.items():
            b = f(P); row[k] = sum(x for cc, x in zip(c, a) if cc in b); row[k + "_pts"] = len(b)
        rows.append(row)
    e = pd.DataFrame(rows).sort_values("dt").reset_index(drop=True)
    for lab, m in (("買い条件（10〜13頭・重賞以外）", e.n.between(10, 13) & ~e.grade), ("2勝以上 重賞以外", ~e.grade)):
        x = e[m]; tr = x.dt < FA.TRAIN_END
        print(f"\n■ {lab} n={len(x)}R（学習{tr.sum()} / テスト{(~tr).sum()}）")
        print("   買い方               点数 | 的中率   ROI（学習/テスト）  上位3除外  1R収支   最長連敗  平均配当")
        for k in F:
            pay, inv = x[k], x[k + "_pts"] * 100
            r = lambda mm: pay[mm].sum() / inv[mm].sum() * 100
            t3 = pay.nlargest(3).index
            ex3 = pay.drop(t3).sum() / inv.drop(t3).sum() * 100
            print(f"   {k:<18} {inv.mean()/100:5.1f} | {(pay>0).mean()*100:5.1f}%  {pay.sum()/inv.sum()*100:4.0f}%（{r(tr):.0f}/{r(~tr):.0f}）"
                  f"   {ex3:4.0f}%   {(pay-inv).mean():+5.0f}円   {streak(pay>0):3d}   {pay[pay>0].mean():7,.0f}円")


if __name__ == "__main__":
    main()
