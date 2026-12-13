"""
第2次検証の共通部分。前回の common.py（race_id 単位・払戻の読み直し済み）を土台に、
  - 発走時刻順の並び（race_result の start_time）
  - 学習期間内の時系列OOF（四半期ごと。各区切りで案Gの重み・案I・案M・案N・γ をその前のデータだけで推定）
  - 案I（軸の3着内確率）・案M（相手捕捉の条件付き確率）・案N（6点の的中確率 N1/N2/N3）
を作る。予測はすべて out2/predictions_*.csv に保存する。
"""
import json, sys
from itertools import combinations, permutations
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common as C                                   # noqa: E402
sys.path.insert(0, str(C.BASE / "analyze"))
import market_residual_model as MR                   # noqa: E402

OUT = HERE / "out"; OUT.mkdir(exist_ok=True)
CACHE = HERE / "cache"; CACHE.mkdir(exist_ok=True)
TRAIN_END, TEST_END = pd.Timestamp("2025-07-01"), pd.Timestamp("2026-09-14")
# 時系列OOFの区切り（学習期間内）。最初の区間（〜2024-09）は前のデータが無いので OOF なし。
BLOCKS = [(pd.Timestamp("2024-10-01"), pd.Timestamp("2025-01-01")), (pd.Timestamp("2025-01-01"), pd.Timestamp("2025-04-01")),
          (pd.Timestamp("2025-04-01"), pd.Timestamp("2025-07-01"))]
GAMMAS = (1.0, 0.9, 0.8, 0.7)
BIN_I = [("S", 0.70, 9), ("A", 0.60, 0.70), ("B", 0.50, 0.60), ("C", 0.40, 0.50), ("D", -1, 0.40)]
FEATS_I = ["u_c", "gap_best_other", "rank_inv", "posr_sd", "posr_mean", "big_rate", "log_eff", "log_runs", "rec_sd",
           "log_rest", "surf_t3_s", "abs_dchg", "mg_sd", "theta_unc", "n"]
FEATS_M = ["g56", "in_out", "S4", "Neff_ex", "pI_rel", "n", "turf"]
FEATS_N3 = ["lg_pI", "lg_pM", "g56", "n", "turf"]


# ------------------------------------------------------------ レース一覧
def races():
    rs = C.build_races(mode="fixed")["races"]
    for r in rs:
        if "start" not in r:
            try:
                r["start"] = json.loads((C.BASE / "cache/race_result" / f"{r['rid']}.json").read_text()).get("start_time", "") or "99:99"
            except FileNotFoundError:
                r["start"] = "99:99"
    rs.sort(key=lambda r: (r["dt"], r["start"], r["rid"]))
    for k, r in enumerate(rs):
        r["seq"] = k                                  # 発走時刻順の通し番号
    return rs


def ledger(rows):
    """発走時刻順（日付→発走時刻→race_id）に安定ソート"""
    d = pd.DataFrame(rows)
    if not len(d): return d
    return d.sort_values("seq", kind="mergesort").reset_index(drop=True)


def run(races_, fn, scope):
    rows = []
    for r in races_:
        if not scope(r): continue
        b = fn(r)
        if not b: continue
        inv = sum(len(c) * u for _, c, u in b)
        pay = sum((C.pay_of(r, k, c) or 0) * u / 100 for k, c, u in b)
        rows.append(dict(seq=r["seq"], day=r["day"], month=r["month"], dt=r["dt"], period=r["period"], n=r["n"], surf=r["surf"],
                         rid=r["rid"], inv=inv, pay=pay))
    return ledger(rows)


def metrics(d):
    if d is None or not len(d): return dict(R=0)
    m = C.metrics(d)
    hp = d.pay[d.pay > 0]
    m["的中時平均"] = float(hp.mean()) if len(hp) else np.nan
    return m


# ------------------------------------------------------------ 案Gの重みを区切りごとに推定し直す
def refit_u(rs, cutoff):
    """cutoff より前のレースだけで 案G（3変数の条件付きロジット・L2 0.5）を推定し、全レースの u を返す"""
    tr = [r for r in rs if r["dt"] < cutoff]
    X = np.vstack([np.c_[r["v3"], r["rest"], r["ace"]] for r in tr])
    mu, sd = X.mean(0), X.std(0, ddof=1) + 1e-9
    win = np.concatenate([(r["fin"] == 1).astype(float) for r in tr])
    ridx = np.concatenate([np.full(r["n"], k) for k, r in enumerate(tr)])
    w = MR.fit((X - mu) / sd, win, ridx, len(tr), l2=0.5, iters=1200)
    return {r["rid"]: ((np.c_[r["v3"], r["rest"], r["ace"]] - mu) / sd) @ w for r in rs}, w


