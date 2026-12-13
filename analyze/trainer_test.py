"""
調教師（厩舎）・騎手×厩舎の成績は案Gに上乗せになるか（2026-12-13）

データ: cache/race_trainer/{race_id}.json（12/7取得・全7,186R・全クラス）と cache/race_result の着順・日付。
指標は結果を見る前に固定:
  tr_t3 : 調教師の3着内率（レース日より前の全クラスの出走のみ。縮小 (3着内+20×全体率)/(出走+20)）
  tr_win: 調教師の勝率（同じ縮小）
  jt_t3 : 騎手×調教師の組み合わせの3着内率（縮小 k=10）
検証:
  1) 2勝以上の全馬で、指標の5分位ごとに 3着内率 − 案G見込み（頭数帯×案G順位）/ − 人気見込み（頭数帯×人気）を学習/テスト別に
  2) 案G 3変数に tr_t3（と jt_t3）を足して重みを学習（〜2025/06）し、買い条件と2勝以上で 予想1位3着内・三連複1軸6点・馬連5頭BOX を比較
使い方: python3 analyze/trainer_test.py
"""
import json, re, sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B
import verify.bet_analysis2 as ba2

K_TR, K_JT = 20, 10


def point_in_time():
    """(race_id, 馬番) → 指標。レース日より前の出走だけで数える（同じ日のレースは含めない）"""
    races = []
    for p in (BASE / "cache" / "race_trainer").glob("*.json"):
        rid = p.stem
        rr = BASE / "cache" / "race_result" / f"{rid}.json"
        if not rr.exists():
            continue
        m = re.match(r"(\d+)年(\d+)月(\d+)日", json.loads(rr.read_text()).get("date", ""))
        if not m:
            continue
        races.append((f"{int(m[1]):04d}{int(m[2]):02d}{int(m[3]):02d}", rid, json.loads(p.read_text())["entries"]))
    races.sort()
    tr_n, tr_t3, tr_w = defaultdict(int), defaultdict(int), defaultdict(int)
    jt_n, jt_t3 = defaultdict(int), defaultdict(int)
    tot_n = tot_t3 = tot_w = 0
    out, pending, cur = {}, [], None
    def flush():
        nonlocal tot_n, tot_t3, tot_w
        for t, j, rk in pending:
            top3, win = int(rk is not None and rk <= 3), int(rk == 1)
            tr_n[t] += 1; tr_t3[t] += top3; tr_w[t] += win
            jt_n[(j, t)] += 1; jt_t3[(j, t)] += top3
            tot_n += 1; tot_t3 += top3; tot_w += win
        pending.clear()
    for day, rid, ents in races:
        if day != cur:
            flush(); cur = day
        base3 = tot_t3 / tot_n if tot_n else 0.2
        basew = tot_w / tot_n if tot_n else 0.07
        for e in ents:
            t, j = e.get("trainer_id") or e.get("trainer"), e.get("jockey_id")
            if not t:
                continue
            out[(rid, str(e["horse_num"]))] = dict(
                tr_t3=(tr_t3[t] + K_TR * base3) / (tr_n[t] + K_TR),
                tr_win=(tr_w[t] + K_TR * basew) / (tr_n[t] + K_TR),
                jt_t3=(jt_t3[(j, t)] + K_JT * base3) / (jt_n[(j, t)] + K_JT),
                tr_runs=tr_n[t])
            pending.append((t, j, e.get("rank")))
    flush()
    return out


def attach(df):
    pit = point_in_time()
    rid_of = {r["key"]: r["race_id"] for r in ba2.load_races()}
    keys = list(zip(df["日付"], df["レース名"]))
    rows = [pit.get((rid_of.get(k, ""), str(int(n)))) for k, n in zip(keys, df["馬番"])]
    for c in ("tr_t3", "tr_win", "jt_t3", "tr_runs"):
        df[c] = [r[c] if r else np.nan for r in rows]
    return df


