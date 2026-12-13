"""
ハンデ戦で案Gは強いか弱いか（2026-12-05・ユーザー依頼）

ハンデ戦は斤量で能力差を埋めるよう組まれるため、能力指数が効きにくい（または逆に、斤量差を織り込めず外れる）可能性がある。
cache/race_result の conditions から斤量の決め方（ハンデ / 別定 / 定量・馬齢）を取り、区分ごとに比べる（区分は事前固定）。
指標: 予想1位の3着内率・同じ頭数帯×人気での見込みとの差（市場比）、三連複1軸6点・馬連5頭BOX の的中率とROI（学習/テスト・上位3除外）。
範囲: 買い条件（10〜13頭・重賞以外）と、2勝以上の重賞以外全体。
使い方: python3 analyze/handicap_test.py
"""
import json, sys
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B
import verify.bet_analysis2 as ba2


def weight_rule(rid):
    p = BASE / "cache" / "race_result" / f"{rid}.json"
    if not p.exists():
        return None
    c = json.loads(p.read_text()).get("conditions", "")
    for k in ("ハンデ", "別定", "定量", "馬齢"):
        if k in c:
            return "定量" if k == "馬齢" else k
    return None


def per_race(df, trio, uma):
    rid_of = {r["key"]: r["race_id"] for r in ba2.load_races()}
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        if key not in trio or key not in uma:
            continue
        g = g.sort_values("u", ascending=False)
        P = [int(x) for x in g["馬番"]]
        if len(set(P)) != len(P) or len(P) < 8:
            continue
        fin = g["実着順"].astype(float).values
        pop = g["市場人気"].astype(float).values
        tb = {frozenset((P[0],) + c) for c in combinations(P[1:5], 2)}
        ub = {frozenset(c) for c in combinations(P[:5], 2)}
        ct, at = trio[key]; cu, au = uma[key]
        rows.append(dict(dt=g["dt"].iloc[0], n=len(P), grade=g["クラス"].iloc[0] == "重賞",
                         rule=weight_rule(rid_of.get(key, "")),
                         p1_top3=fin[0] <= 3, p1_pop=min(pop[0], 10), fav_top3=bool((fin[pop == 1] <= 3).any()),
                         trio=sum(a for c, a in zip(ct, at) if c in tb),
                         uma=sum(a for c, a in zip(cu, au) if c in ub)))
    return pd.DataFrame(rows)


def report(e, title):
    tr_all = e.dt < FA.TRAIN_END
    # 市場比: 予想1位の人気（10以上はまとめる）×頭数帯ごとの平均3着内率を見込みにする
    e = e.assign(nb=pd.cut(e.n, [0, 9, 13, 15, 99]))
    exp = e.groupby(["nb", "p1_pop"], observed=True).p1_top3.transform("mean")
    e = e.assign(exp=exp)
    print(f"\n■ {title}")
    print("   区分   R数（学/テ）| 予想1位3着内 人気見込み比（学/テ）| 1番人気3着内 | 三連複1軸6点 的中 ROI（学/テ）除3 | 馬連5頭BOX 的中 ROI（学/テ）除3")
    for rule in ("ハンデ", "別定", "定量"):
        x = e[e.rule == rule]
        if len(x) < 20:
            print(f"   {rule}  n={len(x)}（少数）"); continue
        tr = x.dt < FA.TRAIN_END
        d = lambda m: (x.p1_top3[m].mean() - x.exp[m].mean()) * 100
        s = f"   {rule}  {len(x):4d}（{tr.sum()}/{(~tr).sum()}）| {x.p1_top3.mean()*100:5.1f}% {d(tr|~tr):+5.1f}（{d(tr):+.1f}/{d(~tr):+.1f}）| {x.fav_top3.mean()*100:5.1f}%"
        for col, pts in (("trio", 6), ("uma", 10)):
            pay = x[col]; inv = pts * 100
            roi = lambda m: pay[m].sum() / (m.sum() * inv) * 100 if m.sum() else float("nan")
            k = pay.nlargest(3).index
            ex3 = pay.drop(k).sum() / ((len(x) - 3) * inv) * 100
            s += f" | {(pay>0).mean()*100:5.1f}% {pay.sum()/(len(x)*inv)*100:4.0f}%（{roi(tr):.0f}/{roi(~tr):.0f}）{ex3:3.0f}%"
        print(s)


def main():
    df = FA.build()
    df["u"], w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    trio, uma, _ = FA.payouts()
    e = per_race(df, trio, uma)
    print(f"斤量区分 不明 {e.rule.isna().sum()}R")
    report(e[e.n.between(10, 13) & ~e.grade], "買い条件（10〜13頭・重賞以外）")
    report(e[~e.grade], "2勝以上 重賞以外 全頭数")
    report(e[e.grade], "参考: 重賞")


if __name__ == "__main__":
    main()
