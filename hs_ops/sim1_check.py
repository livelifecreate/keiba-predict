"""SIM1 の動作確認（本番の Python・外部アクセスなし）。

  python3 hs_ops/sim1_check.py              研究時の予測（第13次 ckpt）と、本番の計算経路（過去走の読み込み→特徴→予測）の一致を確認
  python3 hs_ops/sim1_check.py --n 60       対象レース数（既定 40・2026-11〜12-13 の評価期間から）
  python3 hs_ops/sim1_check.py --date D     固定済みの SIM1 の記録（results/D/sim1/）を H7・SPL の記録（results/D/hs/）と照合（§16 の確認項目）
読み込む pickle はこのシステム自身が作ったチェックポイント。結果は表示だけ（どこにも書かない）。"""
import argparse, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent; NG = BASE / "research" / "next_gen"
sys.path.insert(0, str(HERE))
import sim1_core as C   # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=40); ap.add_argument("--date"); a = ap.parse_args()
    if a.date: sys.exit(check_day(a.date))
    S = pd.read_pickle(NG / "v13" / "ckpt" / "p3_scen.pkl")
    U = pd.read_pickle(NG / "v13" / "ckpt" / "p3_upset.pkl")
    S = S[(S.dt >= "2026-11-01") & S["s:BL50"].notna()]
    S = S[S.groupby("rid").hid.transform("size") == S.n_run]
    rids = sorted(S.rid.unique())[-a.n:]
    R = pd.read_pickle(NG / "v6" / "ckpt" / "runs.pkl"); R["rid"] = R.rid.astype(str)
    M = C.load_models(); res = []
    for rid in rids:
        x = S[S.rid == rid]
        E = x[["rid", "dt", "venue", "surf", "dist", "cls", "track", "n_run", "num", "frame", "horse", "hid", "jockey"]].copy()
        E["ax:H7"] = x["z:BL50"].values; E["p1:SPL"] = x.p1.values
        T, Rr, Uu, H = C.build(E, M, R[R.dt < x.dt.iloc[0]])
        j = T.merge(x[["num", "p_cf_C", "p_c4_C", "p_l3_C", "goal_SC", "sc_goal_1", "sc_goal_3", "pS3_1", "分類"]], on="num", suffixes=("", "_研究"))
        r = dict(rid=rid, 頭数=len(x))
        for c in ("p_cf_C", "p_c4_C", "p_l3_C", "goal_SC", "sc_goal_1", "sc_goal_3", "pS3_1"):
            r[c] = float(np.abs(j[c] - j[c + "_研究"]).max())
        r["分類の不一致"] = int((j.分類 != j.分類_研究).sum())
        if rid in U.index: r["U2"] = abs(float(Uu.loc[rid, "U2"]) - float(U.loc[rid, "p_up"]))
        res.append(r)
    D = pd.DataFrame(res)
    print(D.round(6).to_string(index=False))
    ok = (D[["p_cf_C", "p_c4_C", "p_l3_C", "goal_SC"]].max(1) < 1e-6)
    print(f"\n完全一致 {ok.sum()}/{len(D)}R。一致しないレースは、研究用の過去走表（hist.pkl・12/2x 作成）以降に通算成績のファイルが取り直されたため"
          "（過去の記録の書き換え・追加）。差の大きさは上の表のとおり。")


