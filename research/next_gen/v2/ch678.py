"""第6章 6点の各組の収益構造 / 第7章 H+I の詳細 / 第8章 過去モデルとの一致度 → out/ch6.md ch7.md ch8.md と CSV"""
import json
from itertools import combinations
import numpy as np, pandas as pd
import core as K
import common as C

SIXN = ["1-2-3", "1-2-4", "1-2-5", "1-3-4", "1-3-5", "1-4-5"]


def roi_of(sub, idx):
    inv = 100 * len(sub)
    pays = [K.trio_hit(r, [idx]) for r in sub]
    return (sum(pays) / inv * 100 if inv else np.nan), pays


def ex_k(pays, k):
    p = np.sort(np.array(pays, float))[::-1]
    return p[k:].sum() / (100 * (len(p) - k)) * 100 if len(p) > k else np.nan


# ---------------------------------------------------------------- 第6章
def ch6(rs, th):
    L = ["# 第6章 三連複1軸6点の各組の収益構造（買い条件・入替なし・全期間 535R）\n",
         "各組を100円ずつ買った場合。軸＝案G1位、組の番号は案Gの順位。**過去のROIで組を削ることはしない**（結果を見た選択になるため）。\n"]
    buy = [r for r in rs if C.buy_cond(r)]
    year = lambda r: r["dt"].year
    rows = []
    for nm, idx in zip(SIXN, K.SIX):
        roi, pays = roi_of(buy, idx)
        x = dict(組=nm, 的中=int(sum(p > 0 for p in pays)), 的中率=np.mean([p > 0 for p in pays]) * 100, ROI=roi, 払戻合計=sum(pays),
                 除1=ex_k(pays, 1), 除3=ex_k(pays, 3), 最大払戻=max(pays), 最大の寄与=max(pays) / max(sum(pays), 1) * 100)
        for per in ("train", "test", "live"):
            x[f"ROI_{per}"], _ = roi_of([r for r in buy if r["period"] == per], idx)
        for s in ("芝", "ダ"):
            x[f"ROI_{s}"], _ = roi_of([r for r in buy if r["surf"] == s], idx)
        for y in (2024, 2025, 2026):
            x[f"ROI_{y}"], _ = roi_of([r for r in buy if year(r) == y], idx)
        hitr = [r for r, p in zip(buy, pays) if p > 0]
        x["的中時の人気合計"] = np.mean([sum(r["pop"][list(idx)]) for r in hitr]) if hitr else np.nan
        x["的中時の最低人気"] = np.mean([max(r["pop"][list(idx)]) for r in hitr]) if hitr else np.nan
        ev = [r for r in buy if r["kind"] in ("oof", "test")]
        for lab, f in (("軸高", lambda r: r["pI_axis"] >= th[r["kind"]][0]), ("軸低", lambda r: r["pI_axis"] < th[r["kind"]][0]),
                       ("相手高", lambda r: r["pM"] >= th[r["kind"]][1]), ("相手低", lambda r: r["pM"] < th[r["kind"]][1])):
            x[f"ROI_{lab}"], _ = roi_of([r for r in ev if f(r)], idx)
        rows.append(x)
    D = pd.DataFrame(rows); D.to_csv(K.OUT / "ch6_combos.csv", index=False, encoding="utf-8-sig")
    f0 = lambda v: "—" if pd.isna(v) else f"{v:.0f}%"
    L.append("## 1. 組ごとの成績")
    L.append("| 組 | 的中 | 的中率 | ROI | 学習 / テスト / 実戦 | 芝 / ダ | 2024 / 2025 / 2026 | 除1 / 除3 | 最大払戻（全払戻に占める割合） | 的中時の人気（3頭の合計・最低人気） |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for x in rows:
        L.append(f"| {x['組']} | {x['的中']} | {x['的中率']:.1f}% | {x['ROI']:.0f}% | {f0(x['ROI_train'])} / {f0(x['ROI_test'])} / {f0(x['ROI_live'])} | "
                 f"{f0(x['ROI_芝'])} / {f0(x['ROI_ダ'])} | {f0(x['ROI_2024'])} / {f0(x['ROI_2025'])} / {f0(x['ROI_2026'])} | {f0(x['除1'])} / {f0(x['除3'])} | "
                 f"{x['最大払戻']:,.0f}円（{x['最大の寄与']:.0f}%） | {x['的中時の人気合計']:.1f}・{x['的中時の最低人気']:.1f}番人気 |")
    L.append("\n## 2. 軸信頼度・相手信頼度との関係（予測のある 2024-10以降の買い条件）")
    L.append("| 組 | 軸高 | 軸低 | 相手高 | 相手低 |"); L.append("|---|---|---|---|---|")
    for x in rows:
        L.append(f"| {x['組']} | {f0(x['ROI_軸高'])} | {f0(x['ROI_軸低'])} | {f0(x['ROI_相手高'])} | {f0(x['ROI_相手低'])} |")
    # 1-3-4 の再現性
    k = SIXN.index("1-3-4")
    days = sorted({r["day"] for r in buy}); ix = {d: i for i, d in enumerate(days)}
    A = np.zeros((len(days), 4))
    for r in buy:
        p134 = K.trio_hit(r, [K.SIX[k]]); pall = K.trio_hit(r, K.SIX)
        A[ix[r["day"]]] += (100, p134, 500, pall - p134)
    rng = np.random.default_rng(0); S = rng.integers(0, len(days), (10000, len(days)))
    s = A[S].sum(1)
    d134 = s[:, 1] / s[:, 0] * 100; doth = s[:, 3] / s[:, 2] * 100
    q = lambda v: f"{np.percentile(v, 2.5):.0f}〜{np.percentile(v, 97.5):.0f}%"
    o_tr = roi_of([r for r in buy if r["period"] == "train"], K.SIX[k])[0]
    o_te = roi_of([r for r in buy if r["period"] == "test"], K.SIX[k])[0]
    oth = lambda per: (sum(K.trio_hit(r, K.SIX) - K.trio_hit(r, [K.SIX[k]]) for r in buy if per is None or r["period"] == per) /
                       (500 * sum(1 for r in buy if per is None or r["period"] == per)) * 100)
    L.append("\n## 3. 1-3-4 は再現するか")
    L.append(f"- 1-3-4 単独: ROI {rows[k]['ROI']:.0f}%（95%区間 {q(d134)}・開催日ブートストラップ）、学習 {o_tr:.0f}% / テスト {o_te:.0f}%、除1 {rows[k]['除1']:.0f}% / 除3 {rows[k]['除3']:.0f}%")
    L.append(f"- 残り5点: ROI {oth(None):.0f}%（95%区間 {q(doth)}）、学習 {oth('train'):.0f}% / テスト {oth('test'):.0f}%")
    L.append(f"- 1-3-4 と残り5点の差の95%区間: {q(d134 - doth)}。1-3-4 が他より良い確率 {np.mean(d134 > doth)*100:.0f}%。")
    L.append("- 6組のうち最も良いものを後から選んでいるので、実際の優位は上の区間より小さく見積もるべき（6通りの比較の多重性）。")
    (K.OUT / "ch6.md").write_text("\n".join(L), encoding="utf-8"); print("\n".join(L))
    # グラフ用の累積
    cum = {}
    for nm, idx in zip(SIXN, K.SIX):
        cum[nm] = list(np.cumsum([K.trio_hit(r, [idx]) - 100 for r in buy]))
    json.dump(dict(cum=cum, days=[r["day"] for r in buy]), open(K.OUT / "ch6_cum.json", "w"), default=float)
    return D


# ---------------------------------------------------------------- 第7章
def ch7(rs):
    ev = [r for r in rs if r["kind"] in ("oof", "test")]
    oofn = [r for r in ev if r["kind"] == "oof" and not r["grade"]]
    thr = float(np.quantile([r["pI_axis"] for r in oofn], 1 / 3))
    def newaxis(r):
        if r["pI_axis"] >= thr: return 0
        return int(np.nanargmax(r["pI"][:3]))
    def H(r, unit_dirt=100):
        return [("tan", {r["nums"][0]}, unit_dirt)] if r["surf"] != "芝" else [("trio", C.trio_axis(r["nums"][0], r["nums"][1:5]), 100)]
    def HI(r, unit_dirt=100):
        if r["surf"] != "芝": return [("tan", {r["nums"][0]}, unit_dirt)]
        k = newaxis(r); P = r["nums"]
        return [("trio", C.trio_axis(P[k], [h for j, h in enumerate(P[:5]) if j != k]), 100)]
    L = ["# 第7章 H+I の詳細\n",
         f"H = 芝は三連複1軸6点・ダートは単勝1位。I = 案Gの1位の軸信頼度が低い（学習期間OOFの下位1/3＝{thr*100:.1f}%未満）ときだけ、上位3頭で軸信頼度が最大の馬に軸を替える。"
         "対象は予測のある買い条件レース（2024-10〜2026-09。2024-06〜09 と実戦期間は予測を作っていないため除く）。"
         "**H は前回、全期間の芝ダ別の成績を見てから作った仮説で、事前に決めた案ではない。**\n"]
    out = []
    for lab, sc in (("全体", lambda r: True), ("学習期間（OOF）", lambda r: r["kind"] == "oof"), ("テスト期間", lambda r: r["kind"] == "test")):
        for unit, ul in ((100, "ダ単勝100円"), (600, "ダ単勝600円（1R 600円に固定）")):
            dh = K.run(ev, lambda r: H(r, unit), lambda r: C.buy_cond(r) and sc(r)); dhi = K.run(ev, lambda r: HI(r, unit), lambda r: C.buy_cond(r) and sc(r))
            mh, mhi = K.metrics(dh), K.metrics(dhi); b = C.bootstrap_fast(dhi, dh, B=10000)
            out.append(dict(範囲=lab, 単位=ul, R=mh["R"], H的中=mh["的中率"], H_ROI=mh["ROI"], H除3=mh["除3ROI"], H_DD=mh["最大DD"], H連敗=mh["最長連敗"],
                            HI的中=mhi["的中率"], HI_ROI=mhi["ROI"], HI除3=mhi["除3ROI"], HI_DD=mhi["最大DD"], HI連敗=mhi["最長連敗"],
                            差CI=b["差_CI"], 差中央=b["差_中央値"]))
    L.append("## 1. H と H+I（同じレース・同じ並び）")
    L.append("| 範囲 | ダートの買い方 | R | H 的中/ROI・除3・最大DD・連敗 | H+I 的中/ROI・除3・最大DD・連敗 | ROI差の95%区間（対応あり・開催日） |")
    L.append("|---|---|---|---|---|---|")
    for x in out:
        L.append(f"| {x['範囲']} | {x['単位']} | {x['R']} | {x['H的中']:.1f}% / {x['H_ROI']:.0f}%・{x['H除3']:.0f}%・{x['H_DD']:,.0f}円・{x['H連敗']} | "
                 f"{x['HI的中']:.1f}% / {x['HI_ROI']:.0f}%・{x['HI除3']:.0f}%・{x['HI_DD']:,.0f}円・{x['HI連敗']} | {x['差CI'][0]:+.0f}〜{x['差CI'][1]:+.0f}pt |")
    # 変わったレース
    ch = []
    for r in ev:
        if not C.buy_cond(r) or r["surf"] != "芝": continue
        k = newaxis(r)
        if k == 0: continue
        a = C.pay_of(r, "trio", C.trio_axis(r["nums"][0], r["nums"][1:5])); b2 = C.pay_of(r, "trio", HI(r)[0][1])
        ch.append(dict(日付=r["day"], race_id=r["rid"], 期間=r["kind"], 元の軸=r["nums"][0], 新しい軸=r["nums"][k], 新軸の案G順位=k + 1,
                       元軸の信頼度=round(r["pI_axis"] * 100, 1), 新軸の信頼度=round(r["pI"][k] * 100, 1), H払戻=a, HI払戻=b2, 収支差=b2 - a,
                       元軸の着順=r["fin"][0], 新軸の着順=r["fin"][k]))
    Dc = pd.DataFrame(ch); Dc.to_csv(K.OUT / "ch7_changed.csv", index=False, encoding="utf-8-sig")
    dirt_ch = sum(1 for r in ev if C.buy_cond(r) and r["surf"] != "芝" and newaxis(r) != 0)
    L.append(f"\n## 2. 軸が替わったレース（芝のみ。ダートは単勝1位のままなので I は効かない。ダートで I の条件に当たるレースは {dirt_ch}R）")
    gain = Dc[(Dc.HI払戻 > 0) & (Dc.H払戻 == 0)]; lose = Dc[(Dc.HI払戻 == 0) & (Dc.H払戻 > 0)]
    L.append(f"- 軸が替わったレース {len(Dc)}R（学習 {int((Dc.期間=='oof').sum())} / テスト {int((Dc.期間=='test').sum())}）。"
             f"新たに当たった {len(gain)}R（+{gain.HI払戻.sum():,.0f}円）、外れになった {len(lose)}R（-{lose.H払戻.sum():,.0f}円）、"
             f"両方当たり {int(((Dc.HI払戻>0)&(Dc.H払戻>0)).sum())}R、収支差の合計 {Dc.収支差.sum():+,.0f}円")
    if len(Dc):
        best = Dc.収支差.idxmax()
        L.append(f"- 最も得をした1レース（{Dc.loc[best,'日付']} {Dc.loc[best,'race_id']}・{Dc.loc[best,'収支差']:+,.0f}円）を除くと、収支差の合計 {Dc.収支差.sum()-Dc.loc[best,'収支差']:+,.0f}円")
    L.append("\n| 日付 | race_id | 期間 | 元の軸→新しい軸（案G順位） | 信頼度 元→新 | 着順 元→新 | H払戻 | H+I払戻 | 差 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for x in ch:
        L.append(f"| {x['日付']} | {x['race_id']} | {x['期間']} | {x['元の軸']}→{x['新しい軸']}（{x['新軸の案G順位']}位） | {x['元軸の信頼度']}→{x['新軸の信頼度']}% | "
                 f"{x['元軸の着順']:.0f}→{x['新軸の着順']:.0f} | {x['H払戻']:,.0f} | {x['HI払戻']:,.0f} | {x['収支差']:+,.0f} |")
    # ダート単勝のみ
    L.append("\n## 3. ダートの単勝1位（H のダート部分だけ）")
    L.append("| 範囲 | R | 的中率 | ROI | 除3 | 最長連敗 |"); L.append("|---|---|---|---|---|---|")
    for lab, f in (("全期間（2024-06〜・予測不要）", lambda r: True), ("学習", lambda r: r["period"] == "train"), ("テスト", lambda r: r["period"] == "test"), ("実戦", lambda r: r["period"] == "live")):
        m = K.metrics(K.run(rs, lambda r: [("tan", {r["nums"][0]}, 100)], lambda r: C.buy_cond(r) and r["surf"] == "ダ" and f(r)))
        if m["R"]: L.append(f"| {lab} | {m['R']} | {m['的中率']:.1f}% | {m['ROI']:.0f}% | {m['除3ROI']:.0f}% | {m['最長連敗']} |")
    pd.DataFrame(out).to_csv(K.OUT / "ch7_summary.csv", index=False, encoding="utf-8-sig")
    (K.OUT / "ch7.md").write_text("\n".join(L), encoding="utf-8"); print("\n".join(L[:20]))
    return thr


# ---------------------------------------------------------------- 第8章
MODELS = ["G", "能力指数のみ", "着差モデル", "距離モデル", "調教師モデル", "LightGBM"]


def ch8(rs):
    s = pd.read_csv(K.OUT / "ch8_scores_base.csv", dtype={"race_id": str})
    lg = pd.read_csv(K.OUT / "ch8_scores_lgbm.csv")
    s = s.merge(lg, on=["日付", "馬名"], how="left")
    s["馬番"] = s["馬番"].astype(int)
    by = {rid: g for rid, g in s.groupby("race_id")}
    rows, corr = [], []
    for r in rs:
        if r["kind"] not in ("oof", "test") or r["rid"] not in by: continue
        g = by[r["rid"]].set_index("馬番")
        if not set(r["nums"]) <= set(g.index): continue
        ranks = {m: g[m].rank(ascending=False, method="min") for m in MODELS}
        a = r["nums"][0]
        rk = np.array([ranks[m][a] for m in MODELS[1:]])
        rows.append(dict(rid=r["rid"], kind=r["kind"], grade=r["grade"], buy=C.buy_cond(r), G_rank=ranks["G"][a], 平均順位=rk.mean(), 順位SD=rk.std(),
                         一位の数=int((rk == 1).sum()), 三位内の数=int((rk <= 3).sum()), y=float(r["fin"][0] <= 3), pI=r["pI_axis"],
                         trio=C.pay_of(r, "trio", C.trio_axis(a, r["nums"][1:5])) > 0))
        R = pd.DataFrame(ranks); corr.append(R.corr(method="spearman").values)
    D = pd.DataFrame(rows); D.to_csv(K.OUT / "ch8_agreement.csv", index=False, encoding="utf-8-sig")
    L = ["# 第8章 過去に不採用にしたモデルとの一致度\n",
         "対象モデル（重みは2025-06以前で推定・各レース日より前の情報のみ）: 案G（基準）・能力指数のみ（v3のθ）・着差モデル（着順0.5＋秒差0.5の能力指数で案Gを作り直し）・"
         "距離モデル（案G＋同じ距離帯の残差）・調教師モデル（案G＋調教師の3着内率）・LightGBM（ランキング学習 L2）。"
         "案Gの1位の馬が、残り5モデルで何位か。対象は 2024-10以降の 2勝以上レース。\n",
         f"- 案Gの1位が ch8 の案G採点でも1位: {(D.G_rank==1).mean()*100:.1f}%（2つの案Gは同じ重み・同じ入力で、差は払戻・同名処理の違いによる行の違いのみ）\n"]
    Cm = np.nanmean(np.array(corr), 0)
    L.append("## 1. レース内の順位相関（スピアマン・レースごとの平均）")
    L.append("| | " + " | ".join(MODELS) + " |"); L.append("|---|" + "---|" * len(MODELS))
    for i, m in enumerate(MODELS):
        L.append(f"| {m} | " + " | ".join(f"{Cm[i,j]:.2f}" for j in range(len(MODELS))) + " |")
    L.append("\n相関が0.9を超える組は、ほぼ同じ順位をつけている（実質的に同じモデル）。")
    L.append("\n## 2. 案Gの1位を残り5モデルのうち何モデルが1位にしたか")
    L.append("| 範囲 | 1位にしたモデル数 | R | 案G1位の3着内率 | 三連複1軸6点 的中率 | 平均の案I確率 |"); L.append("|---|---|---|---|---|---|")
    for lab, f in (("テスト・2勝以上重賞以外", lambda d: d[(d.kind == "test") & ~d.grade]), ("テスト・買い条件", lambda d: d[(d.kind == "test") & d.buy]),
                   ("学習（OOF）・2勝以上重賞以外", lambda d: d[(d.kind == "oof") & ~d.grade])):
        d = f(D)
        for k, g in d.groupby(pd.cut(d.一位の数, [-1, 1, 3, 4, 5], labels=["0〜1", "2〜3", "4", "5（全モデル一致）"]), observed=True):
            L.append(f"| {lab} | {k} | {len(g)} | {g.y.mean()*100:.1f}% | {g.trio.mean()*100:.1f}% | {g.pI.mean()*100:.1f}% |")
    L.append(f"\n- 一致度の平均（テスト・2勝以上重賞以外）: 平均順位 {D[(D.kind=='test')&~D.grade].平均順位.mean():.2f}位・順位SD {D[(D.kind=='test')&~D.grade].順位SD.mean():.2f}・"
             f"1位にしたモデル数 {D[(D.kind=='test')&~D.grade].一位の数.mean():.2f}・3位内にしたモデル数 {D[(D.kind=='test')&~D.grade].三位内の数.mean():.2f}")
    # 案I に足して改善するか
    tr = D[(D.kind == "oof") & ~D.grade].copy(); te = D[(D.kind == "test") & ~D.grade].copy()
    for d in (tr, te):
        d["lgp"] = np.log(d.pI / (1 - d.pI)); d["agr"] = d.一位の数; d["msd"] = d.順位SD
    def fit(cols):
        X = np.c_[np.ones(len(tr)), tr[cols].values]; y = tr.y.values; w = np.zeros(X.shape[1]); Rg = np.eye(len(w)); Rg[0, 0] = 0
        for _ in range(50):
            p = 1 / (1 + np.exp(-X @ w)); H = (X * (p * (1 - p))[:, None]).T @ X + Rg; w -= np.linalg.solve(H, X.T @ (p - y) + Rg @ w)
        Xt = np.c_[np.ones(len(te)), te[cols].values]; return 1 / (1 + np.exp(-Xt @ w)), w
    sc = lambda p: (np.mean((p - te.y) ** 2), -np.mean(te.y * np.log(p) + (1 - te.y) * np.log(1 - p)))
    L.append("\n## 3. 一致度を案Iに足すと軸の3着内予測が良くなるか（学習=OOF期間で推定・テスト期間で評価）")
    L.append("| モデル | 係数 | テスト Brier | テスト LogLoss |"); L.append("|---|---|---|---|")
    b0 = sc(te.pI.values); L.append(f"| 案I そのまま | — | {b0[0]:.4f} | {b0[1]:.4f} |")
    for cols in (["lgp"], ["lgp", "agr"], ["lgp", "msd"], ["lgp", "agr", "msd"]):
        p, w = fit(cols); b = sc(p)
        L.append(f"| 補正: {' + '.join(cols)} | {', '.join(f'{x:+.3f}' for x in w[1:])} | {b[0]:.4f} | {b[1]:.4f} |")
    L.append("\n（lgp=案I確率のロジット、agr=1位にしたモデル数、msd=順位のSD。最初の行との差が改善量。）")
    L.append("\n**注意: 他の5モデルの重みは学習期間全体（〜2025-06）で推定しているため、学習期間（OOF）の一致度は当てはめ済みの値で、"
             "上の補正の推定には将来情報が混ざる**（学習期間で「5モデル一致」の3着内率が82.7%と高すぎるのはそのため）。"
             "そこで、テスト期間の前半（2025-07〜12）で補正を推定し、後半（2026-01〜09）で評価した結果を下に示す（どちらの期間も5モデルの重みは推定に使っていない）。")
    rid_dt = {r["rid"]: r["dt"] for r in rs}
    te["dt"] = te.rid.map(rid_dt); a = te[te.dt < pd.Timestamp("2026-01-01")].copy(); b = te[te.dt >= pd.Timestamp("2026-01-01")].copy()
    def fit2(cols):
        X = np.c_[np.ones(len(a)), a[cols].values]; y = a.y.values; w = np.zeros(X.shape[1]); Rg = np.eye(len(w)); Rg[0, 0] = 0
        for _ in range(50):
            p = 1 / (1 + np.exp(-X @ w)); H = (X * (p * (1 - p))[:, None]).T @ X + Rg; w -= np.linalg.solve(H, X.T @ (p - y) + Rg @ w)
        return 1 / (1 + np.exp(-np.c_[np.ones(len(b)), b[cols].values] @ w)), w
    sc2 = lambda p: (np.mean((p - b.y) ** 2), -np.mean(b.y * np.log(p) + (1 - b.y) * np.log(1 - p)))
    L.append(f"\n| モデル（前半 {len(a)}R で推定 → 後半 {len(b)}R で評価） | 係数 | 後半 Brier | 後半 LogLoss |"); L.append("|---|---|---|---|")
    b0 = sc2(b.pI.values); L.append(f"| 案I そのまま | — | {b0[0]:.4f} | {b0[1]:.4f} |")
    for cols in (["lgp"], ["lgp", "agr"], ["lgp", "msd"], ["lgp", "agr", "msd"]):
        pp, w = fit2(cols); bb = sc2(pp)
        L.append(f"| 補正: {' + '.join(cols)} | {', '.join(f'{x:+.3f}' for x in w[1:])} | {bb[0]:.4f} | {bb[1]:.4f} |")
    (K.OUT / "ch8.md").write_text("\n".join(L), encoding="utf-8"); print("\n".join(L))
    np.save(K.OUT / "ch8_corr.npy", Cm)


def main():
    rs = K.races(); H, R, M = K.build_predictions(); K.attach(rs, H, R)
    th = {k: tuple(v) for k, v in json.load(open(K.OUT / "thresholds.json")).items()}
    ch6(rs, th); thr = ch7(rs); ch8(rs)
    json.dump(dict(I_thr=thr), open(K.OUT / "ch7_thr.json", "w"))


if __name__ == "__main__":
    main()
