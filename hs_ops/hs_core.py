"""HS 運用レイヤーの計算部分（H7・SPL・P1・G0 の点と順位、SPL の着順確率）。

第11.6次 predict116.py と同じ計算（係数・式は変えない）を、日付を問わず動くようにしたもの:
  - P1・P3n・T3・W3 = 第6次の四半期係数（2026-10-01 区切り）、G2-B = 第5.6次の実戦係数、SPL = 第7次（2026-10-01 区切り）、G0 = 本番CSVの総合点（案G）。
  - H7: 軸 = z(z_G2B + z_P1) の最大、相手 = z(z_T3 + z_G2B) の順。SPL: 段階別 Plackett-Luce（入力 G2-B, P1, P3n, T3, W3, G0 の z）。
  - 予想日より前の出走データ・能力指数だけを使う。候補は本番の予想CSVにいる馬（朝の予想時点の出走予定）。オッズは記録時刻までの発売中の記録。
  - 結果・払戻は読まない。"""
import json, re, sys
from datetime import datetime
from pathlib import Path
import numpy as np, pandas as pd

BASE = Path(__file__).resolve().parents[1]; NG = BASE / "research" / "next_gen"
sys.path[:0] = [str(NG / "v105"), str(NG / "v7"), str(NG / "v116")]
import shadow_v105 as SV   # noqa: E402
import prob7 as PR          # noqa: E402

ZS = ["G2-B", "P1", "P3n", "T3", "W3", "G0"]
Q = "2026-10-01"
VERSION = f"HS-1 / P1・P3n・T3・W3=v6 四半期係数 q{Q} / G2-B=v56 実戦係数 / SPL=v7 q{Q} / G0=本番総合点"
FS = frozenset


def prod_csvs(d):
    """本番の予想CSV → {race_id: パス}（race_id は CSV の ■レース情報 の行から）"""
    out = {}
    for f in sorted((BASE / "results" / d).glob("*/score_*.csv")):
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("■レース情報"):
                c = line.split(",")
                if len(c) > 2 and re.fullmatch(r"\d{12}", c[2].strip()): out[c[2].strip()] = f
                break
    return out


def apply_coef(X, name):
    cf = [c for c in pd.read_pickle(NG / "v6" / "ckpt" / f"coef_{name}.pkl") if str(pd.Timestamp(c["q"]).date()) == Q][0]   # 自作の係数ファイル
    from fit6 import Prep
    pp = Prep.__new__(Prep); pp.cols = cf["cols"]
    for k in ("lo", "hi", "med", "mu", "sd"): setattr(pp, k, np.asarray(cf[k]))
    miss = [c for c in cf["cols"] if c not in X.columns]
    for c in miss: X[c] = np.nan
    return pp(X) @ np.asarray(cf["w"]), len(miss)


def snapshot(rid, asof):
    """記録時刻 asof までの当日最新の発売中オッズ → dict(取得時刻, 単勝{馬番:倍}, 馬連{組:倍}, 三連複{組:倍})"""
    best = None
    for f in sorted((BASE / "cache" / "odds_snapshots" / rid).glob(f"{asof:%Y%m%d}_*.json")):
        js = json.loads(f.read_text())
        if js.get("status") != "middle": continue
        t = datetime.strptime(js["fetched_at"], "%Y-%m-%d %H:%M:%S")
        if t > asof: continue
        best = js
    if not best: return dict(取得時刻="", 単勝={}, 馬連={}, 三連複={})
    o = best.get("odds") or {}

    def tab(k, n):
        out = {}
        for key, v in (o.get(k) or {}).items():
            try:
                nums = tuple(int(key[i:i + 2]) for i in range(0, 2 * n, 2))
                out[nums[0] if n == 1 else FS(nums)] = float(v[0])
            except Exception: pass
        return out
    return dict(取得時刻=best["fetched_at"], 単勝=tab("1", 1), 馬連=tab("4", 2), 三連複=tab("7", 3))


