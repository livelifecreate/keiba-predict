"""
第5章 三連複1軸6点（入替なし）の不的中原因分析
出力: out/failure_races.csv（レースごと）, out/failure.md
"""
from itertools import combinations
import numpy as np, pandas as pd
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def style(c1r):
    if c1r is None or np.isnan(c1r): return "不明"
    return "逃げ" if c1r <= 0.12 else ("先行" if c1r <= 0.35 else ("差し" if c1r <= 0.65 else "追込"))


def main():
    rs = [r for r in C.build_races(mode="fixed")["races"] if C.buy_cond(r)]
    recs, combo = [], {c: [] for c in combinations(range(1, 5), 2)}
    for r in rs:
        P, fin, u = r["nums"], r["fin"], r["u"]
        rank_of = {h: i + 1 for i, h in enumerate(P)}
        order = sorted([(fin[i], P[i]) for i in range(len(P)) if fin[i] <= 3])
        top3 = [h for _, h in order]
        tr = sorted(rank_of[h] for h in top3)            # 3着内馬の案G順位
        pay = C.pay_of(r, "trio", C.trio_axis(P[0], P[1:5]))
        axis_ok = fin[0] <= 3
        in25 = sum(1 for x in tr if 2 <= x <= 5)
        if pay > 0: cat = "A 的中"
        elif axis_ok and in25 == 1: cat = "B 軸好走・相手1頭不足"
        elif axis_ok and in25 == 0: cat = "C 軸好走・相手2頭不足"
        elif not axis_ok and in25 == 3: cat = "D 軸不発・2〜5位から3頭"
        elif not axis_ok and in25 == 2: cat = "E 軸不発・2〜5位から2頭"
        else: cat = "F その他"
        fi = C.fav_index(r)
        sty = [style(f["c1r"]) for f in r["feats"]]
        def would(ax, rel):
            return C.pay_of(r, "trio", C.trio_axis(ax, rel))
        rec = dict(
            race_id=r["rid"], 日付=r["day"], 期間=r["period"], 場=r["venue"], 頭数=r["n"], 芝ダ=r["surf"], クラス=r["cls"],
            分類=cat, 着順1_3の案G順位="-".join(str(rank_of[h]) for h in top3), 予想1位の着順=int(fin[0]),
            上位5頭の3着内頭数=sum(1 for x in tr if x <= 5), 必要な最低順位範囲=max(tr) if tr else None,
            **{f"案G{i+1}位の着順": int(fin[i]) for i in range(10)},
            u1_u2=float(u[0] - u[1]), u5_u6=float(u[4] - u[5]),
            逃げ=sty.count("逃げ"), 先行=sty.count("先行"), 差し=sty.count("差し"), 追込=sty.count("追込"),
            確定払戻_三連複=sum(a for _, a in r["pay_trio"]), 払戻_現行6点=pay,
            拾える_6位追加=would(P[0], P[1:6]) > 0 and pay == 0, 拾える_7位追加=would(P[0], P[1:7]) > 0 and would(P[0], P[1:6]) == 0,
            拾える_5位を1番人気=(fi is not None and fi >= 5 and would(P[0], P[1:4] + [P[fi]]) > 0 and pay == 0),
            拾える_軸2位=would(P[1], [P[0]] + P[2:5]) > 0 and pay == 0, 失う_軸2位=pay > 0 and would(P[1], [P[0]] + P[2:5]) == 0,
            払戻_軸2位=would(P[1], [P[0]] + P[2:5]), 払戻_相手2to6=would(P[0], P[1:6]), 払戻_相手2to7=would(P[0], P[1:7]),
            fav_rank=(fi + 1) if fi is not None else None)
        recs.append(rec)
        for (a, b) in combo:
            c = frozenset((P[0], P[a], P[b]))
            combo[(a, b)].append(C.pay_of(r, "trio", {c}))
    d = pd.DataFrame(recs)
    d.to_csv(C.OUT / "failure_races.csv", index=False, encoding="utf-8-sig")
    p(f"# 不的中原因分析（三連複1軸6点・入替なし・買い条件 {len(d)}R）\n")
    p("## 1. 排他分類")
    p("| 分類 | R | 割合 | 学習 | テスト | 平均 u1−u2 | 平均 u5−u6 | 平均人気（予想1位） |")
    p("|---|---|---|---|---|---|---|---|")
    pop1 = {r["rid"]: r["pop"][0] for r in rs}
    d["p1pop"] = d.race_id.map(pop1)
    for cat, g in d.groupby("分類"):
        p(f"| {cat} | {len(g)} | {len(g)/len(d)*100:.1f}% | {(g.期間=='train').sum()} | {(g.期間=='test').sum()} | {g.u1_u2.mean():.3f} | {g.u5_u6.mean():.3f} | {g.p1pop.mean():.1f} |")
    p("\n## 2. 事後に拾えたレース（現行で外れたもののうち）")
    lost = int(d.失う_軸2位.sum())
    p("| 変更 | 拾えたR | その払戻合計 | 追加点数 | 変更後の買い条件全体 ROI |")
    p("|---|---|---|---|---|")
    base_pay = d.払戻_現行6点.sum()
    p(f"| 相手に6位を追加（10点） | {int(d.拾える_6位追加.sum())} | {d.loc[d.拾える_6位追加,'払戻_相手2to6'].sum():,.0f} | +4 | {d.払戻_相手2to6.sum()/(len(d)*1000)*100:.0f}% |")
    p(f"| 相手に7位も追加（15点） | {int(d.拾える_7位追加.sum())}（6位追加で拾えない分） | {d.loc[d.拾える_7位追加,'払戻_相手2to7'].sum():,.0f} | +9 | {d.払戻_相手2to7.sum()/(len(d)*1500)*100:.0f}% |")
    p(f"| 5位を1番人気に入替（確定人気・参考） | {int(d.拾える_5位を1番人気.sum())} | — | 0 | — |")
    p(f"| 軸を2位に変更 | {int(d.拾える_軸2位.sum())}（失う既存的中 {lost}） | {d.loc[d.拾える_軸2位,'払戻_軸2位'].sum():,.0f} | 0 | {d.払戻_軸2位.sum()/(len(d)*600)*100:.0f}% |")
    p(f"\n現行6点の払戻合計 {base_pay:,.0f}円（ROI {base_pay/(len(d)*600)*100:.0f}%）。")

    p("\n## 3. 予想時点で見分けられるか（事前の指標で分けたときの起こりやすさ）")
    d["gap56_q"] = pd.qcut(d.u5_u6, 3, labels=["小", "中", "大"])
    d["gap12_q"] = pd.qcut(d.u1_u2, 3, labels=["小", "中", "大"])
    d["r6_t3"] = d["案G6位の着順"] <= 3
    d["axis_fail"] = d["予想1位の着順"] > 3
    p("| 事前の指標（3分位） | R | 6位が3着内 | 6位追加で新たに的中 | 軸の不発 | 軸2位で新たに的中 |")
    p("|---|---|---|---|---|---|")
    for col, lab in (("gap56_q", "u5−u6（5位と6位の差）"), ("gap12_q", "u1−u2（1位と2位の差）")):
        for q, g in d.groupby(col, observed=True):
            tr = g.期間 == "train"
            p(f"| {lab} {q} | {len(g)} | {g.r6_t3.mean()*100:.0f}%（学{g.r6_t3[tr].mean()*100:.0f}/テ{g.r6_t3[~tr].mean()*100:.0f}） | {int(g.拾える_6位追加.sum())} | "
              f"{g.axis_fail.mean()*100:.0f}%（学{g.axis_fail[tr].mean()*100:.0f}/テ{g.axis_fail[~tr].mean()*100:.0f}） | {int(g.拾える_軸2位.sum())} |")
    p("\n事前の指標で分けても、6位の3着内率・軸の不発率に一貫した差がなければ、事後に拾えたレースを予想時点で選び出すことはできない。")

    p("\n## 4. 6点それぞれの成績（軸＋相手の組み合わせ）")
    p("| 組み合わせ（案G順位） | 的中R | 的中率 | 払戻合計 | この1点のROI | 6点の払戻に占める割合 |")
    p("|---|---|---|---|---|---|")
    tot = sum(sum(v) for v in combo.values())
    for (a, b), v in sorted(combo.items()):
        v = np.array(v)
        p(f"| 1-{a+1}-{b+1} | {(v>0).sum()} | {(v>0).mean()*100:.1f}% | {v.sum():,.0f} | {v.sum()/(len(v)*100)*100:.0f}% | {v.sum()/tot*100:.0f}% |")

    p("\n## 5. 不的中を減らすための仮説（このあと案I・J・K で検証）")
    p("- B（相手1頭不足）が最多なら、相手の選び方（案J の組み合わせ選択）で拾える余地がある。ただし相手を増やすと点数が増える。")
    p("- D/E（軸不発）が一定数あるなら、軸の信頼度（案I）で軸の変更・見送りを判断する余地がある。")
    p("- 事前の指標（u5−u6・u1−u2）で差が出ないなら、レース選別（案K）でも識別は難しい。")
    (C.OUT / "failure.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
