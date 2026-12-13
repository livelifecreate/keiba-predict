"""第3章 案M（相手捕捉）/ 第4章 案N（6点の的中確率）/ 第5章 軸×相手のクロス → out/ch3.md ch4.md ch5.md, ch4_bands.csv, ch5_cross.csv"""
import json
from itertools import combinations
import numpy as np, pandas as pd
import core as K
import common as C

def auc(y, s):
    y = np.asarray(y); s = np.asarray(s)
    r = pd.Series(s).rank().values
    n1 = y.sum(); n0 = len(y) - n1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else np.nan

def sc(y, p):
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6); y = np.asarray(y, float)
    return dict(Brier=np.mean((p - y) ** 2), LogLoss=-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)), AUC=auc(y, p))


def wilson(k, n, z=1.96):
    if n == 0: return (np.nan, np.nan)
    ph = k / n; d = 1 + z * z / n; c = ph + z * z / (2 * n); h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n))
    return ((c - h) / d * 100, (c + h) / d * 100)


def ch3(rs, M):
    L = ["# 第3章 案M 相手信頼度（軸が3着内のとき、残り2頭が案G2〜5位に入る確率）\n"]
    L.append("学習: 2勝以上・重賞以外で軸（案G1位）が3着内のレースのみ。特徴量は7個（u5−u6・2〜5位と6〜10位の平均の差・軸を除いた上位4頭の勝率集中度・軸を除いた実効頭数・相手4頭の案I確率の平均・頭数・芝）、L2正則化 λ=1。\n")
    L.append("| 期間 | 範囲 | 対象R（軸3着内） | 実際の捕捉率 | 平均予測 | Brier | 一定予測のBrier | LogLoss | AUC |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    base = {}
    for per in ("oof", "test"):
        for lab, f in (("2勝以上・重賞以外", lambda r: not r["grade"]), ("買い条件", C.buy_cond)):
            sub = [r for r in rs if r["kind"] == per and f(r) and r["fin"][0] <= 3]
            y = np.array([C.pay_of(r, "trio", C.trio_axis(r["nums"][0], r["nums"][1:5])) > 0 for r in sub], float)
            pm = np.array([r["pM"] for r in sub])
            if per == "oof" and lab.startswith("2勝"): base["c"] = y.mean()
            s = sc(y, pm); s0 = sc(y, np.full(len(y), base.get("c", y.mean())))
            L.append(f"| {per} | {lab} | {len(sub)} | {y.mean()*100:.1f}% | {pm.mean()*100:.1f}% | {s['Brier']:.4f} | {s0['Brier']:.4f} | {s['LogLoss']:.4f} | {s['AUC']:.3f} |")
    m = K.Logit.from_json(M["test_2025-07-01"]["M"])
    L.append("\n係数（テスト期間に使ったモデル・標準化後）: " + ", ".join(f"{n} {w:+.2f}" for n, w in zip(["切片"] + m.f + [c + "_na" for c in m.na_cols], m.w)))
    L.append("\n### 相手信頼度の4分位ごとの捕捉率（テスト・2勝以上重賞以外・軸3着内）")
    sub = [r for r in rs if r["kind"] == "test" and not r["grade"] and r["fin"][0] <= 3]
    d = pd.DataFrame(dict(p=[r["pM"] for r in sub], y=[C.pay_of(r, "trio", C.trio_axis(r["nums"][0], r["nums"][1:5])) > 0 for r in sub]))
    L.append("| 予測の帯 | R | 平均予測 | 実際の捕捉率 |"); L.append("|---|---|---|---|")
    for q, g in d.groupby(pd.qcut(d.p, 4), observed=True):
        L.append(f"| {q} | {len(g)} | {g.p.mean()*100:.1f}% | {g.y.mean()*100:.1f}% |")
    (K.OUT / "ch3.md").write_text("\n".join(L), encoding="utf-8"); print("\n".join(L))


BANDS = [0, .10, .15, .20, .25, .30, .35, .40, 1.01]
BL = ["10%未満", "10〜15%", "15〜20%", "20〜25%", "25〜30%", "30〜35%", "35〜40%", "40%以上"]


def ch4(rs):
    L = ["# 第4章 案N 三連複1軸6点（入替なし）の的中確率\n",
         "N1 = 案I（軸の3着内確率）× 案M（相手捕捉の条件付き確率） / N2 = Plackett-Luce＋Henery（γは各区切りの前のデータで選択）で6点の組の確率を合計 / "
         "N3 = 6点の的中を目的変数にした直接のロジスティック回帰（特徴: logit N1の2成分・u5−u6・頭数・芝）。買い目は変えない。\n"]
    rows = []
    for per in ("oof", "test"):
        for lab, f in (("2勝以上・重賞以外", lambda r: not r["grade"]), ("買い条件", C.buy_cond)):
            sub = [r for r in rs if r["kind"] == per and f(r)]
            y = np.array([C.pay_of(r, "trio", C.trio_axis(r["nums"][0], r["nums"][1:5])) > 0 for r in sub], float)
            c0 = np.mean([C.pay_of(r, "trio", C.trio_axis(r["nums"][0], r["nums"][1:5])) > 0 for r in rs if r["kind"] == "oof" and not r["grade"]])
            for nm in ("pN1", "pN2", "pN3", "一定"):
                pp = np.full(len(y), c0) if nm == "一定" else np.array([r[nm] for r in sub])
                s = sc(y, pp)
                rows.append(dict(期間=per, 範囲=lab, モデル=nm, R=len(sub), 実際=y.mean() * 100, 平均予測=pp.mean() * 100, **s))
    L.append("## 1. 予測精度")
    L.append("| 期間 | 範囲 | モデル | R | 実際の的中率 | 平均予測 | Brier | LogLoss | AUC |"); L.append("|---|---|---|---|---|---|---|---|---|")
    for x in rows:
        L.append(f"| {x['期間']} | {x['範囲']} | {x['モデル']} | {x['R']} | {x['実際']:.1f}% | {x['平均予測']:.1f}% | {x['Brier']:.4f} | {x['LogLoss']:.4f} | {x['AUC'] if not np.isnan(x['AUC']) else 0:.3f} |")
    L.append("\n「一定」は学習期間（OOF）の平均的中率を全レースに予測した単純モデル。AUC は 0.5 が当てずっぽう。")
    # 帯別
    brow = []
    L.append("\n## 2. 予測確率の帯ごとの実際の的中率と回収率（テスト期間・2勝以上重賞以外）")
    for nm in ("pN1", "pN2", "pN3"):
        L.append(f"\n### {nm}")
        L.append("| 予測の帯 | R | 平均予測 | 実際の的中率（95%区間） | ROI | ROI 95%区間（開催日ブートストラップ） | 除3 |"); L.append("|---|---|---|---|---|---|---|")
        sub = [r for r in rs if r["kind"] == "test" and not r["grade"]]
        for k in range(len(BL)):
            s2 = [r for r in sub if BANDS[k] <= r[nm] < BANDS[k + 1]]
            if not s2:
                L.append(f"| {BL[k]} | 0 | — | — | — | — | — |"); continue
            d = K.run(s2, C.G0_trio, lambda r: True); m = K.metrics(d)
            hits = int((d.pay > 0).sum()); ci = wilson(hits, len(d))
            bci = C.bootstrap_fast(d, B=2000)["ROI_CI"] if len(d) >= 10 else (np.nan, np.nan)
            L.append(f"| {BL[k]} | {len(d)} | {np.mean([r[nm] for r in s2])*100:.1f}% | {m['的中率']:.1f}%（{ci[0]:.0f}〜{ci[1]:.0f}） | {m['ROI']:.0f}% | "
                     f"{bci[0]:.0f}〜{bci[1]:.0f} | {m['除3ROI'] if not np.isnan(m['除3ROI']) else 0:.0f}% |")
            brow.append(dict(モデル=nm, 帯=BL[k], R=len(d), 平均予測=np.mean([r[nm] for r in s2]) * 100, 的中率=m["的中率"], 的中下限=ci[0], 的中上限=ci[1], ROI=m["ROI"], 除3=m["除3ROI"]))
    pd.DataFrame(rows).to_csv(K.OUT / "ch4_scores.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(brow).to_csv(K.OUT / "ch4_bands.csv", index=False, encoding="utf-8-sig")
    (K.OUT / "ch4.md").write_text("\n".join(L), encoding="utf-8"); print("\n".join(L))


def bets(r):
    P = r["nums"]; a = P[0]
    return {"単勝1位": [("tan", {a}, 100)], "複勝1位": [("fuku", {a}, 100)], "馬連上位5頭BOX": [("uma", C.box2(P[:5]), 100)],
            "三連複1軸-相手3頭（3点）": [("trio", C.trio_axis(a, P[1:4]), 100)], "三連複1軸-相手4頭（6点）": [("trio", C.trio_axis(a, P[1:5]), 100)],
            "三連複1軸-相手5頭（10点）": [("trio", C.trio_axis(a, P[1:6]), 100)],
            "三連複上位4頭BOX（4点）": [("trio", {frozenset(c) for c in combinations(P[:4], 3)}, 100)],
            "三連複上位5頭BOX（10点）": [("trio", {frozenset(c) for c in combinations(P[:5], 3)}, 100)]}


def ch5(rs, M):
    oof = [r for r in rs if r["kind"] == "oof" and not r["grade"]]
    th = {"oof": (np.median([r["pI_axis"] for r in oof]), np.median([r["pM"] for r in oof])),
          "test": (M["test_2025-07-01"]["train_median_pI"], M["test_2025-07-01"]["train_median_pM"])}
    def typ(r):
        tI, tM = th[r["kind"]]
        return ("A 軸高・相手高" if r["pM"] >= tM else "B 軸高・相手低") if r["pI_axis"] >= tI else ("C 軸低・相手高" if r["pM"] >= tM else "D 軸低・相手低")
    L = ["# 第5章 軸信頼度×相手信頼度（探索的分析）\n",
         f"高低の境目は学習期間の分布の中央値で固定（2勝以上重賞以外）。テスト期間: テストに使うモデルで学習期間のレースを予測した値の中央値（軸 {th['test'][0]*100:.1f}% / 相手 {th['test'][1]*100:.1f}%）。"
         f"学習期間（OOF）: OOF予測の中央値（軸 {th['oof'][0]*100:.1f}% / 相手 {th['oof'][1]*100:.1f}%）。"
         "OOF の予測は学習データが少ない区切りを含むため水準が低く、同じ境目を使うとテスト期間のレースがほぼ全部『相手高』に入る（初回の集計で確認）。そのため期間ごとのモデルに合わせた境目にした。"
         "**ここで良く見えた券種を組み合わせた成績は、結果を見て選んだものなので本番候補にしない。**\n"]
    out = []
    for per, lab_p in (("test", "テスト期間"), ("oof", "学習期間（OOF）")):
        for lab, f in (("買い条件", C.buy_cond), ("2勝以上・重賞以外", lambda r: not r["grade"])):
            L.append(f"\n## {lab_p}・{lab}")
            L.append("| タイプ | R | 軸3着内 | " + " | ".join(bets(rs[0]).keys()) + " |")
            L.append("|---|---|---|" + "---|" * 8)
            for t in ("A 軸高・相手高", "B 軸高・相手低", "C 軸低・相手高", "D 軸低・相手低"):
                sub = [r for r in rs if r["kind"] == per and f(r) and typ(r) == t]
                cells = []
                for bn in bets(rs[0]):
                    m = K.metrics(K.run(sub, lambda r, bn=bn: bets(r)[bn], lambda r: True))
                    cells.append(f"{m.get('的中率',0):.0f}% / {m.get('ROI',0):.0f}%")
                    out.append(dict(期間=per, 範囲=lab, タイプ=t, 券種=bn, R=len(sub), 的中率=m.get("的中率"), ROI=m.get("ROI"), 除3=m.get("除3ROI")))
                L.append(f"| {t} | {len(sub)} | {np.mean([r['fin'][0]<=3 for r in sub])*100 if sub else 0:.0f}% | " + " | ".join(cells) + " |")
    L.append("\n各セルは 的中率 / ROI。")
    pd.DataFrame(out).to_csv(K.OUT / "ch5_cross.csv", index=False, encoding="utf-8-sig")
    (K.OUT / "ch5.md").write_text("\n".join(L), encoding="utf-8"); print("\n".join(L))
    return th


def main():
    rs = K.races(); H, R, M = K.build_predictions(); K.attach(rs, H, R)
    rs = [r for r in rs if r["kind"] in ("oof", "test")]
    ch3(rs, M); ch4(rs); t = ch5(rs, M)
    json.dump({k: list(map(float, v)) for k, v in t.items()}, open(K.OUT / "thresholds.json", "w"))


if __name__ == "__main__":
    main()
