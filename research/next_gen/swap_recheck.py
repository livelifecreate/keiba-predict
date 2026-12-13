"""
第6章 1番人気入れ替え（2026-12-12導入）の再検証
バックテストは確定人気しか無い → 「参考値」。実戦期間（2026-09-27〜）は朝の1番人気（予想時のオッズ記録）で別集計。
出力: out/swap.md, out/swap_results.csv
"""
import csv, glob, json, re
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def patterns(P, F):
    """P: 案G順（馬番）, F: 1番人気の馬番 → {名前: 6点の組}"""
    a = P[0]
    base = C.trio_axis(a, P[1:5])
    out = {"P0 入替なし": base, "P1 5位を1番人気に入替": C.trio_axis(a, P[1:4] + [F])}
    p2 = (base - {frozenset((a, P[3], P[4]))}) | {frozenset((a, P[1], F))}
    p3 = (base - {frozenset((a, P[3], P[4])), frozenset((a, P[2], P[4]))}) | {frozenset((a, P[1], F)), frozenset((a, P[2], F))}
    out["P2 1-4-5→1-2-F"] = p2; out["P3 1-4-5・1-3-5→1-2-F・1-3-F"] = p3
    assert all(len(v) == 6 for v in out.values())
    return out


def evaluate(items, label):
    """items: [(期間, 払戻の取得関数 pay(bets), P, F, fin)]"""
    res = {}
    for name in ("P0 入替なし", "P1 5位を1番人気に入替", "P2 1-4-5→1-2-F", "P3 1-4-5・1-3-5→1-2-F・1-3-F"):
        res[name] = []
    for per, pay, P, F, fin in items:
        for name, b in patterns(P, F).items():
            res[name].append((per, pay(b)))
    p(f"\n### {label}（対象 {len(items)}R）")
    p("| パターン | 的中R | 的中率 | ROI | 学習/テスト | 獲得（R・払戻） | 喪失（R・払戻） | 純増R | 純増収支 | 的中時平均 | 除3ROI |")
    p("|---|---|---|---|---|---|---|---|---|---|---|")
    base = np.array([x for _, x in res["P0 入替なし"]])
    rows = []
    for name, v in res.items():
        per = np.array([a for a, _ in v]); pay = np.array([b for _, b in v], float)
        gain = (pay > 0) & (base == 0); loss = (pay == 0) & (base > 0)
        k = np.argsort(-pay)[:3]; m = np.ones(len(pay), bool); m[k] = False
        roi = lambda mm: pay[mm].sum() / (mm.sum() * 600) * 100 if mm.sum() else float("nan")
        p(f"| {name} | {(pay>0).sum()} | {(pay>0).mean()*100:.1f}% | {roi(np.ones(len(pay),bool)):.0f}% | {roi(per=='train'):.0f}/{roi(per=='test'):.0f} | "
          f"{gain.sum()}・{pay[gain].sum():,.0f} | {loss.sum()}・{base[loss].sum():,.0f} | {gain.sum()-loss.sum():+d} | {pay.sum()-base.sum():+,.0f} | "
          f"{pay[pay>0].mean() if (pay>0).any() else 0:,.0f} | {pay[m].sum()/(m.sum()*600)*100 if m.sum() else float('nan'):.0f}% |")
        rows.append(dict(対象=label, パターン=name, R=len(pay), 的中=int((pay > 0).sum()), ROI=roi(np.ones(len(pay), bool)),
                         獲得=int(gain.sum()), 喪失=int(loss.sum()), 純増収支=float(pay.sum() - base.sum())))
    return rows


