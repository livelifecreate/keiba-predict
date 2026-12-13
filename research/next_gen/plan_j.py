"""
案J 三連複6点の組み合わせ選択（第8章）。p = softmax(案G効用)、Plackett-Luce＋Henery（2・3着に p^γ）。
γ は学習期間（重賞以外・2勝以上）の実際の1-2-3着順の対数尤度で {1.0,0.9,0.8,0.7} から選ぶ。
出力: out/plan_j.md, out/plan_j_results.csv
"""
from itertools import combinations, permutations
import numpy as np, pandas as pd
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)

GAMMAS = (1.0, 0.9, 0.8, 0.7)


def softmax(u):
    e = np.exp(u - u.max()); return e / e.sum()


def order_prob(pw, q, a, b, c):
    """1着a・2着b・3着c の確率（1着は pw、2・3着は q で残りから選ぶ）"""
    return pw[a] * q[b] / (1 - q[a]) * q[c] / (1 - q[a] - q[b])


def trio_probs(u, gamma, top=7):
    pw = softmax(u); q = pw ** gamma; q = q / q.sum()
    k = min(top, len(u))
    return {frozenset(c): sum(order_prob(pw, q, *o) for o in permutations(c)) for c in combinations(range(k), 3)}


def choose_gamma(races):
    ll = {}
    for g in GAMMAS:
        s = 0
        for r in races:
            pw = softmax(r["u"]); q = pw ** g; q = q / q.sum()
            o = [int(np.where(r["fin"] == k)[0][0]) for k in (1, 2, 3) if (r["fin"] == k).sum() == 1]
            if len(o) == 3:
                s += np.log(order_prob(pw, q, *o))
        ll[g] = s
    return max(ll, key=ll.get), ll


def strategies(r, gamma):
    P = r["nums"]
    tp = trio_probs(r["u"], gamma)
    to_nums = lambda c: frozenset(P[i] for i in c)
    cur = [frozenset((0, a, b)) for a, b in combinations(range(1, 5), 2)]
    ax = sorted([c for c in tp if 0 in c], key=lambda c: -tp[c])
    nax = sorted([c for c in tp if 0 not in c], key=lambda c: -tp[c])
    j2 = sorted(cur, key=lambda c: tp[c])
    rep = max([c for c in ax if (5 in c or 6 in c)], key=lambda c: tp[c])
    j2 = j2[1:] + [rep]
    out = {"J0 現行（1軸-2〜5位）": cur, "J1 1位を含む組の確率上位6点": ax[:6], "J2 現行の最小確率1点を1位＋6〜7位の組に入替": j2,
           "J3 軸あり上位5点＋軸なし最大1点": ax[:5] + nax[:1], "J4 軸あり上位4点＋軸なし上位2点": ax[:4] + nax[:2]}
    return {k: [("trio", {to_nums(c) for c in v}, 100)] for k, v in out.items()}, tp, cur


def main():
    rs = C.build_races(mode="fixed")["races"]
    trn = [r for r in rs if r["period"] == "train" and not r["grade"]]
    g, ll = choose_gamma(trn)
    p("# 案J 三連複6点の組み合わせ選択（第8章）\n")
    p("γ の対数尤度（学習期間・重賞以外 " + str(len(trn)) + "R）: " + ", ".join(f"γ={k}: {v:.1f}" for k, v in ll.items()) + f" → 採用 γ={g}")
    # WF でも同じ γ になるか
    for k, (a, b) in enumerate(C.FOLDS, 1):
        gk, _ = choose_gamma([r for r in trn if r["dt"] < a])
        p(f"- fold{k}（学習〜{a}）の最尤 γ = {gk}")
    # 確率の校正（三連複の組の予測確率 vs 実際）
    pr, y = [], []
    for r in rs:
        if not C.buy_cond(r): continue
        tp = trio_probs(r["u"], g)
        win = frozenset(int(i) for i in np.where(r["fin"] <= 3)[0])
        for c, v in tp.items():
            pr.append(v); y.append(c == win)
    pr, y = np.array(pr), np.array(y)
    p("\n## 1. 組み合わせ確率の校正（買い条件・上位7頭の35組）")
    p("| 予測確率の帯 | 組数 | 平均予測 | 実際の的中率 |")
    p("|---|---|---|---|")
    for lo, hi in ((0, .01), (.01, .02), (.02, .04), (.04, .07), (.07, .12), (.12, 1)):
        m = (pr >= lo) & (pr < hi)
        if m.sum(): p(f"| {lo*100:.0f}〜{hi*100:.0f}% | {m.sum()} | {pr[m].mean()*100:.2f}% | {y[m].mean()*100:.2f}% |")
    base, _ = C.run_strategy(rs, lambda r: strategies(r, g)[0]["J0 現行（1軸-2〜5位）"])
    rows = []
    for name in ("J0 現行（1軸-2〜5位）", "J1 1位を含む組の確率上位6点", "J2 現行の最小確率1点を1位＋6〜7位の組に入替",
                 "J3 軸あり上位5点＋軸なし最大1点", "J4 軸あり上位4点＋軸なし上位2点"):
        d, n = C.run_strategy(rs, lambda r: strategies(r, g)[0][name])
        rows.append(C.summarize(name, d, n, base=base))
    p("\n## 2. 買い条件での成績（535R）")
    p(C.md_table(rows))
    # 現行6点との違い
    diff = []
    for r in rs:
        if not C.buy_cond(r): continue
        s, tp, cur = strategies(r, g)
        j1 = s["J1 1位を含む組の確率上位6点"][0][1]; j0 = s["J0 現行（1軸-2〜5位）"][0][1]
        diff.append(len(j1 - j0))
    diff = np.array(diff)
    p(f"\nJ1 が現行と違う点数: 平均 {diff.mean():.2f}点 / 同じ買い目のレース {np.mean(diff==0)*100:.0f}%")
    p("\n確率の高い組を選ぶほど人気寄りの組になり、1点あたりの配当が下がる。組の確率だけで選ぶ方式は、的中率と回収率の両方を同時には上げにくい。")
    C.save_rows(rows, "plan_j_results.csv")
    (C.OUT / "plan_j.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