def compute(d, asof, log):
    """→ X（1行=1頭）, tens {rid: (T, 馬番配列)}, csvs, odds {rid: snapshot}"""
    csvs = prod_csvs(d)
    if not csvs: raise RuntimeError(f"{d} の本番予想CSVが無い")
    X, newest = SV.build_X(d, list(csvs), replay=False)
    if X is None: raise RuntimeError("出馬表を作れなかった")
    log.append(f"出走データの最終日 {newest.date()}（予想日より前だけを使用）・本番CSV {len(csvs)}R")
    keep = [(rid, int(n)) for rid, f in csvs.items() for n in SV.prod_table(f).馬番]
    K = pd.DataFrame(keep, columns=["rid", "num"]).assign(_c=True)
    X["num"] = X.num.astype(int); n0 = len(X)
    X = X.merge(K, on=["rid", "num"], how="left"); X = X[X._c.notna()].drop(columns="_c").reset_index(drop=True)
    miss_r = sorted(set(csvs) - set(X.rid))
    log.append(f"出馬表 {n0}頭 → 本番CSVの候補 {len(X)}頭" + (f"・出馬表が取れなかったレース {miss_r}" if miss_r else ""))
    X = SV.scores(X, d, csvs)
    for nm in ("P1", "P3n", "T3", "W3"):
        X[f"s:{nm}"], nmiss = apply_coef(X, nm); log.append(f"{nm}: 特徴の欠け列 {nmiss}")
    X["s:G2-B"] = X.u_G2B
    G0 = []
    for rid, g in X.groupby("rid", sort=False):
        C = SV.prod_table(csvs[rid]).set_index("馬番")
        for n in g.num:
            G0.append(dict(rid=rid, num=int(n), **{"s:G0": pd.to_numeric(C.総合点.get(n), errors="coerce"), "G0順位": int(C.順位.get(n)),
                                                 "調教コメント": C.調教コメント.get(n), "能力指数": C.能力指数.get(n), "本番オッズ": C.単勝オッズ.get(n)}))
    X = X.merge(pd.DataFrame(G0), on=["rid", "num"], how="left")
    for c in ZS:
        s = X[f"s:{c}"]; X[f"s:{c}"] = s.fillna(X.groupby("rid")[f"s:{c}"].transform("min") - 1)
        X[f"z:{c}"] = SV.zr(X[f"s:{c}"], X.rid)
    X["ax:H7"] = SV.zr(X["z:G2-B"] + X["z:P1"], X.rid); X["pt:H7"] = SV.zr(X["z:T3"] + X["z:G2-B"], X.rid)
    PP = pd.DataFrame(pd.read_pickle(NG / "v7" / "ckpt" / "prob_params.pkl")); PP["q"] = pd.to_datetime(PP.q)   # 自作の係数ファイル
    p = PP[PP.q == pd.Timestamp(Q)].iloc[0]
    tens = {}
    for c in ("p1:SPL", "pt2:SPL", "pt3:SPL"): X[c] = np.nan
    for rid, ix in X.groupby("rid", sort=False).indices.items():
        z = X.loc[X.index[ix], [f"z:{c}" for c in ZS]].values
        T = PR.tensor_pl(z @ np.array(p.b2_1), z @ np.array(p.b2_2), z @ np.array(p.b2_3)); mg = PR.marg(T)
        tens[rid] = (T, X.num.values[ix].astype(int))
        X.loc[X.index[ix], "p1:SPL"] = mg["p1"]; X.loc[X.index[ix], "pt2:SPL"] = mg["pt2"]; X.loc[X.index[ix], "pt3:SPL"] = mg["pt3"]
    odds = {rid: snapshot(rid, asof) for rid in X.rid.unique()}
    X["朝オッズ"] = [odds[r]["単勝"].get(int(n), np.nan) for r, n in zip(X.rid, X.num)]
    X["朝人気"] = X.groupby("rid").朝オッズ.rank(method="min")
    X["P1順位"] = X.groupby("rid")["s:P1"].rank(ascending=False, method="first").astype(int)
    return X, tens, csvs, odds


def order(g, ax, pt):
    """1位 = ax 最大（同点は馬番の小さい方）、2位以下 = 残りを pt の高い順（同点は馬番順）"""
    g = g.sort_values("num")
    a = int(g.loc[g[ax].idxmax()].num)
    return [a] + [int(h) for h in g.sort_values(pt, ascending=False, kind="stable").num if int(h) != a]


def trio6(o):
    import itertools
    return [FS({o[0], x, y}) for x, y in itertools.combinations(o[1:5], 2)]


def p_trio(T, nums, c):
    ix = [int(np.where(nums == h)[0][0]) for h in c]
    import itertools
    return float(sum(T[a, b, e] for a, b, e in itertools.permutations(ix)))


def key3(c): return "-".join(str(h) for h in sorted(c))
