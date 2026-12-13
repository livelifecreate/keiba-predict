"""
案L 馬同士の同時好走（第10章）。PL＋Henery(γ=案Jで選んだ値) で各ペアの「両方3着内」確率を出し、実績との残差を区分別に集計。
採用条件（事前固定）: fold1評価・fold2評価・テスト の3つで残差の符号が一致し、学習期間（fold1+fold2評価）の |z|>2。
出力: out/plan_l.md, out/plan_l_results.csv
"""
from itertools import combinations, permutations
from collections import defaultdict
import numpy as np, pandas as pd
import common as C
from plan_j import softmax, choose_gamma
from failure import style

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def pair_probs(u, g):
    pw = softmax(u); q = pw ** g; q = q / q.sum(); n = len(u)
    t3 = np.zeros((n, n))
    for a in range(n):
        for b in range(n):
            if b == a: continue
            pab = pw[a] * q[b] / (1 - q[a])
            rest = q.copy(); rest[[a, b]] = 0
            pc = pab * rest / (1 - q[a] - q[b])          # 3着 c の確率（a,b,c の順）
            # 3頭 {a,b,c} が上位3着 → 全ペアに加算
            t3[a, b] += pc.sum()                         # a,b は必ず3着内（pc は pab 込み）
            t3[a] += pc; t3[b] += pc                     # a と c、b と c
    t3 = t3 + t3.T                                       # 向きごとに足したので合算（全ペアの和＝3）
    return t3


def frame_cls(f):
    return "内" if f <= 3 else ("外" if f >= 6 else "中")


def main():
    rs = C.build_races(mode="fixed")["races"]
    trn = [r for r in rs if r["period"] == "train" and not r["grade"]]
    g, _ = choose_gamma(trn)
    pool = [r for r in rs if not r["grade"] and r["n"] >= 8]
    agg = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0, 0]))   # 区分 → 期間 → [実績, 予測, 分散, 件数]
    def per_of(r):
        if r["period"] == "test": return "test"
        for k, (a, b) in enumerate(C.FOLDS, 1):
            if a <= r["dt"] < b: return f"fold{k}"
        return "train_other"
    chk = [0.0, 0.0]
    for r in pool:
        pr = per_of(r)
        T = pair_probs(r["u"], g)
        y = (r["fin"] <= 3).astype(float)
        sty = [style(f["c1r"]) for f in r["feats"]]
        nige = sty.count("逃げ"); front = sty.count("逃げ") + sty.count("先行")
        fr = r.get("frame")
        for i, j in combinations(range(min(r["n"], 8)), 2):   # 案G上位8頭内のペア
            pij = T[i, j]; yij = y[i] * y[j]
            chk[0] += yij; chk[1] += pij
            keys = ["脚質:" + "×".join(sorted((sty[i], sty[j]))),
                    "逃げ候補数:" + ("0" if nige == 0 else "1" if nige == 1 else "2以上") + "・" + ("逃げ含む" if "逃げ" in (sty[i], sty[j]) else "逃げ含まず"),
                    "先行密度:" + ("低" if front / r["n"] < 0.25 else "中" if front / r["n"] < 0.45 else "高") + "・" + "×".join(sorted(("前" if s in ("逃げ", "先行") else "後" if s in ("差し", "追込") else "?") for s in (sty[i], sty[j])))]
            if fr is not None and len(fr) == r["n"]:
                keys.append("枠:" + "×".join(sorted((frame_cls(fr[i]), frame_cls(fr[j])))))
            for k in keys:
                a = agg[k][pr]; a[0] += yij; a[1] += pij; a[2] += pij * (1 - pij); a[3] += 1
    p("# 案L 馬同士の同時好走（第10章）\n")
    p(f"対象: 重賞以外・8頭以上の {len(pool)}R、各レースの案G上位8頭内のペア。γ={g}。全体の実績 {chk[0]:.0f} / 予測 {chk[1]:.0f}（比 {chk[0]/chk[1]:.3f}）。\n")
    p("| 区分 | ペア数 | 実績/予測（全期間） | fold1 残差 | fold2 残差 | テスト 残差 | 学習 z | 採用条件 |")
    p("|---|---|---|---|---|---|---|---|")
    rows = []; K = 50
    for k in sorted(agg):
        a = agg[k]
        tot = [sum(a[x][i] for x in a) for i in range(4)]
        res = {x: (a[x][0] - a[x][1]) / max(a[x][3], 1) for x in a}
        tr = [a.get("fold1", [0, 0, 0, 0]), a.get("fold2", [0, 0, 0, 0])]
        z = (tr[0][0] + tr[1][0] - tr[0][1] - tr[1][1]) / np.sqrt(max(tr[0][2] + tr[1][2], 1e-9))
        sg = [np.sign(res.get(x, 0)) for x in ("fold1", "fold2", "test")]
        ok = len(set(sg)) == 1 and sg[0] != 0 and abs(z) > 2
        shrink = tot[3] / (tot[3] + K)
        trr = (tr[0][0] + tr[1][0]) / max(tr[0][1] + tr[1][1], 1e-9); ntr = tr[0][3] + tr[1][3]
        rows.append(dict(学習の比_縮小=1 + (trr - 1) * ntr / (ntr + K), 区分=k, ペア数=tot[3], 実績=tot[0], 予測=tot[1], 比=tot[0] / max(tot[1], 1e-9), fold1=res.get("fold1"), fold2=res.get("fold2"),
                         test=res.get("test"), 学習z=z, 採用=ok, 縮小後の比=1 + (tot[0] / max(tot[1], 1e-9) - 1) * shrink))
        p(f"| {k} | {tot[3]} | {tot[0]/max(tot[1],1e-9):.3f} | {res.get('fold1',0)*100:+.2f} | {res.get('fold2',0)*100:+.2f} | {res.get('test',0)*100:+.2f} | {z:+.2f} | {'○' if ok else '—'} |")
    ok = [r for r in rows if r["採用"]]
    p(f"\n採用条件を満たした区分: {len(ok)}個" + ("（" + "、".join(r['区分'] for r in ok) + "）" if ok else ""))
    p("残差の単位は「ペア1組あたりの両方3着内率の実績−予測（%ポイント）」。")
    corr = {r["区分"]: r["学習の比_縮小"] for r in ok}
    p("補正係数（学習期間の実績/予測・k=50で縮小）: " + "、".join(f"{k} ×{v:.3f}" for k, v in corr.items()))
    rows2 = evaluate(rs, g, corr)
    C.save_rows(rows + rows2, "plan_l_results.csv")
    (C.OUT / "plan_l.md").write_text("\n".join(L), encoding="utf-8")
    return ok


