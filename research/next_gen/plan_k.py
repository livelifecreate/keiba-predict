"""
案K 実効頭数・レース難易度でレースを選ぶ（第9章）。買い目は現行の三連複1軸6点（入替なし）。
p = softmax(u/T)、T は学習期間の1着の対数尤度で校正。閾値は学習期間・重賞以外レースの 33/50/67% 分位から WF 2fold の除3ROI 平均で選ぶ。
出力: out/plan_k.md, out/plan_k_results.csv
"""
import numpy as np, pandas as pd
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def calib_T(races):
    best = None
    for T in np.arange(0.6, 1.61, 0.05):
        s = 0
        for r in races:
            w = np.where(r["fin"] == 1)[0]
            if len(w) != 1: continue
            z = r["u"] / T; z = z - z.max()
            s += z[w[0]] - np.log(np.exp(z).sum())
        if best is None or s > best[1]: best = (T, s)
    return best[0]


def indices(r, T):
    z = r["u"] / T; pr = np.exp(z - z.max()); pr /= pr.sum()
    s = np.sort(pr)[::-1]
    H = -(pr * np.log(pr)).sum()
    return dict(Neff=1 / (pr ** 2).sum(), S3=s[:3].sum(), S5=s[:5].sum(), H=H, Hn=H / np.log(len(pr)),
                u12=r["u"][0] - r["u"][1], u16=r["u"][0] - r["u"][5], u56=r["u"][4] - r["u"][5])


SC = lambda r: (not r["grade"]) and r["n"] >= 8          # K1〜K3 の対象（頭数不問）
RULES = {  # 名前: (指標, 向き, 対象)
    "K1 Neff≦閾値": ("Neff", -1, SC), "K2 S5≧閾値": ("S5", 1, SC), "K3 u5−u6≧閾値": ("u56", 1, SC),
    "K4 10〜13頭かつS5≧閾値": ("S5", 1, C.buy_cond),
}


def main():
    rs = C.build_races(mode="fixed")["races"]
    trn = [r for r in rs if r["period"] == "train" and not r["grade"]]
    T = calib_T(trn)
    for r in rs: r["K"] = indices(r, T)
    p("# 案K 実効頭数・レース難易度（第9章）\n")
    p(f"温度 T={T:.2f}（学習期間の1着の対数尤度が最大）。買い目はすべて三連複1軸6点（入替なし）。\n")
    # 指標と的中の関係（重賞以外・8頭以上・全期間）
    p("## 1. 指標の3分位ごとの三連複1軸6点（重賞以外・8頭以上）")
    p("| 指標 | 分位 | R | 的中率（学習/テスト） | ROI（学習/テスト） |")
    p("|---|---|---|---|---|")
    pool = [r for r in rs if SC(r)]
    for key in ("Neff", "S5", "u56", "u12", "Hn"):
        qs = np.quantile([r["K"][key] for r in pool if r["period"] == "train"], [1 / 3, 2 / 3])
        for lab, f in (("下", lambda v: v < qs[0]), ("中", lambda v: qs[0] <= v < qs[1]), ("上", lambda v: v >= qs[1])):
            sub = [r for r in pool if f(r["K"][key])]
            out = []
            for per in ("train", "test"):
                d, n = C.run_strategy([x for x in sub if x["period"] == per], C.G0_trio, scope=lambda x: True)
                m = C.metrics(d, n); out.append(m)
            p(f"| {key} | {lab} | {len(sub)} | {out[0]['的中率']:.1f}/{out[1]['的中率']:.1f}% | {out[0]['ROI']:.0f}/{out[1]['ROI']:.0f}% |")
    # 閾値の選択
    p("\n## 2. 閾値の選択（WF 2fold の除3ROI 平均）")
    chosen = {}
    for name, (key, sgn, scope) in RULES.items():
        cand = []
        for q in (1 / 3, 0.5, 2 / 3):
            v = []
            for a, b in C.FOLDS:
                th = np.quantile([r["K"][key] for r in trn if r["dt"] < a and SC(r)], q)
                rule = lambda r: scope(r) and (sgn * (r["K"][key] - th) >= 0)
                d, n = C.run_strategy([r for r in rs if a <= r["dt"] < b], C.G0_trio, scope=rule)
                v.append(C.metrics(d, n).get("除3ROI", np.nan))
            th_all = np.quantile([r["K"][key] for r in trn if SC(r)], q)
            cand.append((np.nanmean(v), q, th_all, v))
        best = max(cand, key=lambda x: -1e9 if np.isnan(x[0]) else x[0])
        chosen[name] = best
        p(f"- {name}: " + " / ".join(f"{c[1]*100:.0f}%分位 WF除3 {c[3][0]:.0f}・{c[3][1]:.0f}" for c in cand) + f" → {best[1]*100:.0f}%分位（{key} {best[2]:.3f}）")
    base, _ = C.run_strategy(rs, C.G0_trio)
    rows = [C.summarize("K0 現行（10〜13頭・重賞以外）", base, sum(C.buy_cond(r) for r in rs), base=base)]
    for name, (key, sgn, scope) in RULES.items():
        th = chosen[name][2]
        rule = lambda r: scope(r) and (sgn * (r["K"][key] - th) >= 0)
        d, n = C.run_strategy(rs, C.G0_trio, scope=rule)
        rows.append(C.summarize(name, d, n, base=base))
    p("\n## 3. 成績（全期間。R はそのルールで買うレース数）")
    p(C.md_table(rows))
    p("\n## 4. 頭数・重賞ごとの参考（三連複1軸6点）")
    p("| 区分 | R | 的中率 | ROI | 学習 | テスト | 除3 |")
    p("|---|---|---|---|---|---|---|")
    for lab, f in (("10〜13頭・重賞以外", C.buy_cond), ("14〜15頭・重賞以外", lambda r: not r["grade"] and 14 <= r["n"] <= 15),
                   ("16頭以上・重賞以外", lambda r: not r["grade"] and r["n"] >= 16), ("重賞", lambda r: r["grade"])):
        d, n = C.run_strategy(rs, C.G0_trio, scope=f); m = C.metrics(d, n)
        p(f"| {lab} | {m['R']} | {m['的中率']:.1f}% | {m['ROI']:.0f}% | {m['ROI_train']:.0f}% | {m['ROI_test']:.0f}% | {m['除3ROI']:.0f}% |")
    C.save_rows(rows, "plan_k_results.csv")
    (C.OUT / "plan_k.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