def main():
    rs = C.build_races(mode="fixed")["races"]
    p("# 1番人気入れ替えの再検証（第6章）")
    rows = []
    for scope_lab, scope in (("買い条件", C.buy_cond), ("2勝以上・重賞以外", lambda r: not r["grade"])):
        items, comp = [], []
        for r in rs:
            if not scope(r): continue
            fi = C.fav_index(r)
            if fi is None or fi < 5: continue
            P = r["nums"]; F = P[fi]
            items.append((r["period"], (lambda rr: (lambda b: C.pay_of(rr, "trio", b)))(r), P, F, r["fin"]))
            f = r["fin"]
            comp.append(dict(per=r["period"], r5=f[4] <= 3, fav=f[fi] <= 3, both15=(f[0] <= 3) & (f[4] <= 3), both1F=(f[0] <= 3) & (f[fi] <= 3)))
        rows += evaluate(items, f"【参考値・確定人気】{scope_lab}・1番人気が案G6位以下")
        c = pd.DataFrame(comp)
        p(f"\n同じ対象レースでの比較（{scope_lab}・{len(c)}R）: 案G5位の3着内率 {c.r5.mean()*100:.1f}% / 1番人気 {c.fav.mean()*100:.1f}%、"
          f"案G1位との同時好走率 5位 {c.both15.mean()*100:.1f}% / 1番人気 {c.both1F.mean()*100:.1f}%"
          f"（学習: 5位 {c[c.per=='train'].both15.mean()*100:.1f}% / 1番人気 {c[c.per=='train'].both1F.mean()*100:.1f}%、"
          f"テスト: {c[c.per=='test'].both15.mean()*100:.1f}% / {c[c.per=='test'].both1F.mean()*100:.1f}%）")

    # ---- 実戦期間（朝の1番人気）
    day = None; fin_of = {}
    for line in open(C.BASE / "RACE_LOG.md", encoding="utf-8"):
        m = re.match(r"## (\d{4}-\d{2}-\d{2})", line)
        if m: day = m.group(1); continue
        c = [x.strip() for x in line.split("|")]
        if day and len(c) > 11 and c[2].isdigit():
            f = [int(x) for x in re.findall(r"(\d+)番", c[8])]
            if len(f) == 3: fin_of[(day, c[1], int(c[2]))] = (f, "★買い" in c[5], int(c[4]) if c[4].isdigit() else 0, c[3])
    items, items_b = [], []
    for f in sorted(glob.glob(str(C.BASE / "results" / "2026-*" / "*" / "score_*.csv"))):
        mm = re.search(r"_(\d+)R_", f)
        if not mm: continue
        k = (Path(f).parts[-3], Path(f).parts[-2], int(mm.group(1)))
        if k not in fin_of: continue
        rows_ = list(csv.reader(open(f, encoding="utf-8-sig")))
        ix = {c: i for i, c in enumerate(rows_[0])}
        P = [int(r[ix["馬番"]]) for r in rows_[1:] if r and r[0].isdigit()]
        rid = next((x[2] for x in rows_ if x and x[0] == "■レース情報" and len(x) > 2), "")
        snaps = [json.loads(x.read_text()) for x in sorted((C.BASE / "cache/odds_snapshots" / rid).glob("*.json"))] if rid else []
        mor = next((s for s in snaps if s.get("status") == "middle"), None)
        res = next((s for s in reversed(snaps) if s.get("status") == "result"), None)
        if not mor or not res or len(P) < 8: continue
        w = {}
        for h, v in mor["odds"].get("1", {}).items():
            try: w[int(h)] = float(v[0])
            except (TypeError, ValueError, IndexError): pass
        w = {h: o for h, o in w.items() if o > 0}
        if not w: continue
        F = min(w, key=w.get)
        if F not in P or P.index(F) < 5: continue
        fin3, buy, n, name = fin_of[k]
        tri = {}
        for key, v in res["odds"].get("7", {}).items():
            try: tri[frozenset(int(key[i:i+2]) for i in (0, 2, 4))] = float(str(v[0]).replace(",", "")) * 100
            except (TypeError, ValueError, IndexError): pass
        win = frozenset(fin3)
        pay = (lambda win_, tri_: (lambda b: tri_.get(win_, 0) if win_ in b else 0))(win, tri)
        items.append(("live", pay, P, F, None))
        if buy: items_b.append(("live", pay, P, F, None))
    if items:
        rows += evaluate(items, "【実運用可能・朝の1番人気】実戦期間 全レース（2026-10〜）")
    if items_b:
        rows += evaluate(items_b, "【実運用可能・朝の1番人気】実戦期間 買いサインのみ")
    p("\n注意: 実戦期間の払戻は確定オッズ×100（記録がある分のみ）。件数が少なく結論は出せない。")
    C.save_rows(rows, "swap_results.csv")
    (C.OUT / "swap.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