# ------------------------------------------------------------ 案I
def horse_rows(r, u):
    rows = []
    for i in range(r["n"]):
        f = r["feats"][i]; others = np.delete(u, i)
        st, sn = f["surf_t3"], f["surf_n"]
        rows.append(dict(rid=r["rid"], i=i, y=float(r["fin"][i] <= 3),
                         u_c=u[i] - u.mean(), gap_best_other=u[i] - others.max(), rank_inv=1.0 / (i + 1),
                         posr_sd=f["posr_sd"], posr_mean=f["posr_mean"], big_rate=f["big_rate"],
                         log_eff=np.log1p(f["eff_runs"]), log_runs=np.log1p(f["n_runs"]), rec_sd=f["rec_sd"],
                         log_rest=np.log1p(f["rest_days"]) if not np.isnan(f["rest_days"]) else np.nan,
                         surf_t3_s=((st * sn if not np.isnan(st) else 0) + 0.75) / (sn + 3),
                         abs_dchg=abs(f["dist_chg"]) / 400 if not np.isnan(f["dist_chg"]) else np.nan,
                         mg_sd=f["mg_sd"], theta_unc=1 / np.sqrt(1 + f["eff_runs"]), n=r["n"]))
    return rows


class Logit:
    def __init__(self, feats, lam=1.0):
        self.f, self.lam = feats, lam

    def _X(self, d):
        X = d[self.f].astype(float).copy()
        miss = X.isna().astype(float)
        X = (X.fillna(self.mu) - self.mu) / self.sd
        cols = [X] + [miss[[c]].rename(columns={c: c + "_na"}) for c in self.na_cols]
        return np.c_[np.ones(len(X)), pd.concat(cols, axis=1).values]

    def fit(self, d):
        X0 = d[self.f].astype(float)
        self.mu, self.sd = X0.mean(), X0.std().replace(0, 1).fillna(1)
        self.na_cols = [c for c in self.f if X0[c].isna().mean() > 0.01]
        X = self._X(d); y = d["y"].values.astype(float)
        w = np.zeros(X.shape[1]); R = np.eye(len(w)) * self.lam; R[0, 0] = 0
        for _ in range(50):
            pr = 1 / (1 + np.exp(-X @ w))
            H = (X * (pr * (1 - pr))[:, None]).T @ X + R
            step = np.linalg.solve(H, X.T @ (pr - y) + R @ w); w -= step
            if np.abs(step).max() < 1e-9: break
        self.w = w; self.names = ["切片"] + self.f + [c + "_na" for c in self.na_cols]
        return self

    def predict(self, d):
        return 1 / (1 + np.exp(-self._X(d) @ self.w))

    def to_json(self):
        return dict(feats=self.f, lam=self.lam, mu=self.mu.to_dict(), sd=self.sd.to_dict(), na_cols=self.na_cols, w=list(map(float, self.w)))

    @classmethod
    def from_json(cls, j):
        m = cls(j["feats"], j["lam"]); m.mu = pd.Series(j["mu"]); m.sd = pd.Series(j["sd"]); m.na_cols = j["na_cols"]; m.w = np.array(j["w"])
        return m


# ------------------------------------------------------------ 案M / 案N の特徴
def softmax(u):
    e = np.exp(u - u.max()); return e / e.sum()


def race_feats(r, u, pI):
    """u: そのレースの案G効用（案G順に並んだもの）、pI: 各馬の案I確率（同順）"""
    n = r["n"]; ex = u[1:]
    pe = softmax(ex)
    tail = u[5:min(n, 10)]
    return dict(g56=u[4] - u[5], g26=u[1] - u[5], g36=u[2] - u[5], g46=u[3] - u[5], in_out=u[1:5].mean() - tail.mean(),
                S4=np.sort(pe)[::-1][:4].sum(), Neff_ex=1 / (pe ** 2).sum(), H_ex=-(pe * np.log(pe)).sum(),
                pI_rel=float(np.mean(pI[1:5])), unc_rel=float(np.mean([1 / np.sqrt(1 + r["feats"][i]["eff_runs"]) for i in range(1, 5)])),
                n=n, turf=float(r["surf"] == "芝"))


def order_prob(pw, q, a, b, c):
    return pw[a] * q[b] / (1 - q[a]) * q[c] / (1 - q[a] - q[b])


def n2_prob(u, g, combos):
    pw = softmax(u); q = pw ** g; q = q / q.sum()
    return sum(sum(order_prob(pw, q, *o) for o in permutations(c)) for c in combos)


def choose_gamma(rs_u):
    ll = {}
    for g in GAMMAS:
        s = 0
        for u, fin in rs_u:
            pw = softmax(u); q = pw ** g; q = q / q.sum()
            o = [int(np.where(fin == k)[0][0]) for k in (1, 2, 3) if (fin == k).sum() == 1]
            if len(o) == 3: s += np.log(order_prob(pw, q, *o))
        ll[g] = s
    return max(ll, key=ll.get)


def trio_hit(r, combos_idx):
    P = r["nums"]
    return C.pay_of(r, "trio", {frozenset(P[i] for i in c) for c in combos_idx})


SIX = [(0, a, b) for a, b in combinations(range(1, 5), 2)]


