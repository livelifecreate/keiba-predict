"""
案H 芝・ダート別の券種切り替え（第4章）。資料を見た後の仮説なので、過去成績だけで採用しない。
出力: out/plan_h.md, out/plan_h_results.csv
"""
import numpy as np, pandas as pd
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def tan1(r):
    return [("tan", {r["nums"][0]}, 100)]


def mk(turf, dirt):
    return lambda r: (turf(r) if r["surf"] == "芝" else dirt(r))


STRATS = {
    "H0 現行（三連複6点＋馬連BOX）": C.G0,
    "H0t 現行の三連複6点のみ": C.G0_trio,
    "H1 芝 三連複6点 / ダ 単勝1位": mk(C.G0_trio, tan1),
    "H2 芝 三連複6点 / ダ 見送り": mk(C.G0_trio, lambda r: []),
    "H3 芝 三連複6点＋馬連BOX / ダ 単勝1位": mk(C.G0, tan1),
}


def scaled(fn, target):
    """1Rの投資額を target 円にそろえる。理論値（比例配分）と、100円単位の実運用値（1点あたり100円単位で切り捨て・最低100円）"""
    def th(r):
        b = fn(r)
        tot = sum(len(c) * u for _, c, u in b)
        return [(k, c, u * target / tot) for k, c, u in b] if tot else []
    def real(r):
        b = fn(r)
        tot = sum(len(c) * u for _, c, u in b)
        if not tot: return []
        return [(k, c, max(100, int(u * target / tot / 100) * 100)) for k, c, u in b]
    return th, real


def main():
    rs = C.build_races(mode="fixed")["races"]
    base, n0 = C.run_strategy(rs, C.G0)
    rows = []
    p("# 案H 芝・ダート別券種切り替え（買い条件 535R・修正版データ）\n")
    p("※ 資料を見たあとに立てた仮説（事後仮説）。過去成績だけでは本番に採用しない。\n")
    p("## 1. 100円固定")
    for name, fn in STRATS.items():
        d, n = C.run_strategy(rs, fn)
        rows.append(C.summarize(name, d, n, base=base, group="100円固定"))
    p(C.md_table(rows))
    p("## 2. 1Rの投資額を600円にそろえた場合（理論値＝比例配分 / 実運用値＝100円単位）")
    rows2 = []
    for name, fn in STRATS.items():
        th, real = scaled(fn, 600)
        for lab, f in (("理論", th), ("実運用", real)):
            d, n = C.run_strategy(rs, f)
            rows2.append(C.summarize(f"{name}［{lab}］", d, n, base=None, group=f"600円正規化・{lab}"))
    p(C.md_table(rows2, cols=("案", "R", "的中率", "ROI", "ROI_train", "ROI_test", "除3ROI", "最大DD", "R当たり収支")))
    p("ROI は比率なので、1券種だけのレースでは正規化しても変わらない。正規化で変わるのは、複数券種を混ぜたときの総額の配分と収支の大きさ。")

    # ---- 芝とダートの比較
    p("## 3. 芝とダートの違い（三連複1軸6点・入替なし）")
    recs = []
    for r in rs:
        if not C.buy_cond(r): continue
        P = r["nums"]; fin = r["fin"]
        top3 = set(np.array(P)[fin <= 3])
        pay = C.pay_of(r, "trio", C.trio_axis(P[0], P[1:5]))
        recs.append(dict(surf=r["surf"], n=r["n"], cls=r["cls"], period=r["period"], axis_t3=fin[0] <= 3,
                         relay_cap=len(top3 & set(P[1:5])), pay=pay, hit=pay > 0, p1pop=r["pop"][0],
                         top5pop=r["pop"][:5].mean(), fav_in5=bool((r["pop"][:5] == 1).any())))
    d = pd.DataFrame(recs)
    p("| 区分 | R | 軸の3着内率 | 相手4頭の3着内捕捉（平均頭数） | 的中率 | ROI | 学習/テスト | 的中時平均 | 的中時中央値 | 除3 | 予想1位の平均人気 | 上位5頭の平均人気 | 1番人気が上位5頭 |")
    p("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for s in ("芝", "ダ"):
        x = d[d.surf == s]
        tr, te = x[x.period == "train"], x[x.period == "test"]
        roi = lambda y: y.pay.sum() / (len(y) * 600) * 100
        k = x.pay.nlargest(3).index
        hp = x.pay[x.hit]
        p(f"| {s} | {len(x)} | {x.axis_t3.mean()*100:.1f}% | {x.relay_cap.mean():.2f} | {x.hit.mean()*100:.1f}% | {roi(x):.0f}% | {roi(tr):.0f}/{roi(te):.0f} | "
          f"{hp.mean():,.0f} | {hp.median():,.0f} | {x.pay.drop(k).sum()/((len(x)-3)*600)*100:.0f}% | {x.p1pop.mean():.1f} | {x.top5pop.mean():.1f} | {x.fav_in5.mean()*100:.0f}% |")
    p("\n### 交絡の確認（頭数・クラス別の三連複ROI と 軸の3着内率）")
    p("| 層 | 芝 R | 芝 軸3着内 | 芝 ROI | ダ R | ダ 軸3着内 | ダ ROI |")
    p("|---|---|---|---|---|---|---|")
    for col, vals in (("n", [10, 11, 12, 13]), ("cls", ["2勝クラス", "3勝クラス", "OP"])):
        for v in vals:
            a, b = d[(d[col] == v) & (d.surf == "芝")], d[(d[col] == v) & (d.surf == "ダ")]
            f = lambda y: (f"{len(y)} | {y.axis_t3.mean()*100:.0f}% | {y.pay.sum()/(len(y)*600)*100:.0f}%" if len(y) else "0 | — | —")
            p(f"| {'頭数' if col=='n' else 'クラス'} {v} | {f(a)} | {f(b)} |")
    # 標準化（芝の頭数×クラス構成にダートを合わせた ROI）
    w = d[d.surf == "芝"].groupby(["n", "cls"]).size()
    gd = d[d.surf == "ダ"].groupby(["n", "cls"]).agg(inv=("pay", "size"), pay=("pay", "sum"))
    j = gd.join(w.rename("w"), how="inner")
    std = (j.pay / j.inv * j.w).sum() / j.w.sum() / 600 * 100
    p(f"\n- ダートを芝と同じ頭数×クラス構成に重み付けし直したROI: {std:.0f}%（素のダート {d[d.surf=='ダ'].pay.sum()/(len(d[d.surf=='ダ'])*600)*100:.0f}%）")
    no12 = d[d.n != 12]
    for s in ("芝", "ダ"):
        x = no12[no12.surf == s]
        p(f"- 12頭立てを除くと {s}: {len(x)}R・的中{x.hit.mean()*100:.1f}%・ROI {x.pay.sum()/(len(x)*600)*100:.0f}%")
    C.save_rows(rows + rows2, "plan_h_results.csv")
    (C.OUT / "plan_h.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
