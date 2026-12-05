"""
オッズ記録で割安な組み合わせを探す（2026-12-05・予備調査）

odds_snapshot.py が10月から記録した「朝（発売中）の全組み合わせオッズ」と「確定オッズ」を使う。
対象: 朝の記録（status=middle）と確定（status=result）がそろい、RACE_LOG に1〜3着があるレース。
払戻 = 的中した組み合わせの確定オッズ×100円（実際の払戻とほぼ同じ）。

A. 市場だけ: 朝のオッズ帯ごとに、その帯の組み合わせを全部100円ずつ買った回収率（組み合わせ馬券の本命・大穴バイアス）
B. 案Gを足す: 勝率 p ∝ exp(1.02·log(市場の単勝確率) + b·案G効用)、案G効用=(総合点−50)/10。
   組み合わせ確率は Harville 式で出すが、Harville の癖（人気馬の2・3着確率を高く見る）を打ち消すため
   「案G入り Harville ÷ 市場のみ Harville」の比だけを使い、市場の組み合わせ確率（朝オッズから）に掛ける。
   比で5区分（事前固定: 〜0.9 / 0.9〜0.97 / 0.97〜1.03 / 1.03〜1.1 / 1.1〜）し、区分ごとの回収率を見る。
   b は 0.11（ev_betting_test.py で学習した値）と 0.5（案G寄り）の2通り。
券種: 馬連（type 4）・三連複（type 7）。
使い方: python3 analyze/combo_value_test.py
"""
import csv, glob, json, re, sys
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd

BASE = Path(__file__).resolve().parent.parent
SNAP = BASE / "cache" / "odds_snapshots"
A_MKT = 1.02
BANDS = {"4": [0, 10, 30, 60, 100, 200, 1e9], "7": [0, 20, 50, 100, 300, 1000, 1e9]}
RATIO_BINS = [0, 0.9, 0.97, 1.03, 1.1, 1e9]


def race_log():
    out, day = {}, None
    for line in open(BASE / "RACE_LOG.md", encoding="utf-8"):
        m = re.match(r"## (\d{4}-\d{2}-\d{2})", line)
        if m:
            day = m.group(1); continue
        c = [x.strip() for x in line.split("|")]
        if day and len(c) > 9 and c[2].isdigit():
            fin = [int(x) for x in re.findall(r"(\d+)番", c[8])]
            if len(fin) == 3:
                out[(day, c[1], int(c[2]))] = fin
    return out


def csv_info():
    """race_id → (日付, 場, R, {馬番: 総合点})"""
    out = {}
    for p in glob.glob(str(BASE / "results" / "2026-*" / "*" / "score_*.csv")):
        rows = list(csv.reader(open(p, encoding="utf-8-sig")))
        if not rows or "総合点" not in rows[0]:
            continue
        ix = {c: i for i, c in enumerate(rows[0])}
        rid = next((r[2] for r in rows if r and r[0] == "■レース情報" and len(r) > 2), "")
        pts = {}
        for r in rows[1:]:
            if r and r[0].isdigit():
                try:
                    pts[int(r[ix["馬番"]])] = float(r[ix["総合点"]])
                except ValueError:
                    pass
        m = re.search(r"_(\d+)R_", p)
        out[rid] = (Path(p).parts[-3], Path(p).parts[-2], int(m.group(1)), pts)
    return out


def snaps(rid):
    fs = sorted((SNAP / rid).glob("*.json"))
    ds = [json.loads(f.read_text()) for f in fs]
    mor = next((d for d in ds if d.get("status") == "middle"), None)
    fin = next((d for d in reversed(ds) if d.get("status") == "result"), None)
    return mor, fin


def fodds(v):
    try:
        x = float(v[0]); return x if x > 0 else None
    except (TypeError, ValueError, IndexError):
        return None


def harville(p, k):
    """馬番→勝率 の dict から、k頭の組（順不同）の確率 dict"""
    keys = list(p)
    out = {}
    for c in combinations(keys, k):
        s = 0.0
        for perm in __import__("itertools").permutations(c):
            pr, rem = 1.0, 1.0
            for h in perm:
                if rem <= 1e-12:
                    pr = 0; break
                pr *= p[h] / rem; rem -= p[h]
            s += pr
        out[frozenset(c)] = s
    return out


