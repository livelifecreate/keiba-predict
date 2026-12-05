"""
三連単の買い方の比較（2026-12-05）

9/24の exacta_trifecta_sweep.py（案G 2変数）では採用なし。今の案G（巧者入り3変数）で、点数の違う買い方を広めに比べ直す。
買い方は結果を見る前に固定（P1〜P6=予想順位。→は着順指定、マルチ＝軸が何着でもよい）:
  1→2→3 / 1→2,3→2,3 / 1着固定×2〜4 / 1着固定×2〜5 / 1着固定×2〜6
  1→2,3→2〜5（6点）/ 1→2〜4→2〜6（12点）
  1位が1・2着×2〜5（A+B・24点）/ 1位軸マルチ×2〜5（36点）
  1・2位が1・2着（表裏）×3着3〜5（6点）/ 1・2位の2頭軸マルチ×3〜5（18点）
  1,2→1,2,3→1〜5（フォーメーション）/ 1,2→1〜4→1〜6（フォーメーション）
  上位4頭BOX（24点）/ 上位5頭BOX（60点）
  参考: 三連複1軸6点・馬連5頭BOX
範囲: 買い条件（10〜13頭・重賞以外）と2勝以上全体。学習〜2025/06 / テスト2025/07〜。
指標: 点数・的中率・ROI（学習/テスト）・上位3除外ROI・1R収支・最長連敗。
使い方: python3 analyze/trifecta_patterns.py [--wide]（--wide=予想6位以下まで広げた17通り）
"""
import sys
from itertools import combinations, permutations
from pathlib import Path
import pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B
import verify.bet_analysis2 as ba2


def form(a, b, c):
    """フォーメーション（1着候補a・2着候補b・3着候補c、同じ馬は不可）"""
    return {(x, y, z) for x in a for y in b for z in c if len({x, y, z}) == 3}


def multi(axis, others):
    """軸（1頭または2頭）が何着でもよいマルチ"""
    k = 3 - len(axis)
    out = set()
    for rest in combinations(others, k):
        out |= set(permutations(tuple(axis) + rest, 3))
    return out


T = {   # 三連単（順序つき）
    "1→2→3":                  lambda P: {(P[0], P[1], P[2])},
    "1→2,3→2,3":              lambda P: form([P[0]], P[1:3], P[1:3]),
    "1着固定×2〜4":           lambda P: form([P[0]], P[1:4], P[1:4]),
    "1着固定×2〜5":           lambda P: form([P[0]], P[1:5], P[1:5]),
    "1着固定×2〜6":           lambda P: form([P[0]], P[1:6], P[1:6]),
    "1→2,3→2〜5":             lambda P: form([P[0]], P[1:3], P[1:5]),
    "1→2〜4→2〜6":            lambda P: form([P[0]], P[1:4], P[1:6]),
    "1位が1・2着×2〜5(A+B)":  lambda P: form([P[0]], P[1:5], P[1:5]) | form(P[1:5], [P[0]], P[1:5]),
    "1位軸マルチ×2〜5":       lambda P: multi([P[0]], P[1:5]),
    "1・2位表裏×3着3〜5":     lambda P: form(P[:2], P[:2], P[2:5]),
    "1・2位2頭軸マルチ×3〜5": lambda P: multi(P[:2], P[2:5]),
    "1,2→1,2,3→1〜5":         lambda P: form(P[:2], P[:3], P[:5]),
    "1,2→1〜4→1〜6":          lambda P: form(P[:2], P[:4], P[:6]),
    "上位4頭BOX":             lambda P: set(permutations(P[:4], 3)),
    "上位5頭BOX":             lambda P: set(permutations(P[:5], 3)),
}