def pair_keys(r, i, j, sty):
    front = sty.count("逃げ") + sty.count("先行")
    fb = lambda s: "前" if s in ("逃げ", "先行") else "後" if s in ("差し", "追込") else "?"
    return ["脚質:" + "×".join(sorted((sty[i], sty[j]))),
            "先行密度:" + ("低" if front / r["n"] < 0.25 else "中" if front / r["n"] < 0.45 else "高") + "・" + "×".join(sorted((fb(sty[i]), fb(sty[j]))))]


def evaluate(rs, g, corr):
    from plan_j import trio_probs, strategies as jstrat
    def strat(r, use):
        P = r["nums"]; tp = trio_probs(r["u"], g)
        sty = [style(f["c1r"]) for f in r["feats"]]
        if use:
            for c in list(tp):
                m = 1.0
                for i, j in combinations(sorted(c), 2):
                    for k in pair_keys(r, i, j, sty):
                        m *= corr.get(k, 1.0)
                tp[c] *= m
        ax = sorted([c for c in tp if 0 in c], key=lambda c: -tp[c])
        cur = [frozenset((0, a, b)) for a, b in combinations(range(1, 5), 2)]
        j2 = sorted(cur, key=lambda c: tp[c])[1:] + [max([c for c in ax if (5 in c or 6 in c)], key=lambda c: tp[c])]
        f = lambda v: [("trio", {frozenset(P[i] for i in c) for c in v}, 100)]
        return {"1位を含む組の確率上位6点": f(ax[:6]), "現行の最小確率1点を6〜7位入りに入替": f(j2)}
    base, _ = C.run_strategy(rs, C.G0_trio)
    rows = [C.summarize("J0 現行", base, sum(C.buy_cond(r) for r in rs), base=base)]
    for use, lab in ((False, "J（補正なし）"), (True, "L（同時好走の補正あり）")):
        for name in ("1位を含む組の確率上位6点", "現行の最小確率1点を6〜7位入りに入替"):
            d, n = C.run_strategy(rs, lambda r: strat(r, use)[name])
            rows.append(C.summarize(f"{lab} {name}", d, n, base=base))
    p("\n## 補正を掛けた組み合わせ選択（買い条件 535R）")
    p(C.md_table(rows))
    return rows


if __name__ == "__main__":
    main()