def main():
    log, info = race_log(), csv_info()
    rowsA, rowsB = [], []
    used = 0
    for rid in sorted(p.name for p in SNAP.iterdir()):
        if rid not in info:
            continue
        day, venue, R, pts = info[rid]
        fin3 = log.get((day, venue, R))
        mor, fin = snaps(rid)
        if not fin3 or not mor or not fin:
            continue
        w = {int(k): fodds(v) for k, v in mor["odds"].get("1", {}).items()}
        w = {k: v for k, v in w.items() if v and k in pts}
        if len(w) < 6:
            continue
        used += 1
        q = {k: 1 / v for k, v in w.items()}; sq = sum(q.values()); q = {k: v / sq for k, v in q.items()}
        u = {k: (pts[k] - 50) / 10 for k in w}; um = np.mean(list(u.values()))
        H = {}
        for t, k in (("4", 2), ("7", 3)):
            H[(t, "mkt")] = harville(q, k)
            for b in (0.11, 0.5):
                z = {h: A_MKT * np.log(q[h]) + b * (u[h] - um) for h in q}
                zm = max(z.values()); e = {h: np.exp(z[h] - zm) for h in z}; se = sum(e.values())
                H[(t, b)] = harville({h: e[h] / se for h in e}, k)
        for t, k in (("4", 2), ("7", 3)):
            win = frozenset(fin3[:k])
            mo = {frozenset(int(key[i:i+2]) for i in range(0, 2 * k, 2)): fodds(v) for key, v in mor["odds"].get(t, {}).items()}
            mo = {c: o for c, o in mo.items() if o and c <= set(w)}
            fo = {frozenset(int(key[i:i+2]) for i in range(0, 2 * k, 2)): fodds(v) for key, v in fin["odds"].get(t, {}).items()}
            pay_win = (fo.get(win) or 0) * 100
            if not mo or win not in mo or not pay_win:
                continue
            for c, o in mo.items():
                hit = c == win
                pay = pay_win if hit else 0.0
                rowsA.append(dict(t=t, odds=o, hit=hit, pay=pay))
                rm = H[(t, "mkt")].get(c, 0)
                if rm <= 0:
                    continue
                rowsB.append(dict(t=t, odds=o, hit=hit, pay=pay,
                                  r011=H[(t, 0.11)].get(c, 0) / rm, r05=H[(t, 0.5)].get(c, 0) / rm))
    A, Bd = pd.DataFrame(rowsA), pd.DataFrame(rowsB)
    name = {"4": "馬連", "7": "三連複"}
    print(f"対象 {used}R（朝と確定のオッズ・結果がそろうレース）")
    for t in ("4", "7"):
        a = A[A.t == t]
        print(f"\n■ A. {name[t]}: 朝のオッズ帯ごとに全組み合わせを買った場合（{a.hit.sum()}R分の的中）")
        a = a.assign(band=pd.cut(a.odds, BANDS[t]))
        g = a.groupby("band", observed=True).agg(点数=("hit", "size"), 的中=("hit", "sum"), 払戻=("pay", "sum"))
        g["回収率"] = (g.払戻 / (g.点数 * 100) * 100).round(0)
        print(g.to_string())
        for col, lab in (("r011", "b=0.11（学習値）"), ("r05", "b=0.5（案G寄り）")):
            bb = Bd[Bd.t == t].assign(bin=lambda x: pd.cut(x[col], RATIO_BINS))
            g = bb.groupby("bin", observed=True).agg(点数=("hit", "size"), 的中=("hit", "sum"), 払戻=("pay", "sum"),
                                                     平均オッズ=("odds", "median"))
            g["回収率"] = (g.払戻 / (g.点数 * 100) * 100).round(0)
            print(f"\n■ B. {name[t]}: 案Gが市場より高く見た度合い（{lab}）")
            print(g.to_string())


if __name__ == "__main__":
    main()
