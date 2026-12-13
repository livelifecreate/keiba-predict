"""第2章 案Iの軸信頼度（S/A/B/C/D）の詳細 → out/ch2_axis.md, out/ch2_axis.csv"""
import numpy as np, pandas as pd
import core as K
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)

SCOPES = {
    "2勝以上・重賞以外（8頭以上）": lambda r: not r["grade"],
    "10〜13頭・重賞以外（買い条件）": C.buy_cond,
    "買い条件・芝": lambda r: C.buy_cond(r) and r["surf"] == "芝",
    "買い条件・ダート": lambda r: C.buy_cond(r) and r["surf"] == "ダ",
    "14頭以上・重賞以外": lambda r: not r["grade"] and r["n"] >= 14,
    "重賞（案Iの学習対象外）": lambda r: r["grade"],
}
BETS = {
    "単勝": lambda r: [("tan", {r["nums"][0]}, 100)],
    "複勝": lambda r: [("fuku", {r["nums"][0]}, 100)],
    "馬連5頭BOX": lambda r: [("uma", C.box2(r["nums"][:5]), 100)],
    "三連複1軸6点": lambda r: [("trio", C.trio_axis(r["nums"][0], r["nums"][1:5]), 100)],
    "三連複5頭BOX": lambda r: [("trio", {frozenset(c) for c in __import__("itertools").combinations(r["nums"][:5], 3)}, 100)],
}


def block(rs, label):
    rows = []
    for b, lo, hi in K.BIN_I:
        sub = [r for r in rs if lo <= r["pI_axis"] < hi]
        if not sub:
            rows.append(dict(区分=label, 信頼度=b, R=0)); continue
        x = dict(区分=label, 信頼度=b, R=len(sub), 平均予測=np.mean([r["pI_axis"] for r in sub]) * 100,
                 三着内率=np.mean([r["fin"][0] <= 3 for r in sub]) * 100, 勝率=np.mean([r["fin"][0] == 1 for r in sub]) * 100)
        for name, fn in BETS.items():
            m = K.metrics(K.run(sub, fn, lambda r: True))
            x[f"{name}_的中"] = m.get("的中率", np.nan); x[f"{name}_ROI"] = m.get("ROI", np.nan)
            if name == "三連複1軸6点":
                x.update(三連複6点_除3=m.get("除3ROI"), 三連複6点_的中時平均=m.get("的中時平均"), 三連複6点_中央値=m.get("的中時中央値"), 三連複6点_連敗=m.get("最長連敗"))
        rows.append(x)
    return rows


