"""
案I 軸馬専用の3着内予測モデル（第7章）。案Gの順位は変えない。
L2正則化ロジスティック回帰（numpy・ニュートン法）。学習データ: 2勝以上・重賞以外の全頭数の全出走馬。
WF: fold1 学習〜2024-12 → 評価2025Q1、fold2 学習〜2025-03 → 評価2025Q2。最終モデルは学習期間全体で推定してテスト期間を評価。
出力: out/plan_i.md, out/plan_i_results.csv, cache/plan_i_pred.pkl（統合検証用）
"""
import pickle
import numpy as np, pandas as pd
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)

FEATS = ["u_c", "gap_best_other", "rank_inv", "posr_sd", "posr_mean", "big_rate", "log_eff", "log_runs", "rec_sd",
         "log_rest", "surf_t3_s", "abs_dchg", "mg_sd", "theta_unc", "n"]


def horse_table(races):
    rows = []
    for r in races:
        u = r["u"]; n = r["n"]
        for i in range(n):
            f = r["feats"][i]
            others = np.delete(u, i)
            st = f["surf_t3"]; sn = f["surf_n"]
            rows.append(dict(rid=r["rid"], dt=r["dt"], period=r["period"], i=i, y=float(r["fin"][i] <= 3),
                             u_c=u[i] - u.mean(), gap_best_other=u[i] - others.max(), rank_inv=1.0 / (i + 1),
                             posr_sd=f["posr_sd"], posr_mean=f["posr_mean"], big_rate=f["big_rate"],
                             log_eff=np.log1p(f["eff_runs"]), log_runs=np.log1p(f["n_runs"]), rec_sd=f["rec_sd"],
                             log_rest=np.log1p(f["rest_days"]) if not np.isnan(f["rest_days"]) else np.nan,
                             surf_t3_s=((st * sn if not np.isnan(st) else 0) + 0.25 * 3) / (sn + 3),   # 縮小推定
                             abs_dchg=abs(f["dist_chg"]) / 400 if not np.isnan(f["dist_chg"]) else np.nan,
                             mg_sd=f["mg_sd"], theta_unc=1 / np.sqrt(1 + f["eff_runs"]), n=n))
    return pd.DataFrame(rows)


class Logit:
    def __init__(self, feats, lam=1.0):
        self.f, self.lam = feats, lam

    def _X(self, d):
        X = d[self.f].astype(float).copy()
        miss = X.isna().astype(float).add_suffix("_na")
        X = (X.fillna(self.mu) - self.mu) / self.sd
        X = pd.concat([X, miss[[c + "_na" for c in self.na_cols]]], axis=1)
        return np.c_[np.ones(len(X)), X.values]

    def fit(self, d):
        X0 = d[self.f].astype(float)
        self.mu, self.sd = X0.mean(), X0.std().replace(0, 1)
        self.na_cols = [c for c in self.f if X0[c].isna().mean() > 0.01]
        X = self._X(d); y = d["y"].values
        w = np.zeros(X.shape[1])
        R = np.eye(len(w)) * self.lam; R[0, 0] = 0
        for _ in range(30):
            pr = 1 / (1 + np.exp(-X @ w))
            g = X.T @ (pr - y) + R @ w
            H = (X * (pr * (1 - pr))[:, None]).T @ X + R
            step = np.linalg.solve(H, g); w -= step
            if np.abs(step).max() < 1e-8: break
        self.w = w
        return self

    def predict(self, d):
        return 1 / (1 + np.exp(-self._X(d) @ self.w))


def scores(y, pr):
    pr = np.clip(pr, 1e-6, 1 - 1e-6)
    return dict(Brier=float(np.mean((pr - y) ** 2)), LogLoss=float(-np.mean(y * np.log(pr) + (1 - y) * np.log(1 - pr))))


