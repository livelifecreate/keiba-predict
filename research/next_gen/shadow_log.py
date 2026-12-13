"""
並行記録（シャドー運用）: 本番の予想CSVを読むだけで、候補案の買い目を別ファイルに記録する。本番の処理・買い目は一切変更しない。
  記録:   python3 research/next_gen/shadow_log.py --date 2026-12-20            → research/next_gen/shadow/{日付}.csv
  採点:   python3 research/next_gen/shadow_log.py --date 2026-12-20 --score    （結果記録後。RACE_LOG の着順と確定オッズで払戻を計算）
  集計:   python3 research/next_gen/shadow_log.py --summary
使うのは予想時点の情報だけ（案Gの総合点・朝の単勝オッズ）。案I（軸のモデル）は予想時の特徴量の計算が必要なため未対応。
"""
import argparse, csv, glob, json, re
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd

BASE = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "shadow"
S5_TH = 0.634      # 案K: 学習期間の重賞以外の中央値（plan_k.py / integrate.py）


def read_csv(f):
    rows = list(csv.reader(open(f, encoding="utf-8-sig")))
    ix = {c: i for i, c in enumerate(rows[0])}
    hs = [r for r in rows[1:] if r and r[0].isdigit()]
    P = [int(r[ix["馬番"]]) for r in hs]
    u = np.array([(float(r[ix["総合点"]]) - 50) / 10 if r[ix["総合点"]] else np.nan for r in hs])
    info = next((x for x in rows if x and x[0] == "■レース情報"), [])
    sign = next((x for x in rows if x and x[0] == "■買いサイン"), [])
    return P, u, (info[2] if len(info) > 2 else ""), (info[1] if len(info) > 1 else ""), (len(sign) > 1 and "見送り" not in sign[1])


def morning_fav(rid):
    for s in sorted((BASE / "cache/odds_snapshots" / rid).glob("*.json")):
        d = json.loads(s.read_text())
        if d.get("status") != "middle": continue
        w = {}
        for h, v in d["odds"].get("1", {}).items():
            try:
                if float(v[0]) > 0: w[int(h)] = float(v[0])
            except (TypeError, ValueError, IndexError): pass
        if w:
            m = min(w.values()); f = [h for h, o in w.items() if o == m]
            return f[0] if len(f) == 1 else None
    return None


def bets(P, u, surf, fav):
    ax = P[0]; rel = P[1:5]
    trio = lambda a, r: ["-".join(map(str, sorted((a, x, y)))) for x, y in combinations(r, 2)]
    prod_rel = rel if (fav is None or fav in P[:5]) else P[1:4] + [fav]
    pr = np.exp(u - np.nanmax(u)); pr = pr / np.nansum(pr)
    s5 = float(np.sort(pr)[::-1][:5].sum())
    out = {"本番 三連複1軸6点（入替あり）": ("三連複", trio(ax, prod_rel)),
           "G0 三連複1軸6点（入替なし）": ("三連複", trio(ax, rel)),
           "H 芝=三連複6点/ダ=単勝1位": ("三連複", trio(ax, rel)) if surf.startswith("芝") else ("単勝", [str(ax)]),
           "K S5≧閾値なら三連複6点": ("三連複", trio(ax, rel)) if s5 >= S5_TH else ("見送り", []),
           "H+K": (("三連複", trio(ax, rel)) if surf.startswith("芝") else ("単勝", [str(ax)])) if s5 >= S5_TH else ("見送り", [])}
    return out, s5


def record(date):
    OUT.mkdir(exist_ok=True)
    rows = []
    for f in sorted(glob.glob(str(BASE / "results" / date / "*" / "score_*.csv"))):
        mm = re.search(r"_(\d+)R_", f)
        if not mm: continue
        P, u, rid, surf, buy = read_csv(f)
        if not buy or len(P) < 5 or np.isnan(u[:6]).any(): continue
        fav = morning_fav(rid)
        b, s5 = bets(P, u, surf, fav)
        for name, (kind, combos) in b.items():
            rows.append(dict(日付=date, 場=Path(f).parts[-2], R=int(mm.group(1)), race_id=rid, 芝ダ=surf, S5=round(s5, 3), 朝の1番人気=fav,
                             案=name, 券種=kind, 買い目=" ".join(combos), 点数=len(combos)))
    if not rows:
        print("買いサインのレースなし"); return
    pd.DataFrame(rows).to_csv(OUT / f"{date}.csv", index=False, encoding="utf-8-sig")
    print(f"記録: {OUT / (date + '.csv')}（{len(rows)}行・{len(set(r['race_id'] for r in rows))}R）")


def score(date):
    f = OUT / f"{date}.csv"
    if not f.exists() or f.stat().st_size < 10:
        print("記録なし（買いサインのレースが無い日）"); return
    d = pd.read_csv(f, dtype={"race_id": str, "買い目": str})
    day = None; top3 = {}
    for line in open(BASE / "RACE_LOG.md", encoding="utf-8"):
        m = re.match(r"## (\d{4}-\d{2}-\d{2})", line)
        if m: day = m.group(1); continue
        c = [x.strip() for x in line.split("|")]
        if day == date and len(c) > 11 and c[2].isdigit():
            t = [int(x) for x in re.findall(r"(\d+)番", c[8])]
            if len(t) == 3: top3[(c[1], int(c[2]))] = t
    pays = []
    for _, r in d.iterrows():
        t = top3.get((r["場"], r["R"]))
        snap = [json.loads(x.read_text()) for x in sorted((BASE / "cache/odds_snapshots" / r["race_id"]).glob("*.json"))]
        res = next((s for s in reversed(snap) if s.get("status") == "result"), None)
        pay = np.nan
        if t and res:
            pay = 0.0
            if r["券種"] == "三連複":
                key = "-".join(map(str, sorted(t)))
                if key in str(r["買い目"]).split():
                    v = res["odds"].get("7", {}).get("".join(f"{x:02d}" for x in sorted(t)))
                    pay = float(str(v[0]).replace(",", "")) * 100 if v else np.nan
            elif r["券種"] == "単勝" and str(t[0]) == str(r["買い目"]):
                v = res["odds"].get("1", {}).get(f"{t[0]:02d}")
                pay = float(v[0]) * 100 if v else np.nan
        pays.append(pay)
    d["投資"] = d["点数"] * 100; d["払戻"] = pays
    d.to_csv(f, index=False, encoding="utf-8-sig")
    print(d.groupby("案")[["投資", "払戻"]].sum())


def summary():
    fs = sorted(OUT.glob("*.csv"))
    if not fs: print("記録なし"); return
    d = pd.concat([pd.read_csv(f) for f in fs])
    d = d[d.get("払戻").notna()] if "払戻" in d else d
    g = d.groupby("案").agg(R=("race_id", "nunique"), 投資=("投資", "sum"), 払戻=("払戻", "sum"), 的中=("払戻", lambda x: (x > 0).sum()))
    g["ROI"] = g.払戻 / g.投資 * 100
    print(g)


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--date"); a.add_argument("--score", action="store_true"); a.add_argument("--summary", action="store_true")
    x = a.parse_args()
    if x.summary: summary()
    elif x.score: score(x.date)
    else: record(x.date)
