"""
次世代ロジック検証の共通基盤（本番コードは読み取りのみ・変更しない）

- build_races(): バックテスト用のレース一覧を作り cache/races.pkl に保存（案G効用・着順・確定人気・過去走由来の特徴・払戻）
- metrics(): 第11章の指標一式
- bootstrap(): 開催日単位のブロックブートストラップ
"""
import json, pickle, re, sys
from collections import defaultdict
from itertools import combinations, permutations
from pathlib import Path
import numpy as np, pandas as pd

BASE = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"; CACHE.mkdir(exist_ok=True)
OUT = HERE / "out"; OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(BASE / "analyze"))

TRAIN_START, TRAIN_END, TEST_END = pd.Timestamp("2024-06-15"), pd.Timestamp("2025-07-01"), pd.Timestamp("2026-09-14")
FOLDS = [(pd.Timestamp("2025-01-01"), pd.Timestamp("2025-04-01")), (pd.Timestamp("2025-04-01"), pd.Timestamp("2025-07-01"))]


def period(dt):
    return "train" if dt < TRAIN_END else ("test" if dt < TEST_END else "live")


# ---------------------------------------------------------------- 過去走（予想日より前のみ）
def _histories():
    id2name = {}
    for p in (BASE / "cache" / "race_result").glob("*.json"):
        for e in json.loads(p.read_text()).get("entries", []):
            if e.get("horse_id"):
                id2name[e["horse_id"]] = e.get("horse_name", "")
    out = {}
    for p in (BASE / "cache" / "horse_full_history").glob("*.json"):
        nm = id2name.get(p.stem)
        if not nm:
            continue
        rows = []
        for r in json.loads(p.read_text()):
            m = re.match(r"(\d{4})/(\d{2})/(\d{2})", r.get("date_raw", ""))
            dm = re.match(r"^(芝|ダ)(\d+)", r.get("dist_raw", ""))
            if not m or not dm or not str(r.get("pos_raw", "")).isdigit():
                continue
            fld = int(r["field"]) if str(r.get("field", "")).isdigit() else 0
            c1 = str(r.get("corner", "")).split("-")[0]
            try:
                mg = float(r.get("margin", ""))
            except ValueError:
                mg = np.nan
            rows.append(dict(dt=pd.Timestamp(*map(int, m.groups())), pos=int(r["pos_raw"]), fld=fld, mg=mg,
                             surf=dm.group(1), dist=int(dm.group(2)),
                             c1r=(int(c1) / fld) if c1.isdigit() and fld else np.nan))
        out[nm] = sorted(rows, key=lambda x: x["dt"])
    return out


def _hist_feats(h, dt, surf, dist):
    """予想日 dt より前の過去走から 案I・案L の特徴を作る"""
    h = [x for x in h if x["dt"] < dt]
    f = dict(n_runs=len(h))
    if not h:
        return dict(n_runs=0, posr_sd=np.nan, big_rate=np.nan, eff_runs=0.0, rec_sd=np.nan, rest_days=np.nan,
                    surf_t3=np.nan, surf_n=0, dist_chg=np.nan, mg_sd=np.nan, c1r=np.nan, posr_mean=np.nan)
    posr = np.array([(x["pos"] - 1) / max(x["fld"] - 1, 1) for x in h if x["fld"] > 1])   # 0=1着 1=最下位
    w = np.array([np.exp(-(dt - x["dt"]).days / 365) for x in h])
    rec = posr[-5:] if len(posr) else posr
    same = [x for x in h if x["surf"] == surf]
    mg = np.array([x["mg"] for x in h[-8:] if not np.isnan(x["mg"])])
    c1 = [x["c1r"] for x in h[-5:] if not np.isnan(x["c1r"])]
    f.update(posr_sd=float(np.std(posr)) if len(posr) >= 2 else np.nan,
             posr_mean=float(np.mean(rec)) if len(rec) else np.nan,
             big_rate=float(np.mean([(x["pos"] / max(x["fld"], 1) > 0.7) or (x["mg"] >= 1.5) for x in h[-10:]])),
             eff_runs=float(w.sum()), rec_sd=float(np.std(rec)) if len(rec) >= 2 else np.nan,
             rest_days=float((dt - h[-1]["dt"]).days), surf_n=len(same),
             surf_t3=float(np.mean([x["pos"] <= 3 for x in same])) if same else np.nan,
             dist_chg=float(dist - h[-1]["dist"]), mg_sd=float(np.std(mg)) if len(mg) >= 2 else np.nan,
             c1r=float(np.mean(c1)) if len(c1) >= 2 else np.nan)
    return f