# 5位までに限定しない広い買い方（2026-12-05 追加・ユーザー依頼「幅広く検証」。--wide で実行・事前固定）
WIDE = {
    "1着固定×2〜6":            lambda P: form([P[0]], P[1:6], P[1:6]),
    "1着固定×2〜7":            lambda P: form([P[0]], P[1:7], P[1:7]),
    "1着固定×2〜8":            lambda P: form([P[0]], P[1:8], P[1:8]),
    "1→2〜4→2〜8":             lambda P: form([P[0]], P[1:4], P[1:8]),
    "1→2〜5→2〜10":            lambda P: form([P[0]], P[1:5], P[1:10]),
    "1位が1・2着×2〜7":        lambda P: form([P[0]], P[1:7], P[1:7]) | form(P[1:7], [P[0]], P[1:7]),
    "1位が1〜3着(マルチ)×2〜6": lambda P: multi([P[0]], P[1:6]),
    "1位が1〜3着(マルチ)×2〜7": lambda P: multi([P[0]], P[1:7]),
    "1位が1〜3着(マルチ)×2〜8": lambda P: multi([P[0]], P[1:8]),
    "1・2位2頭軸マルチ×3〜8":  lambda P: multi(P[:2], P[2:8]),
    "1・2位2頭軸マルチ×3〜10": lambda P: multi(P[:2], P[2:10]),
    "1,2→1〜5→1〜8":           lambda P: form(P[:2], P[:5], P[:8]),
    "1〜3→1〜5→1〜8":          lambda P: form(P[:3], P[:5], P[:8]),
    "1〜3→1〜6→1〜10":         lambda P: form(P[:3], P[:6], P[:10]),
    "1着2〜6位→1〜6→1〜8（1位の1着を消す）": lambda P: form(P[1:6], P[:6], P[:8]),
    "上位6頭BOX":              lambda P: set(permutations(P[:6], 3)),
    "上位7頭BOX":              lambda P: set(permutations(P[:7], 3)),
}
if "--wide" in sys.argv:
    T = WIDE


def per_race(df):
    trio, uma, _ = FA.payouts()
    rid_of = {r["key"]: r["race_id"] for r in ba2.load_races()}
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        rid = rid_of.get(key)
        if rid is None or key not in trio or key not in uma:
            continue
        nums, am = ba2.get_payout(rid, "3連単")
        if not am or len(nums) < 3 * len(am):
            continue
        tri3 = [(tuple(nums[3*i:3*i+3]), a) for i, a in enumerate(am)]
        g = g.sort_values("r")
        P = [int(x) for x in g["馬番"]]
        if len(set(P)) != len(P) or len(P) < 8:
            continue
        row = dict(dt=g["dt"].iloc[0], n=len(P), grade=g["クラス"].iloc[0] == "重賞")
        for name, f in T.items():
            bets = f(P)
            row[name] = sum(a for c, a in tri3 if c in bets)
            row[name + "_pts"] = len(bets)
        tb = {frozenset((P[0],) + c) for c in combinations(P[1:5], 2)}
        ub = {frozenset(c) for c in combinations(P[:5], 2)}
        row["参考 三連複1軸6点"] = sum(a for c, a in zip(*trio[key]) if c in tb); row["参考 三連複1軸6点_pts"] = 6
        tb8 = {frozenset((P[0],) + c) for c in combinations(P[1:8], 2)}
        row["参考 三連複1軸×2〜8"] = sum(a for c, a in zip(*trio[key]) if c in tb8); row["参考 三連複1軸×2〜8_pts"] = 21
        row["参考 馬連5頭BOX"] = sum(a for c, a in zip(*uma[key]) if c in ub); row["参考 馬連5頭BOX_pts"] = 10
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
    print("   買い方                                  点数 | 的中率   ROI（学習/テスト）  上位3除外  1R収支   最長連敗")
    for name in list(T) + ["参考 三連複1軸6点", "参考 三連複1軸×2〜8", "参考 馬連5頭BOX"]:
        pay, inv = e[name], e[name + "_pts"] * 100
        roi = lambda m: pay[m].sum() / inv[m].sum() * 100
        k = pay.nlargest(3).index
        ex3 = pay.drop(k).sum() / inv.drop(k).sum() * 100
        hit = pay > 0
        print(f"   {name:<36} {inv.mean()/100:5.1f} | {hit.mean()*100:5.1f}%  {pay.sum()/inv.sum()*100:4.0f}%（{roi(tr):.0f}/{roi(~tr):.0f}）"
              f"   {ex3:4.0f}%   {(pay - inv).mean():+6.0f}円   {streak(hit)}")


def main():
    df = FA.build()
    u, w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    df["r"] = pd.Series(-u, index=df.index).groupby(df["rid"]).rank(method="first")
    print(f"重み {w}")
    e = per_race(df)
    report(e[e.n.between(10, 13) & ~e.grade], "買い条件（10〜13頭・重賞以外）")
    report(e[~e.grade], "2勝以上 重賞以外 全頭数")


if __name__ == "__main__":
    main()