def check_day(d, sd=None):
    """固定済みの記録の確認。問題があれば一覧を出して終了コード 2"""
    import hashlib, json, math
    sd = Path(sd) if sd else BASE / "results" / d / "sim1"; hd = BASE / "results" / d / "hs"
    D = json.loads((sd / "races.json").read_text(encoding="utf-8")); bad, n_ok = [], 0
    def ck(cond, msg):
        nonlocal n_ok
        if cond: n_ok += 1
        else: bad.append(msg)
    for line in (sd / "sha256.txt").read_text().splitlines():
        h, fn = line.split("  "); ck(hashlib.sha256((sd / fn).read_bytes()).hexdigest() == h, f"{fn} が固定後に変わっている")
    hs = json.loads((hd / "races.json").read_text(encoding="utf-8")) if (hd / "races.json").exists() else None
    HR = {r["race_id"]: r for r in hs["races"]} if hs else {}
    HH = pd.read_csv(hd / "horses.csv", dtype={"rid": str}) if (hd / "horses.csv").exists() else None
    S1 = pd.read_csv(sd / "horses.csv", dtype={"rid": str}) if (sd / "horses.csv").exists() else None
    import re as _re
    mdate = [x for x in D["meta"]["記録"] if "最終日" in x]
    ck(bool(mdate) and _re.search(r"\d{4}-\d{2}-\d{2}", mdate[0]).group(0) < d, "レース結果の最終日が予想日より前でない（先読みの疑い）")
    for r in D["races"]:
        rid = r["race_id"]; h = HR.get(rid)
        if r["状態"] != "ok":
            ck(r["評価"] in ("判定保留", "B"), f"{rid} 計算失敗なのに評価 {r['評価']}"); continue
        n = r["頭数"]; H = r["horses"]
        if h:
            ck([x["馬番"] for x in sorted(H, key=lambda x: x["H7順位"])] == [int(x) for x in h["H7順"]], f"{rid} H7 の順位が HS と違う")
            ck([t["組"] for t in r["買い目"]] == [t["組"] for t in h["買い目"]], f"{rid} 買い目が HS と違う")
            ck(r["H7軸"] == h["H7軸"] and r.get("SPL勝率1位") == h["SPL勝率1位"] and r.get("HS_A") == h["HS_A"], f"{rid} 軸・SPL1位・HS-A が HS と違う")
        if HH is not None:
            g = HH[HH.rid == rid].set_index("num")
            for x in H:
                if x["馬番"] not in g.index: bad.append(f"{rid} {x['馬番']}番が HS に無い"); continue
                y = g.loc[x["馬番"]]
                ck(y.horse == x["馬名"], f"{rid} {x['馬番']}番の馬名が違う")
                ck(abs(y["p1:SPL"] - x["勝率"]) < 1e-3 and abs(y["pt3:SPL"] - x["三着内率"]) < 1e-3, f"{rid} {x['馬番']}番 SPL の確率が HS と違う")
            ck(len(g) == n, f"{rid} 頭数が HS と違う")
        for k in ("H7順位", "SIM1順位", "スロー順位", "平均順位", "ハイ順位", "予想4角", "予想上がり順位"):
            ck(sorted(x[k] for x in H) == list(range(1, n + 1)), f"{rid} {k} に重複・欠け")
        l4, ll = math.ceil(0.4 * n), math.ceil(0.25 * n)
        for x in H:
            q = "不明" if x["欠け"] else ("○" if (x["予想4角"] <= l4 and x["予想上がり順位"] <= ll) else "×")
            ck(q == x["Q2"], f"{rid} {x['馬番']}番 Q2 が定義と違う")
            p = [x["勝率"], x["連対率"], x["三着内率"]]
            if None not in (p[0], p[2]):
                ck(all(0 <= v <= 1 for v in p if v is not None), f"{rid} {x['馬番']}番 確率が範囲外")
                ck(p[1] is None or p[0] <= p[1] + 1e-9 <= p[2] + 2e-9, f"{rid} {x['馬番']}番 勝率≦連対率≦3着内率 が不成立")
        s1 = sum(x["勝率"] or 0 for x in H); ck(abs(s1 - 1) < 0.02, f"{rid} 勝率の合計 {s1:.3f}")
        pc = r["ペース"]; ck(abs(pc["スロー"] + pc["平均"] + pc["ハイ"] - 100) < 0.5, f"{rid} ペース確率の合計")
        tk = [t["組"] for t in r["買い目"]]; ck(len(tk) == 6 and len(set(tk)) == 6, f"{rid} 買い目が6点・重複なしでない")
        ax = next(x for x in H if x["馬番"] == r["H7軸"])
        ck(not (r["評価"] == "S" and (ax["欠け"] or ax["Q2"] != "○")), f"{rid} データ不足なのに S")
        ck(r["評価"] == ("B" if not r["HS_A"] else "判定保留" if ax["Q2"] == "不明" else "S" if ax["Q2"] == "○" else "A") or r["評価"] == "対象外", f"{rid} 評価が規則と違う")
        if S1 is not None:
            g1 = S1[S1.rid == rid]
            for k in ("r1", "r2", "r3", "rSC"): ck(g1[k].is_unique, f"{rid} {k} に重複")
    print(f"{d}: 確認 {n_ok}件 合格・{len(bad)}件 不合格（{len(D['races'])}R）")
    for b in bad[:40]: print("  ✗", b)
    return 2 if bad else 0


if __name__ == "__main__":
    main()