# ---------------------------------------------------------------- レース一覧
def _rid_index():
    """(日付, 競馬場, レース名, 距離, 芝ダ) → race_id（cache/race_result から）"""
    idx = {}
    for p in (BASE / "cache" / "race_result").glob("*.json"):
        d = json.loads(p.read_text())
        idx[(d.get("date"), d.get("venue"), d.get("race_name"), str(d.get("distance", "")).replace("m", ""), d.get("surface"))] = p.stem
    return idx


def _splits(s, count):
    """馬番の連結文字列 s を ちょうど count 個（1〜18）に分ける全候補"""
    res = []
    def rec(i, acc):
        if len(acc) > count: return
        if i == len(s):
            if len(acc) == count: res.append(tuple(acc))
            return
        for w in (1, 2):
            if i + w > len(s): continue
            seg = s[i:i+w]
            if w == 2 and seg[0] == "0": continue
            v = int(seg)
            if 1 <= v <= 18:
                rec(i + w, acc + [v])
    rec(0, [])
    return res


PARSE_LOG = defaultdict(int)


def _payout_fixed(rid, fin_by_num):
    """着順と矛盾しない区切り方で払戻を読む（2026-12-13 監査で複勝・三連単の誤読を発見したための修正版）。
    fin_by_num: {馬番: 着順}。戻り値 {券種: [(組, 円)]}。三連複・馬連・ワイドが読めなければ None。"""
    import verify.bet_analysis2 as ba2
    p = ba2.cache_get("payouts", rid)
    if not p:
        return None
    top = {k: {h for h, f in fin_by_num.items() if f <= k} for k in (1, 2, 3)}
    rules = {  # 券種: (1組の頭数, 組が満たすべき条件, 順序つきか)
        "単勝": (1, lambda c: set(c) <= top[1], False), "複勝": (1, lambda c: set(c) <= top[3], False),
        "馬連": (2, lambda c: set(c) <= top[2], False), "ワイド": (2, lambda c: set(c) <= top[3], False),
        "3連複": (3, lambda c: set(c) <= top[3], False),
        "3連単": (3, lambda c: all(fin_by_num.get(c[i], 99) <= fin_by_num.get(c[i+1], 99) for i in range(2)) and set(c) <= top[3], True),
    }
    out = {}
    for kind, (g, ok, ordered) in rules.items():
        raw = (p.get(kind) or {}).get("raw") or []
        if len(raw) < 3 or not raw[1] or not raw[2]:
            out[kind] = None; continue
        am = ba2.parse_amounts(raw[2])
        cands = [c for c in _splits(raw[1].strip(), g * len(am))
                 if all(len(set(c[j:j+g])) == g and ok(c[j:j+g]) for j in range(0, len(c), g))]
        old = ba2.parse_horse_nums(raw[1], count=g * len(am), group=g)
        if not cands:
            PARSE_LOG[f"{kind}: 着順と合う読み方なし"] += 1
            out[kind] = None; continue
        c = cands[0]
        PARSE_LOG[f"{kind}: 旧読み取りと{'一致' if tuple(old) == c else '不一致（修正）'}"] += 1
        grp = [tuple(c[j:j+g]) for j in range(0, len(c), g)]
        out[kind] = [((x if ordered else frozenset(x)), a) for x, a in zip(grp, am)]
    if any(out.get(k) is None for k in ("3連複", "馬連", "ワイド")):
        return None
    return out