def strategies(r, pmap, thr):
    """pmap: (rid, i) → p(3着内)。戻り値 {案: bets}"""
    P = r["nums"]
    pp = [pmap.get((r["rid"], i), np.nan) for i in range(3)]
    best = int(np.nanargmax(pp)) if not np.all(np.isnan(pp)) else 0
    def axis_bets(k):
        rel = [h for j, h in enumerate(P[:5]) if j != k]
        return [("trio", C.trio_axis(P[k], rel), 100)]
    low = (not np.isnan(pp[0])) and pp[0] < thr
    return {"I0 1位固定": axis_bets(0), "I1 上位3頭でp最大を軸": axis_bets(best),
            "I2 1位のpが低いときだけ軸変更": axis_bets(best) if low else axis_bets(0),
            "I3 1位のpが低いときは見送り": [] if low else axis_bets(0)}


def main():
    rs = C.build_races(mode="fixed")["races"]
    rsn = [r for r in rs if not r["grade"]]
    H = horse_table(rsn)
    p("# 案I 軸馬専用の3着内予測モデル（第7章）\n")
    p(f"学習データ: 2勝以上・重賞以外の全出走馬 {len(H):,}頭（学習期間 {(H.period=='train').sum():,}頭）。特徴量 {len(FEATS)}個＋欠損フラグ。L2正則化 λ=1。\n")
    # ---- WF
    pmap_wf, wf_rows = {}, []
    for k, (a, b) in enumerate(C.FOLDS, 1):
        tr = H[H.dt < a]; ev = H[(H.dt >= a) & (H.dt < b)]
        m = Logit(FEATS).fit(tr); mu = Logit(["u_c", "gap_best_other", "rank_inv", "n"]).fit(tr)
        pe, pu = m.predict(ev), mu.predict(ev)
        q = np.quantile(m.predict(tr[tr.i == 0]), [0.2, 1 / 3])
        for (rid, i), v in zip(zip(ev.rid, ev.i), pe): pmap_wf[(rid, i)] = v
        wf_rows.append(dict(fold=k, n=len(ev), **{f"全特徴_{x}": y for x, y in scores(ev.y.values, pe).items()},
                            **{f"案Gのみ_{x}": y for x, y in scores(ev.y.values, pu).items()}, q20=q[0], q33=q[1]))
    p("## 1. ウォークフォワード（学習期間内）")
    p("| fold | 評価頭数 | 全特徴 Brier | 全特徴 LogLoss | 案G由来の特徴のみ Brier | 案Gのみ LogLoss |")
    p("|---|---|---|---|---|---|")
    for w in wf_rows:
        p(f"| {w['fold']} | {w['n']} | {w['全特徴_Brier']:.4f} | {w['全特徴_LogLoss']:.4f} | {w['案Gのみ_Brier']:.4f} | {w['案Gのみ_LogLoss']:.4f} |")
    # 閾値の選択（WF の除3ROI 平均）
    p("\n閾値の候補（事前固定）: 学習側の1位馬の p の 20% / 33% 分位。WF 2fold の三連複除3ROIの平均で選ぶ。")
    best = None
    for qi, qn in ((0, "q20"), (1, "q33")):
        res = {}
        for k, (a, b) in enumerate(C.FOLDS):
            thr = wf_rows[k][qn]
            for name in ("I2 1位のpが低いときだけ軸変更", "I3 1位のpが低いときは見送り"):
                d, n = C.run_strategy([r for r in rsn if a <= r["dt"] < b], lambda r: strategies(r, pmap_wf, thr)[name])
                res.setdefault(name, []).append(C.metrics(d, n).get("除3ROI", np.nan))
        for name, v in res.items():
            p(f"- {qn} {name}: WF除3ROI {v[0]:.0f}% / {v[1]:.0f}%（平均 {np.nanmean(v):.0f}%）")
            if best is None or np.nanmean(v) > best[0]: best = (np.nanmean(v), qn, name)
    # 案ごとに閾値を決める（I2・I3 それぞれ）
    # ---- 最終モデル
    trH = H[H.period == "train"]
    m = Logit(FEATS).fit(trH); mu = Logit(["u_c", "gap_best_other", "rank_inv", "n"]).fit(trH)
    te = H[H.period == "test"]
    pe, pu = m.predict(te), mu.predict(te)
    p("\n## 2. テスト期間の予測精度（全出走馬）")
    p(f"- 全特徴: {scores(te.y.values, pe)} / 案G由来の特徴のみ: {scores(te.y.values, pu)}")
    p("- 係数（標準化後・上位）: " + ", ".join(f"{c} {w:+.2f}" for c, w in sorted(zip(["切片"] + FEATS + [c + '_na' for c in m.na_cols], m.w), key=lambda x: -abs(x[1]))[:10]))
    # キャリブレーション
    te = te.assign(p=pe)
    te1 = te[te.i == 0]
    p("\n### キャリブレーション（テスト・案G1位の馬・予測pの5分位）")
    p("| 予測pの帯 | 頭数 | 平均予測 | 実際の3着内率 |")
    p("|---|---|---|---|")
    for qb, g in te1.groupby(pd.qcut(te1.p, 5, duplicates="drop"), observed=True):
        p(f"| {qb} | {len(g)} | {g.p.mean()*100:.1f}% | {g.y.mean()*100:.1f}% |")
    pmap = {(rid, i): v for rid, i, v in zip(H.rid, H.i, m.predict(H))}
    trq = np.quantile(m.predict(trH[trH.i == 0]), [0.2, 1 / 3])
    thr_of = {}
    for name in ("I2 1位のpが低いときだけ軸変更", "I3 1位のpが低いときは見送り"):
        cand = []
        for qi, qn in ((0, "q20"), (1, "q33")):
            v = []
            for k, (a, b) in enumerate(C.FOLDS):
                d, n = C.run_strategy([r for r in rsn if a <= r["dt"] < b], lambda r: strategies(r, pmap_wf, wf_rows[k][qn])[name])
                v.append(C.metrics(d, n).get("除3ROI", np.nan))
            cand.append((np.nanmean(v), qn, trq[qi]))
        thr_of[name] = max(cand)
        p(f"- {name}: 採用した閾値 {thr_of[name][1]}（p<{thr_of[name][2]:.3f}）")
    base, n0 = C.run_strategy(rs, C.G0_trio)
    rows = []
    p("\n## 3. 買い条件での成績（修正版 535R・テスト期間を含む全期間。学習期間の値は閾値の選択に使った期間を含む）")
    for name in ("I0 1位固定", "I1 上位3頭でp最大を軸", "I2 1位のpが低いときだけ軸変更", "I3 1位のpが低いときは見送り"):
        thr = thr_of.get(name, (0, "", 0))[2]
        d, n = C.run_strategy(rs, lambda r: strategies(r, pmap, thr)[name])
        rows.append(C.summarize(name, d, n, base=base))
    p(C.md_table(rows))
    # 軸の変更による獲得と喪失
    chg = gain = loss = 0
    for r in rs:
        if not C.buy_cond(r): continue
        s = strategies(r, pmap, thr_of["I2 1位のpが低いときだけ軸変更"][2])
        a = C.pay_of(r, "trio", s["I0 1位固定"][0][1]); b = C.pay_of(r, "trio", s["I2 1位のpが低いときだけ軸変更"][0][1])
        if s["I0 1位固定"][0][1] != s["I2 1位のpが低いときだけ軸変更"][0][1]:
            chg += 1; gain += (b > 0) and (a == 0); loss += (a > 0) and (b == 0)
    p(f"\nI2 の軸変更: {chg}R で変更（獲得 {gain}R・喪失 {loss}R）。")
    tb = [r for r in rs if C.buy_cond(r) and r["period"] == "test"]
    ax = [(pmap[(r['rid'], 0)], r['fin'][0] <= 3) for r in tb]
    a = np.array(ax)
    p(f"テスト期間の買い条件 {len(tb)}R・案G1位: 予測p平均 {a[:,0].mean()*100:.1f}% / 実際の3着内率 {a[:,1].mean()*100:.1f}%、"
      f"Brier {np.mean((a[:,0]-a[:,1])**2):.4f}")
    C.save_rows(rows, "plan_i_results.csv")
    pickle.dump(dict(pmap=pmap, thr=thr_of), open(C.CACHE / "plan_i_pred.pkl", "wb"))  # 自作キャッシュ
    (C.OUT / "plan_i.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
