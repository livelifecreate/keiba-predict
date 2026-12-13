"""
第12章 朝オッズ（予想時）と確定オッズの比較（実戦期間・探索的）。
cache/odds_snapshots の最初の発売中記録（middle）と最後の結果記録（result）、RACE_LOG の1〜3着を使う。
出力: out/odds_morning.md, out/odds_morning_horses.csv
"""
import csv, glob, json, re
from pathlib import Path
import numpy as np, pandas as pd
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def win_odds(snap):
    w = {}
    for h, v in snap["odds"].get("1", {}).items():
        try:
            o = float(v[0])
            if o > 0: w[int(h)] = o
        except (TypeError, ValueError, IndexError):
            pass
    return w


def main():
    day = None; top3 = {}
    for line in open(C.BASE / "RACE_LOG.md", encoding="utf-8"):
        m = re.match(r"## (\d{4}-\d{2}-\d{2})", line)
        if m: day = m.group(1); continue
        c = [x.strip() for x in line.split("|")]
        if day and len(c) > 11 and c[2].isdigit():
            f = [int(x) for x in re.findall(r"(\d+)番", c[8])]
            if len(f) == 3: top3[(day, c[1], int(c[2]))] = (f, "★買い" in c[5])
    recs, races = [], []
    for f in sorted(glob.glob(str(C.BASE / "results" / "2026-*" / "*" / "score_*.csv"))):
        mm = re.search(r"_(\d+)R_", f)
        if not mm: continue
        k = (Path(f).parts[-3], Path(f).parts[-2], int(mm.group(1)))
        if k not in top3: continue
        rows = list(csv.reader(open(f, encoding="utf-8-sig")))
        ix = {c: i for i, c in enumerate(rows[0])}
        P = [int(r[ix["馬番"]]) for r in rows[1:] if r and r[0].isdigit()]
        rid = next((x[2] for x in rows if x and x[0] == "■レース情報" and len(x) > 2), "")
        snaps = [json.loads(x.read_text()) for x in sorted((C.BASE / "cache/odds_snapshots" / rid).glob("*.json"))] if rid else []
        mor = next((s for s in snaps if s.get("status") == "middle"), None)
        res = next((s for s in reversed(snaps) if s.get("status") == "result"), None)
        if not mor or not res: continue
        wm, wf = win_odds(mor), win_odds(res)
        if len(wm) < 5 or len(wf) < 5: continue
        t3, buy = top3[k]
        fm, ff = min(wm, key=wm.get), min(wf, key=wf.get)
        pm = {h: 1 / o for h, o in wm.items()}; sm = sum(pm.values())
        pf = {h: 1 / o for h, o in wf.items()}; sf = sum(pf.values())
        races.append(dict(day=k[0], rid=rid, buy=buy, n=len(wf), fav_same=fm == ff, fav_m_t3=fm in t3, fav_f_t3=ff in t3,
                          G1_m_rank=sorted(wm, key=wm.get).index(P[0]) + 1 if P and P[0] in wm else None,
                          G1_f_rank=sorted(wf, key=wf.get).index(P[0]) + 1 if P and P[0] in wf else None,
                          ffav_rank=P.index(ff) + 1 if ff in P else None, mfav_rank=P.index(fm) + 1 if fm in P else None,
                          t_mor=mor["fetched_at"]))
        for h in wf:
            if h not in wm: continue
            recs.append(dict(day=k[0], rid=rid, h=h, o_m=wm[h], o_f=wf[h], r=wf[h] / wm[h], pm=pm[h] / sm, pf=pf[h] / sf,
                             y=h in t3, win=h == t3[0], grank=P.index(h) + 1 if h in P else None))
    R = pd.DataFrame(races); H = pd.DataFrame(recs)
    H.to_csv(C.OUT / "odds_morning_horses.csv", index=False, encoding="utf-8-sig")
    p("# 朝オッズと確定オッズ（第12章・実戦期間・探索的）\n")
    p(f"対象: 朝の発売中オッズと確定オッズの両方がある {len(R)}R・{len(H)}頭（{R.day.min()}〜{R.day.max()}）。朝の記録時刻の中央値 {sorted(pd.to_datetime(R.t_mor).dt.strftime('%H:%M'))[len(R)//2]}。\n")
    p("## 1. 1番人気の入れ替わり")
    p(f"- 朝と確定で1番人気が同じ: {R.fav_same.mean()*100:.0f}%（{R.fav_same.sum()}/{len(R)}R）")
    p(f"- 朝の1番人気の3着内率 {R.fav_m_t3.mean()*100:.0f}% / 確定の1番人気 {R.fav_f_t3.mean()*100:.0f}%")
    p(f"- 確定の1番人気が案G6位以下: {(R.ffav_rank>=6).sum()}R / 朝の1番人気が案G6位以下: {(R.mfav_rank>=6).sum()}R（入替の判定は朝の人気で行うため、ずれる）")
    p("\n## 2. 朝→確定のオッズの動きと3着内率")
    H["帯"] = pd.cut(H.r, [0, 0.7, 0.9, 1.1, 1.4, 99], labels=["大きく下がった(<0.7)", "下がった(0.7-0.9)", "ほぼ同じ", "上がった(1.1-1.4)", "大きく上がった(>1.4)"])
    p("| 確定÷朝 | 頭数 | 3着内率 | 朝オッズからの見込み | 確定オッズからの見込み | 勝率 |")
    p("|---|---|---|---|---|---|")
    for b, g in H.groupby("帯", observed=True):
        # 3着内の見込み ≒ 勝率の3倍に上限1（粗い近似）
        p(f"| {b} | {len(g)} | {g.y.mean()*100:.1f}% | {np.minimum(g.pm*3,1).mean()*100:.1f}% | {np.minimum(g.pf*3,1).mean()*100:.1f}% | {g.win.mean()*100:.1f}% |")
    ll = lambda pr: -np.mean(np.log(np.where(H.win, np.clip(pr, 1e-6, 1), 1)))  # 勝ち馬の確率の対数（レースごと合計と同じ順序）
    lm = -np.log(H.loc[H.win, "pm"]).mean(); lf = -np.log(H.loc[H.win, "pf"]).mean()
    p(f"\n勝ち馬に付いていた確率の対数損失: 朝 {lm:.3f} / 確定 {lf:.3f}（小さいほど良い。確定のほうが情報が多い）")
    p("\n## 3. 案G1位の人気の動き")
    p(f"- 案G1位の朝の人気（平均）{R.G1_m_rank.mean():.2f} → 確定 {R.G1_f_rank.mean():.2f}")
    g1 = H[H.grank == 1]
    p(f"- 案G1位で確定オッズが朝より下がった馬 {int((g1.r<0.9).sum())}頭: 3着内率 {g1[g1.r<0.9].y.mean()*100:.0f}% / 上がった馬 {int((g1.r>1.1).sum())}頭: {g1[g1.r>1.1].y.mean()*100:.0f}%")
    p("\n件数が少ないため、オッズの動きを買い方の判断に使う根拠にはならない（記録の継続が前提）。")
    p("\n## 4. 記録の仕様（今後）")
    p("- 予想時（朝）に全券種オッズ（status=middle）、結果記録時に確定（status=result）を `cache/odds_snapshots/{race_id}/{日時}.json` に保存（既存の odds_snapshot.py のまま）。")
    p("- 追加推奨: 発走30分前に1回（単勝・複勝のみで可）。朝→直前→確定の3点があれば、締切直前の動きの情報量を測れる。")
    p("- 1番人気入替の判定・並行記録（shadow_log.py）は予想時点の朝オッズのみを使う。確定オッズは検証の払戻計算にのみ使う。")
    (C.OUT / "odds_morning.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