def build_races(force=False, mode="fixed"):
    """mode="legacy": 既存集計と同じ（日付＋レース名でまとめる）/ "fixed": race_id 単位（同名レースの衝突を解消）"""
    pk = CACHE / f"races_{mode}.pkl"   # このスクリプト自身が作るローカルのキャッシュのみ読む（外部由来のpickleは読まない）
    if pk.exists() and not force:
        return pickle.load(open(pk, "rb"))
    import front_ace_blend_test as FA
    import ability_blend_backtest as B
    import verify.bet_analysis2 as ba2
    df = FA.build()
    df["u"], w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    trio, uma, wide = FA.payouts()
    rid_of = {r["key"]: r["race_id"] for r in ba2.load_races()}
    H = _histories()
    audit = defaultdict(int)
    races = []
    ridx = _rid_index() if mode == "fixed" else None
    grp = df.groupby(["日付", "レース名"]) if mode == "legacy" else df.groupby("rid")
    for gk, g in grp:
        key = (g["日付"].iloc[0], g["レース名"].iloc[0])
        audit["集計単位の数"] += 1
        if mode == "legacy":
            rid = rid_of.get(key)
            if rid is None:
                audit["除外: race_id対応なし"] += 1; continue
            if key not in trio or key not in uma or key not in wide:
                audit["除外: 三連複/馬連/ワイドの払戻欠損"] += 1; continue
            ps = {"3連複": list(zip(*trio[key])), "馬連": list(zip(*uma[key])), "ワイド": list(zip(*wide[key]))}
        else:
            rid = ridx.get((g["日付"].iloc[0], g["競馬場"].iloc[0], g["レース名"].iloc[0],
                            re.sub(r"\D", "", str(g["距離"].iloc[0])), "芝" if str(g["コース"].iloc[0]).startswith("芝") else "ダ"))
            if rid is None:
                audit["除外: race_id対応なし"] += 1; continue
            fbn = {int(n): float(f) for n, f in zip(g["馬番"], g["実着順"]) if not np.isnan(float(f))}
            ps = _payout_fixed(rid, fbn)
            if ps is None:
                audit["除外: 三連複/馬連/ワイドの払戻欠損"] += 1; continue
        n3, a3 = ba2.get_payout(rid, "3連単")
        nf, af = ba2.get_payout(rid, "複勝")
        g = g.sort_values("u", ascending=False)
        P = [int(x) for x in g["馬番"]]
        if len(set(P)) != len(P):
            audit["除外: 馬番重複"] += 1; continue
        if len(P) < 8:
            audit["除外: 8頭未満"] += 1; continue
        rr = json.loads((BASE / "cache" / "race_result" / f"{rid}.json").read_text())
        frame = {int(e["horse_num"]): int(e["frame"]) for e in rr.get("entries", [])
                 if str(e.get("horse_num", "")).isdigit() and str(e.get("frame", "")).isdigit()}
        cond = rr.get("conditions", "")
        dt = g["dt"].iloc[0]
        surf = "芝" if str(g["コース"].iloc[0]).startswith("芝") else "ダ"
        dist = int(re.search(r"(\d+)", str(g["距離"].iloc[0])).group(1))
        feats = [_hist_feats(H.get(nm, []), dt, surf, dist) for nm in g["馬名"]]
        races.append(dict(
            key=key, rid=rid, dt=dt, day=str(dt.date()), month=dt.strftime("%Y-%m"), period=period(dt),
            n=len(P), cls=g["クラス"].iloc[0], grade=g["クラス"].iloc[0] == "重賞", surf=surf, dist=dist,
            venue=g["競馬場"].iloc[0], handicap="ハンデ" in cond,
            nums=P, u=g["u"].values.astype(float), fin=g["実着順"].astype(float).values,
            pop=g["市場人気"].astype(float).values, odds=g["単勝オッズ"].astype(float).values,
            v3=g["v3_c"].values.astype(float), rest=g["rest_sum"].values.astype(float), ace=g["ace"].values.astype(float),
            frame=np.array([frame.get(x, 0) for x in P]), feats=feats,
            pay_trio=ps["3連複"], pay_uma=ps["馬連"], pay_wide=ps["ワイド"],
            pay_fuku=(dict(zip(nf, af)) if af and len(nf) == len(af) else None) if mode == "legacy"
                     else ({next(iter(c)): a for c, a in ps["複勝"]} if ps.get("複勝") else None),
            pay_tri3=([(tuple(n3[3*i:3*i+3]), a) for i, a in enumerate(a3)] if a3 and len(n3) >= 3 * len(a3) else None)
                     if mode == "legacy" else ps.get("3連単"),
            pay_tan=None if mode == "legacy" else ps.get("単勝"),
        ))
        audit["採用"] += 1
    obj = dict(mode=mode, parse_log=dict(PARSE_LOG), races=races, weights={k: float(v) for k, v in w.items()}, audit=dict(audit), n_df_races=int(df.rid.nunique()))
    pickle.dump(obj, open(pk, "wb"))
    return obj


# ---------------------------------------------------------------- 範囲
def buy_cond(r):
    return 10 <= r["n"] <= 13 and not r["grade"]


def pay_of(r, kind, bets):
    """bets: 組み合わせ(frozenset / tuple)の集合 → 払戻合計（同着は全部）"""
    if kind == "trio":
        return sum(a for c, a in r["pay_trio"] if c in bets)
    if kind == "uma":
        return sum(a for c, a in r["pay_uma"] if c in bets)
    if kind == "wide":
        return sum(a for c, a in r["pay_wide"] if c in bets)
    if kind == "tan":
        return sum(r["odds"][i] * 100 for i, x in enumerate(r["nums"]) if x in bets and r["fin"][i] == 1)
    if kind == "fuku":
        return sum(r["pay_fuku"].get(x, 0) for x in bets) if r["pay_fuku"] is not None else np.nan
    raise ValueError(kind)