# ------------------------------------------------------------ 全予測の作成
def build_predictions(force=False):
    """各レース・各馬の予測を作る。戻り値: (horse_df, race_df, models)。
    period_eval: 'oof'（学習期間内の時系列OOF）/'test'/'none'（最初の区間）"""
    hp, rp, mp = OUT / "predictions_horse.csv", OUT / "predictions_race.csv", OUT / "models.json"
    if hp.exists() and rp.exists() and mp.exists() and not force:
        return pd.read_csv(hp, dtype={"rid": str}), pd.read_csv(rp, dtype={"rid": str}), json.loads(mp.read_text())
    rs = races()
    schemes = [(a, b, "oof") for a, b in BLOCKS] + [(TRAIN_END, TEST_END, "test")]
    H_all, R_all, models = [], [], {}
    for a, b, kind in schemes:
        if kind == "test":
            u_of = {r["rid"]: r["u"] for r in rs}          # 本番と同じ（学習期間全体で推定した重み）
        else:
            u_of, w = refit_u(rs, a)
        prior = [r for r in rs if r["dt"] < a and not r["grade"]]
        evalr = [r for r in rs if a <= r["dt"] < b]
        # 案I
        Htr = pd.DataFrame([x for r in prior for x in horse_rows(r, u_of[r["rid"]])])
        mI = Logit(FEATS_I).fit(Htr)
        pI_prior = dict(zip(zip(Htr.rid, Htr.i), mI.predict(Htr)))
        Hev = pd.DataFrame([x for r in evalr for x in horse_rows(r, u_of[r["rid"]])])
        Hev["pI"] = mI.predict(Hev); Hev["kind"] = kind
        pI_ev = dict(zip(zip(Hev.rid, Hev.i), Hev.pI))
        # γ
        g = choose_gamma([(u_of[r["rid"]], r["fin"]) for r in prior])
        # 案M（軸が3着内のレースのみで学習）。学習側の pI は学習データ内の当てはめ値（区切りの前のデータだけで推定済み）
        def rf(r, pmap):
            u = u_of[r["rid"]]; pI = np.array([pmap[(r["rid"], i)] for i in range(r["n"])])
            f = race_feats(r, u, pI)
            hit = trio_hit(r, SIX) > 0
            f.update(rid=r["rid"], pI_axis=pI[0], axis_t3=float(r["fin"][0] <= 3), y_trio=float(hit), pN2=n2_prob(u, g, SIX), gamma=g)
            f["y"] = float(hit) if r["fin"][0] <= 3 else np.nan
            return f
        Rtr = pd.DataFrame([rf(r, pI_prior) for r in prior])
        mM = Logit(FEATS_M).fit(Rtr[Rtr.axis_t3 == 1])
        Rtr["pM"] = mM.predict(Rtr)
        Rev = pd.DataFrame([rf(r, pI_ev) for r in evalr])
        Rev["pM"] = mM.predict(Rev)
        # 案N3（6点の的中を直接）
        for D in (Rtr, Rev):
            D["lg_pI"] = np.log(D.pI_axis / (1 - D.pI_axis)); D["lg_pM"] = np.log(D.pM / (1 - D.pM))
        mN = Logit(FEATS_N3).fit(Rtr.assign(y=Rtr.y_trio))
        Rev["pN3"] = mN.predict(Rev); Rev["pN1"] = Rev.pI_axis * Rev.pM; Rev["kind"] = kind
        H_all.append(Hev); R_all.append(Rev)
        models[f"{kind}_{a.date()}"] = dict(trained_before=str(a.date()), gamma=g, I=mI.to_json(), M=mM.to_json(), N3=mN.to_json(),
                                            n_train_horses=len(Htr), n_train_races_M=int((Rtr.axis_t3 == 1).sum()),
                                            train_median_pI=float(Rtr.pI_axis.median()), train_median_pM=float(Rtr.pM.median()))
        print(f"  {kind} {a.date()}〜{b.date()}: 学習 {len(prior)}R → 評価 {len(evalr)}R（γ={g}）")
    H = pd.concat(H_all, ignore_index=True); R = pd.concat(R_all, ignore_index=True)
    H.to_csv(hp, index=False, encoding="utf-8-sig"); R.to_csv(rp, index=False, encoding="utf-8-sig")
    mp.write_text(json.dumps(models, ensure_ascii=False, indent=1, default=float))
    return H, R, models


def attach(rs, H, R):
    """races に pI（各馬）・pM・pN1/2/3・kind を付ける"""
    hm = {(a, b): c for a, b, c in zip(H.rid, H.i, H.pI)}
    Rk = R.set_index("rid")
    for r in rs:
        if r["rid"] in Rk.index:
            x = Rk.loc[r["rid"]]
            r["pI"] = np.array([hm.get((r["rid"], i), np.nan) for i in range(r["n"])])
            for k in ("pM", "pN1", "pN2", "pN3", "kind", "pI_axis"):
                r[k] = x[k]
        else:
            r["kind"] = "none"
    return rs


def binI(p):
    for name, lo, hi in BIN_I:
        if lo <= p < hi: return name
    return "?"