def show(rows):
    p("| 信頼度 | R | 平均予測 | 3着内率 | 勝率 | 単勝ROI | 複勝ROI | 馬連BOX 的中/ROI | 三連複6点 的中/ROI | 6点 除3 | 6点 的中時平均/中央値 | 6点 最長連敗 | 三連複5頭BOX 的中/ROI |")
    p("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    f = lambda v, s="%": "—" if v is None or (isinstance(v, float) and np.isnan(v)) else (f"{v:.0f}{s}" if s == "%" else f"{v:,.0f}")
    for x in rows:
        if not x["R"]:
            p(f"| {x['信頼度']} | 0 |" + " — |" * 11); continue
        p(f"| {x['信頼度']} | {x['R']} | {x['平均予測']:.1f}% | {x['三着内率']:.1f}% | {x['勝率']:.1f}% | {f(x['単勝_ROI'])} | {f(x['複勝_ROI'])} | "
          f"{x['馬連5頭BOX_的中']:.0f}% / {f(x['馬連5頭BOX_ROI'])} | {x['三連複1軸6点_的中']:.1f}% / {f(x['三連複1軸6点_ROI'])} | {f(x['三連複6点_除3'])} | "
          f"{f(x['三連複6点_的中時平均'],'')} / {f(x['三連複6点_中央値'],'')} | {x['三連複6点_連敗']} | {x['三連複5頭BOX_的中']:.1f}% / {f(x['三連複5頭BOX_ROI'])} |")


def main():
    rs = K.races(); H, R, M = K.build_predictions(); K.attach(rs, H, R)
    ev = [r for r in rs if r["kind"] in ("oof", "test")]
    p("# 第2章 案Iの軸信頼度（案G1位の3着内確率）\n")
    p("学習期間内（2024-10〜2025-06）は時系列OOF予測（各四半期の前のデータだけで推定）、テスト期間（2025-07〜2026-09）は学習期間全体で推定したモデル。"
      "2024-06〜09 は予測なし。区分: S 70%以上 / A 60〜70% / B 50〜60% / C 40〜50% / D 40%未満。\n")
    p("注意: 最初の区切り（2024-10〜12）は、その前のデータが3か月半しかなく、案Gの重みで能力指数が0になる（能力指数がまだ育っていない）。その区間の予測は質が低い。\n")
    allrows = []
    for per, lab in (("test", "テスト期間"), ("oof", "学習期間（時系列OOF）")):
        p(f"## {lab}")
        for sname, sc in SCOPES.items():
            sub = [r for r in ev if r["kind"] == per and sc(r)]
            p(f"\n### {sname}（{len(sub)}R）")
            rows = block(sub, f"{lab}・{sname}"); allrows += rows; show(rows)
        p("")
    pd.DataFrame(allrows).to_csv(K.OUT / "ch2_axis.csv", index=False, encoding="utf-8-sig")

    # 校正
    p("## 予測確率の校正（案G1位の馬・2勝以上重賞以外）")
    p("| 期間 | 予測の帯 | R | 平均予測 | 実際の3着内率 |")
    p("|---|---|---|---|---|")
    cal = []
    for per in ("oof", "test"):
        sub = [r for r in ev if r["kind"] == per and not r["grade"]]
        d = pd.DataFrame(dict(p=[r["pI_axis"] for r in sub], y=[float(r["fin"][0] <= 3) for r in sub]))
        for qb, g in d.groupby(pd.cut(d.p, [0, .3, .4, .5, .6, .7, 1]), observed=True):
            p(f"| {per} | {qb} | {len(g)} | {g.p.mean()*100:.1f}% | {g.y.mean()*100:.1f}% |")
        cal.append(d)
    oof, te = cal
    lg = lambda x: np.log(x / (1 - x))
    X = np.c_[np.ones(len(oof)), lg(oof.p)]; y = oof.y.values; w = np.zeros(2)
    for _ in range(30):
        pr = 1 / (1 + np.exp(-X @ w)); Hh = (X * (pr * (1 - pr))[:, None]).T @ X; w -= np.linalg.solve(Hh, X.T @ (pr - y))
    pt = 1 / (1 + np.exp(-(w[0] + w[1] * lg(te.p))))
    br = lambda q: np.mean((q - te.y) ** 2)
    ll = lambda q: -np.mean(te.y * np.log(q) + (1 - te.y) * np.log(1 - q))
    p(f"\n- 補正（学習期間のOOFで a+b·logit(p) を推定: a={w[0]:+.2f}, b={w[1]:.2f}）をテスト期間に当てると: "
      f"Brier {br(te.p):.4f} → {br(pt):.4f}、LogLoss {ll(te.p):.4f} → {ll(pt):.4f}（学習期間の平均 {oof.y.mean()*100:.1f}% を一定で予測した場合 Brier {br(np.full(len(te), oof.y.mean())):.4f}）")
    p(f"- テスト期間の平均予測 {te.p.mean()*100:.1f}% に対し実際 {te.y.mean()*100:.1f}%。学習期間の平均予測 {oof.p.mean()*100:.1f}% / 実際 {oof.y.mean()*100:.1f}%。")
    p("- 補正で改善するかどうかは上の数字のとおり。学習期間（特に最初の区切り）は案Gそのものが弱く、そこで推定した補正はテスト期間の傾きと合わない可能性がある。")
    (K.OUT / "ch2_axis.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