def trio_axis(ax, others):
    return {frozenset((ax,) + c) for c in combinations(others, 2)}


def box2(h):
    return {frozenset(c) for c in combinations(h, 2)}


# ---------------------------------------------------------------- 指標
def ledger(rows):
    """rows: [dict(day, month, dt, period, n, inv, pay)] → DataFrame（時系列順）"""
    d = pd.DataFrame(rows)
    return d.sort_values(["dt"]).reset_index(drop=True) if len(d) else d


def _streak(hit):
    b = c = 0
    for h in hit:
        c = 0 if h else c + 1
        b = max(b, c)
    return b


def metrics(d, n_total=None):
    """第11章の指標。d: ledger（購入したレースのみ）"""
    if d is None or len(d) == 0:
        return dict(R=0)
    inv, pay = d["inv"].values.astype(float), d["pay"].values.astype(float)
    net = pay - inv
    cum = np.cumsum(net)
    dd = float(np.max(np.maximum.accumulate(np.concatenate([[0], cum])) - np.concatenate([[0], cum])))
    hit = pay > 0
    def ex(k):
        if len(d) <= k: return np.nan
        idx = np.argsort(-pay)[:k]
        m = np.ones(len(d), bool); m[idx] = False
        return pay[m].sum() / inv[m].sum() * 100
    mon = d.assign(net=net).groupby("month")["net"].sum()
    hp = pay[hit]
    no12 = d["n"].values != 12
    out = dict(
        R=len(d), 対象率=len(d) / n_total * 100 if n_total else np.nan, 点数=float(inv.mean() / 100),
        投資=float(inv.sum()), 払戻=float(pay.sum()), 純利益=float(net.sum()),
        的中率=float(hit.mean() * 100), ROI=float(pay.sum() / inv.sum() * 100),
        的中時平均=float(hp.mean()) if len(hp) else np.nan, 的中時中央値=float(np.median(hp)) if len(hp) else np.nan,
        R当たり収支=float(net.mean()), 最大DD=dd, 最長連敗=_streak(hit),
        月数=int(len(mon)), 月別黒字率=float((mon > 0).mean() * 100),
        除1ROI=ex(1), 除3ROI=ex(3), 除5ROI=ex(5),
        除12頭ROI=float(pay[no12].sum() / inv[no12].sum() * 100) if no12.any() else np.nan,
        最大払戻比率=float(pay.max() / pay.sum() * 100) if pay.sum() > 0 else np.nan,
    )
    for p in ("train", "test", "live"):
        m = d["period"].values == p
        out[f"ROI_{p}"] = float(pay[m].sum() / inv[m].sum() * 100) if m.any() and inv[m].sum() else np.nan
        out[f"R_{p}"] = int(m.sum())
    return out


def bootstrap(d, base=None, B=10000, seed=0):
    """開催日単位ブロックブートストラップ。base を渡すと同じ日の組で差も出す（対応あり）"""
    rng = np.random.default_rng(seed)
    days = sorted(set(d["day"]) | (set(base["day"]) if base is not None else set()))
    ix = {x: i for i, x in enumerate(days)}
    def agg(x):
        a = np.zeros((len(days), 3))
        for dy, iv, py in zip(x["day"], x["inv"], x["pay"]):
            a[ix[dy]] += (iv, py, py > 0)
        cnt = np.zeros(len(days))
        for dy in x["day"]:
            cnt[ix[dy]] += 1
        return a, cnt
    A, cA = agg(d)
    if base is not None:
        Bb, cB = agg(base)
    rois, hits, diffs = [], [], []
    for _ in range(B):
        s = rng.integers(0, len(days), len(days))
        iv, py, ht = A[s].sum(0); c = cA[s].sum()
        r = py / iv * 100 if iv else np.nan
        rois.append(r); hits.append(ht / c * 100 if c else np.nan)
        if base is not None:
            iv2, py2, _ = Bb[s].sum(0)
            diffs.append(r - (py2 / iv2 * 100 if iv2 else np.nan))
    q = lambda v: (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5)))
    out = dict(ROI_CI=q(rois), 的中率_CI=q(hits), ROI100超割合=float(np.nanmean(np.array(rois) > 100) * 100))
    if base is not None:
        out["差_CI"] = q(diffs)
        out["差_中央値"] = float(np.nanmedian(diffs))
    return out