def quintiles(df, title="2勝以上 全馬"):
    d = df.copy()
    d["nb"] = pd.cut(d["出走頭数"].astype(int), [0, 9, 13, 15, 99])
    d["top3"] = (d["実着順"].astype(float) <= 3).astype(float)
    d["pop"] = d["市場人気"].astype(float).clip(upper=12)
    d["exp_g"] = d.groupby(["nb", "r"], observed=True).top3.transform("mean")
    d["exp_p"] = d.groupby(["nb", "pop"], observed=True).top3.transform("mean")
    tr = d.dt < FA.TRAIN_END
    for col, lab in (("tr_t3", "調教師の3着内率"), ("jt_t3", "騎手×調教師の3着内率")):
        x = d[d[col].notna()]
        x = x.assign(q=pd.qcut(x[col], 5, labels=["下位20%", "20〜40%", "40〜60%", "60〜80%", "上位20%"]))
        print(f"\n■ {lab}の5分位（{title} n={len(x)}）  差＝3着内率−見込み（pt・学習/テスト）")
        for q, g in x.groupby("q", observed=True):
            t = g.dt < FA.TRAIN_END
            dg = lambda m, c: (g.top3[m].mean() - g[c][m].mean()) * 100
            print(f"   {q:<7} n={len(g):5d} 指標{g[col].mean()*100:5.1f}% 3着内{g.top3.mean()*100:5.1f}% 平均人気{g['pop'].mean():4.1f}"
                  f" | 案G比 {dg(t|~t,'exp_g'):+5.1f}（{dg(t,'exp_g'):+.1f}/{dg(~t,'exp_g'):+.1f}）"
                  f" | 人気比 {dg(t|~t,'exp_p'):+5.1f}（{dg(t,'exp_p'):+.1f}/{dg(~t,'exp_p'):+.1f}）")


def evaluate(df, col, trio, uma):
    rows = []
    for key, g in df.groupby(["日付", "レース名"]):
        if key not in trio or key not in uma:
            continue
        g = g.sort_values(col, ascending=False)
        P = [int(x) for x in g["馬番"]]
        if len(set(P)) != len(P) or len(P) < 8:
            continue
        fin = g["実着順"].astype(float).values
        tb = {frozenset((P[0],) + c) for c in combinations(P[1:5], 2)}
        ub = {frozenset(c) for c in combinations(P[:5], 2)}
        ct, at = trio[key]; cu, au = uma[key]
        rows.append(dict(dt=g["dt"].iloc[0], n=len(P), grade=g["クラス"].iloc[0] == "重賞", p1=fin[0] <= 3,
                         trio=sum(a for c, a in zip(ct, at) if c in tb), uma=sum(a for c, a in zip(cu, au) if c in ub)))
    return pd.DataFrame(rows)


def line(name, e):
    tr = e.dt < FA.TRAIN_END
    s = f"   {name:<14} n={len(e)} 予想1位3着内 {e.p1.mean()*100:5.1f}%"
    for col, pts, lab in (("trio", 6, "三連複1軸6点"), ("uma", 10, "馬連5頭BOX")):
        pay = e[col]; inv = pts * 100
        roi = lambda m: pay[m].sum() / (m.sum() * inv) * 100
        k = pay.nlargest(3).index
        s += (f" | {lab} {(pay>0).mean()*100:4.1f}% {pay.sum()/(len(e)*inv)*100:4.0f}%（{roi(tr):.0f}/{roi(~tr):.0f}）"
              f"除3 {pay.drop(k).sum()/((len(e)-3)*inv)*100:3.0f}%")
    print(s)


def main():
    df = FA.build()
    df = attach(df)
    print(f"厩舎データの付与率 {df.tr_t3.notna().mean()*100:.1f}%")
    df["tr_t3"] = df.tr_t3.fillna(df.tr_t3.mean()); df["jt_t3"] = df.jt_t3.fillna(df.jt_t3.mean())
    df["tr_win"] = df.tr_win.fillna(df.tr_win.mean())
    u, w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    df["G"] = u
    df["r"] = pd.Series(-u, index=df.index).groupby(df["rid"]).rank(method="first")
    print(f"案G 重み {w}")
    quintiles(df)
    quintiles(df[df["クラス"] == "重賞"], "重賞のみ・見込みも重賞内で計算")
    variants = {"G 現行": "G"}
    for cols, name in ((["v3_c", "rest_sum", "ace", "tr_t3"], "G+調教師"),
                       (["v3_c", "rest_sum", "ace", "tr_t3", "jt_t3"], "G+調教師+騎手×厩舎")):
        df[name], wv = B.fit_util(df, cols, 0.5)
        print(f"{name} 重み {wv}")
        variants[name] = name
    trio, uma, _ = FA.payouts()
    res = {k: evaluate(df, c, trio, uma) for k, c in variants.items()}
    for title, f in (("買い条件（10〜13頭・重賞以外）", lambda e: e[e.n.between(10, 13) & ~e.grade]),
                     ("2勝以上 重賞以外", lambda e: e[~e.grade]),
                     ("重賞のみ", lambda e: e[e.grade])):
        print(f"\n■ {title}")
        for k, e in res.items():
            line(k, f(e))


if __name__ == "__main__":
    main()
