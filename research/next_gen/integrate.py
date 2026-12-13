"""
第14章 統合案。H=芝は三連複1軸6点・ダートは単勝1位（H1）/ I=1位のpが低いときだけ軸変更（I2）/
J=1位を含む組の確率上位6点（J1）/ K=10〜13頭かつS5≧閾値（K4）。
出力: out/integrate.md, out/all_results.csv（全案の一覧）, cache/ledgers.pkl（グラフ用）
"""
import pickle, glob
from itertools import combinations
import numpy as np, pandas as pd
import common as C
from plan_j import trio_probs, choose_gamma
from plan_k import indices, calib_T, SC

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def setup(rs):
    I = pickle.load(open(C.CACHE / "plan_i_pred.pkl", "rb"))   # plan_i.py が作った自作ファイル（外部データではない）
    trn = [r for r in rs if r["period"] == "train" and not r["grade"]]
    g, _ = choose_gamma(trn); T = calib_T(trn)
    for r in rs: r["K"] = indices(r, T)
    th = float(np.quantile([r["K"]["S5"] for r in trn if SC(r)], 0.5))   # plan_k で WF により選ばれた 50% 分位
    return I["pmap"], I["thr"]["I2 1位のpが低いときだけ軸変更"][2], g, th


def make(use_h, use_i, use_j, use_k, pmap, thr, g, th):
    def fn(r):
        if use_k and r["K"]["S5"] < th:
            return []
        P = r["nums"]
        if use_h and r["surf"] != "芝":
            return [("tan", {P[0]}, 100)]
        k = 0
        if use_i:
            pp = [pmap.get((r["rid"], i), np.nan) for i in range(3)]
            if not np.isnan(pp[0]) and pp[0] < thr:
                k = int(np.nanargmax(pp))
        if use_j:
            tp = trio_probs(r["u"], g)
            ax = sorted([c for c in tp if k in c], key=lambda c: -tp[c])[:6]
            return [("trio", {frozenset(P[i] for i in c) for c in ax}, 100)]
        rel = [h for j, h in enumerate(P[:5]) if j != k]
        return [("trio", C.trio_axis(P[k], rel), 100)]
    return fn


COMBOS = {"G0 現行の三連複1軸6点（基準）": (0, 0, 0, 0), "H 芝ダ切替": (1, 0, 0, 0), "I 軸変更": (0, 1, 0, 0), "J 組み合わせ選択": (0, 0, 1, 0),
          "K レース選別": (0, 0, 0, 1), "H+I": (1, 1, 0, 0), "H+J": (1, 0, 1, 0), "H+K": (1, 0, 0, 1), "I+J": (0, 1, 1, 0),
          "H+I+J+K": (1, 1, 1, 1)}


def main():
    rs = C.build_races(mode="fixed")["races"]
    pmap, thr, g, th = setup(rs)
    base, n0 = C.run_strategy(rs, make(0, 0, 0, 0, pmap, thr, g, th))
    rows, ledgers = [], {}
    for name, f in COMBOS.items():
        d, n = C.run_strategy(rs, make(*f, pmap, thr, g, th))
        rows.append(C.summarize(name, d, n, base=base)); ledgers[name] = d
    prod, _ = C.run_strategy(rs, C.G0); ledgers["本番（三連複6点＋馬連BOX）"] = prod
    rows.append(C.summarize("参考: 本番（三連複6点＋馬連BOX）", prod, n0, base=None))
    p("# 統合案（第14章・買い条件 535R・修正版データ）\n")
    p(f"設定: I の閾値 p<{thr:.3f} / J の γ={g} / K の S5 閾値 {th:.3f}（学習期間の重賞以外の中央値）\n")
    p(C.md_table(rows))
    tgt = dict(的中率=28, ROI=130, 除3ROI=100, 最長連敗=20)
    p("\n## 改善目標との照合（テスト期間でなく全期間の値）")
    p("| 案 | 的中28%以上 | ROI130%以上 | 除3 100%以上 | 最長連敗20以下 | 最大DD縮小 | 学習とテストの向き |")
    p("|---|---|---|---|---|---|---|")
    b = rows[0]
    for r in rows[:-1]:
        same = "一致" if np.sign(r["ROI_train"] - b["ROI_train"]) == np.sign(r["ROI_test"] - b["ROI_test"]) else "不一致"
        p(f"| {r['案']} | {'○' if r['的中率']>=28 else '×'} {r['的中率']:.1f}% | {'○' if r['ROI']>=130 else '×'} {r['ROI']:.0f}% | "
          f"{'○' if r['除3ROI']>=100 else '×'} {r['除3ROI']:.0f}% | {'○' if r['最長連敗']<=20 else '×'} {r['最長連敗']} | "
          f"{'○' if r['最大DD']<b['最大DD'] else '×'} {r['最大DD']:,.0f} | {same if r is not b else '—'} |")
    pickle.dump(ledgers, open(C.CACHE / "ledgers.pkl", "wb"))
    pd.DataFrame(rows).to_csv(C.OUT / "integrate_results.csv", index=False, encoding="utf-8-sig")
    # 全案の一覧
    allr = []
    for f in sorted(glob.glob(str(C.OUT / "*_results.csv"))):
        if f.endswith("all_results.csv"): continue
        x = pd.read_csv(f); x.insert(0, "出典", f.split("/")[-1].replace("_results.csv", "")); allr.append(x)
    pd.concat(allr, ignore_index=True).to_csv(C.OUT / "all_results.csv", index=False, encoding="utf-8-sig")
    (C.OUT / "integrate.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