def fmt(v, d=0):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v:,.{d}f}"


# ---------------------------------------------------------------- 評価の共通処理
def bootstrap_fast(d, base=None, B=10000, seed=0):
    """bootstrap() のベクトル版（開催日単位）。d/base は ledger。"""
    days = sorted(set(d["day"]) | (set(base["day"]) if base is not None and len(base) else set()))
    ix = {x: i for i, x in enumerate(days)}
    def agg(x):
        a = np.zeros((len(days), 4))
        for dy, iv, py in zip(x["day"], x["inv"], x["pay"]):
            a[ix[dy]] += (iv, py, py > 0, 1)
        return a
    rng = np.random.default_rng(seed)
    S = rng.integers(0, len(days), (B, len(days)))
    A = agg(d)
    sa = np.stack([A[:, j][S].sum(1) for j in range(4)], 1)
    roi = np.where(sa[:, 0] > 0, sa[:, 1] / np.maximum(sa[:, 0], 1) * 100, np.nan)
    hit = np.where(sa[:, 3] > 0, sa[:, 2] / np.maximum(sa[:, 3], 1) * 100, np.nan)
    q = lambda v: (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5)))
    out = dict(ROI_CI=q(roi), 的中率_CI=q(hit), ROI100超割合=float(np.nanmean(roi > 100) * 100))
    if base is not None and len(base):
        Bb = agg(base)
        sb = np.stack([Bb[:, j][S].sum(1) for j in range(2)], 1)
        rb = np.where(sb[:, 0] > 0, sb[:, 1] / np.maximum(sb[:, 0], 1) * 100, np.nan)
        out["差_CI"] = q(roi - rb); out["差_中央値"] = float(np.nanmedian(roi - rb))
    return out


def run_strategy(races, fn, scope=buy_cond):
    """fn(r) -> [(kind, combos, 1点の金額)] または []（見送り）。scope 外のレースは対象外。"""
    rows, n_total = [], 0
    for r in races:
        if not scope(r):
            continue
        n_total += 1
        bets = fn(r)
        if not bets:
            continue
        inv = pay = 0.0
        for kind, combos, unit in bets:
            inv += len(combos) * unit
            pay += (pay_of(r, kind, combos) or 0) * unit / 100
        rows.append(dict(day=r["day"], month=r["month"], dt=r["dt"], period=r["period"], n=r["n"], surf=r["surf"],
                         cls=r["cls"], rid=r["rid"], inv=inv, pay=pay))
    return ledger(rows), n_total


def summarize(name, d, n_total, base=None, B=10000, group=""):
    m = metrics(d, n_total)
    if m.get("R", 0) >= 10:
        m.update(bootstrap_fast(d, base, B=B))
    return dict(案=name, 区分=group, **m)


def save_rows(rows, fname):
    df = pd.DataFrame(rows)
    df.to_csv(OUT / fname, index=False, encoding="utf-8-sig")
    return df


def md_table(rows, cols=("案", "R", "点数", "的中率", "ROI", "ROI_train", "ROI_test", "除3ROI", "最長連敗", "最大DD", "R当たり収支", "差_CI")):
    def cell(k, v):
        if isinstance(v, tuple):
            return f"{v[0]:+.0f}〜{v[1]:+.0f}" if k == "差_CI" else f"{v[0]:.0f}〜{v[1]:.0f}"
        if isinstance(v, float):
            if np.isnan(v): return "—"
            if k in ("的中率",): return f"{v:.1f}%"
            if k.startswith("ROI") or k.endswith("ROI"): return f"{v:.0f}%"
            if k in ("最大DD", "R当たり収支", "純利益"): return f"{v:,.0f}"
            return f"{v:.1f}"
        return str(v)
    names = {"ROI_train": "学習", "ROI_test": "テスト", "除3ROI": "除3", "R当たり収支": "1R収支", "差_CI": "現行比ROI差95%区間"}
    h = "| " + " | ".join(names.get(c, c) for c in cols) + " |\n|" + "---|" * len(cols) + "\n"
    for r in rows:
        h += "| " + " | ".join(cell(c, r.get(c, "")) for c in cols) + " |\n"
    return h


def fav_index(r):
    w = np.where(r["pop"] == 1)[0]
    return int(w[0]) if len(w) == 1 else None


def G0_trio(r):
    P = r["nums"]; return [("trio", trio_axis(P[0], P[1:5]), 100)]


def G0_uma(r):
    return [("uma", box2(r["nums"][:5]), 100)]


def G0(r):
    return G0_trio(r) + G0_uma(r)
