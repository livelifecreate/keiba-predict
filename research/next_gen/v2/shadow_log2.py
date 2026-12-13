"""
並行記録 第2版（本番の予想・買い目・公開・購入は一切変更しない。本番の予想CSVを読むだけ）
  記録:  python3 research/next_gen/v2/shadow_log2.py --date 2026-12-20         → research/next_gen/v2/shadow/{日付}.csv
  採点:  python3 research/next_gen/v2/shadow_log2.py --date 2026-12-20 --score  （結果記録の後）
  集計:  python3 research/next_gen/v2/shadow_log2.py --summary

記録する案（買い条件のレースだけでなく全レースを記録し、買い条件かどうかを列に持つ）:
  G0 三連複1軸6点（入替なし） / 本番 三連複1軸6点（朝の1番人気で入替） / H（芝=三連複6点・ダ=単勝1位） / I（軸信頼度が低いとき上位3頭で軸変更）
  K（S5が閾値以上のときだけ三連複6点） / H+I / H+K
  あわせて 案Iの軸信頼度（と S〜D 区分）・案Mの相手信頼度・案Nの6点的中確率（N1/N2/N3）を記録する。

凍結のルール:
  - 記録には 記録日時・モデル版・入力CSVのハッシュ を付ける。
  - 同じ日付の記録ファイルが既にあれば上書きしない（--force でも採点済みのファイルは上書きしない）。
  - 結果の記録（odds_snapshots の result）が既にあるレースは記録しない（結果を見た後の記録にならないように）。
  - 採点は払戻の列を足すだけで、買い目と予測の列は変えない。

本番への組み込み方（今は組み込まない）: tools/run_weekend_job.sh の predict の最後（bet_odds.py の後・push の前）に
  python3 research/next_gen/v2/shadow_log2.py --date "$D" || true
を1行足し、results 側で
  python3 research/next_gen/v2/shadow_log2.py --date "$D" --score || true
を足す。失敗しても本番の処理は止めない（|| true）。記録ファイルは research/next_gen/v2/shadow/ に入り git 管理。
"""
import argparse, csv, glob, hashlib, json, re, sys
from datetime import datetime
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import core as K          # noqa: E402
import common as C        # noqa: E402

BASE = C.BASE
OUT = HERE / "shadow"
S5_TH = 0.634
MODEL_KEY = "test_2025-07-01"
VERSION = "next_gen_v2 / 案I・M・N3 は 2025-06以前で推定（models.json " + MODEL_KEY + "）/ 案Gは本番CSVの総合点"


def load_models():
    M = json.loads((K.OUT / "models.json").read_text())[MODEL_KEY]
    thr = json.loads((K.OUT / "ch7_thr.json").read_text())["I_thr"]
    return K.Logit.from_json(M["I"]), K.Logit.from_json(M["M"]), K.Logit.from_json(M["N3"]), M["gamma"], thr


def read_csv(f):
    rows = list(csv.reader(open(f, encoding="utf-8-sig")))
    ix = {c: i for i, c in enumerate(rows[0])}
    hs = [r for r in rows[1:] if r and r[0].isdigit()]
    info = next((x for x in rows if x and x[0] == "■レース情報"), [])
    sign = next((x for x in rows if x and x[0] == "■買いサイン"), [])
    H = [(int(r[ix["馬番"]]), r[ix["馬名"]], (float(r[ix["総合点"]]) - 50) / 10 if r[ix["総合点"]] else np.nan) for r in hs]
    H.sort(key=lambda x: -x[2] if not np.isnan(x[2]) else 99)
    course = info[1] if len(info) > 1 else ""
    m = re.search(r"(\d+)", course)
    return dict(P=[h[0] for h in H], names=[h[1] for h in H], u=np.array([h[2] for h in H]), rid=info[2] if len(info) > 2 else "",
                surf="芝" if course.startswith("芝") else "ダ", dist=int(m.group(1)) if m else 1600,
                buy=len(sign) > 1 and "見送り" not in sign[1], sign=sign[1] if len(sign) > 1 else "")


def morning_fav(rid):
    for s in sorted((BASE / "cache/odds_snapshots" / rid).glob("*.json")):
        d = json.loads(s.read_text())
        if d.get("status") != "middle": continue
        w = {}
        for h, v in d["odds"].get("1", {}).items():
            try:
                if float(v[0]) > 0: w[int(h)] = float(v[0])
            except (TypeError, ValueError, IndexError): pass
        if w:
            m = min(w.values()); f = [h for h, o in w.items() if o == m]
            return f[0] if len(f) == 1 else None
    return None


def has_result(rid):
    return any(json.loads(s.read_text()).get("status") == "result" for s in (BASE / "cache/odds_snapshots" / rid).glob("*.json"))


def trio_s(a, rel):
    return ["-".join(map(str, sorted((a, x, y)))) for x, y in combinations(rel, 2)]


def predict_race(x, dt, hist, models):
    mI, mM, mN, g, thr = models
    n = len(x["P"])
    r = dict(rid=x["rid"], n=n, surf=x["surf"], fin=np.zeros(n),
             feats=[C._hist_feats(hist.get(nm, []), dt, x["surf"], x["dist"]) for nm in x["names"]])
    Hd = pd.DataFrame(K.horse_rows(r, x["u"]))
    pI = mI.predict(Hd)
    f = K.race_feats(r, x["u"], pI)
    pM = float(mM.predict(pd.DataFrame([f]))[0])
    pN1 = float(pI[0] * pM)
    f.update(lg_pI=np.log(pI[0] / (1 - pI[0])), lg_pM=np.log(pM / (1 - pM)))
    pN3 = float(mN.predict(pd.DataFrame([f]))[0])
    pN2 = float(K.n2_prob(x["u"], g, K.SIX))
    known = int(sum(1 for nm in x["names"] if nm in hist))
    return pI, pM, pN1, pN2, pN3, known


def record(date, force=False):
    OUT.mkdir(exist_ok=True)
    out = OUT / f"{date}.csv"
    if out.exists():
        d0 = pd.read_csv(out)
        if "払戻" in d0.columns:
            print(f"中止: {out} は採点済みのため上書きしない"); return
        if not force:
            print(f"中止: {out} は既に記録済み（凍結）。上書きするなら --force（採点前のみ可）"); return
    models = load_models()
    hist = C._histories()
    dt = pd.Timestamp(date)
    rows, skipped = [], []
    files = sorted(glob.glob(str(BASE / "results" / date / "*" / "score_*.csv")))
    digest = hashlib.sha256(b"".join(Path(f).read_bytes() for f in files)).hexdigest()[:16]
    now = datetime.now().isoformat(timespec="seconds")
    for f in files:
        mm = re.search(r"_(\d+)R_", f)
        if not mm: continue
        x = read_csv(f)
        if len(x["P"]) < 8 or np.isnan(x["u"][:6]).any(): continue
        if has_result(x["rid"]):
            skipped.append(x["rid"]); continue
        pI, pM, pN1, pN2, pN3, known = predict_race(x, dt, hist, models)
        P, u = x["P"], x["u"]
        fav = morning_fav(x["rid"])
        rel = P[1:5]
        prod_rel = rel if (fav is None or fav in P[:5]) else P[1:4] + [fav]
        pr = np.exp(u - u.max()); pr /= pr.sum(); s5 = float(np.sort(pr)[::-1][:5].sum())
        k = 0 if pI[0] >= models[4] else int(np.argmax(pI[:3]))
        relI = [h for j, h in enumerate(P[:5]) if j != k]
        trio0 = ("三連複", trio_s(P[0], rel)); trioI = ("三連複", trio_s(P[k], relI)); tan = ("単勝", [str(P[0])]); skip = ("見送り", [])
        turf = x["surf"] == "芝"
        V = {"G0 三連複1軸6点（入替なし）": trio0, "本番 三連複1軸6点（朝の1番人気で入替）": ("三連複", trio_s(P[0], prod_rel)),
             "H 芝=三連複6点/ダ=単勝1位": trio0 if turf else tan, "I 軸信頼度が低いとき軸変更": trioI,
             "K S5≧閾値のときだけ三連複6点": trio0 if s5 >= S5_TH else skip,
             "H+I": trioI if turf else tan, "H+K": (trio0 if turf else tan) if s5 >= S5_TH else skip}
        for name, (kind, combos) in V.items():
            rows.append(dict(日付=date, 場=Path(f).parts[-2], R=int(mm.group(1)), race_id=x["rid"], 芝ダ=x["surf"], 頭数=len(P),
                             買い条件=x["buy"], 買いサイン=x["sign"], 案G1位=P[0], 案G上位5頭=" ".join(map(str, P[:5])), 朝の1番人気=fav,
                             軸信頼度=round(float(pI[0]), 4), 軸信頼度の区分=K.binI(float(pI[0])), I軸=P[k], 相手信頼度=round(pM, 4),
                             的中確率N1=round(pN1, 4), 的中確率N2=round(pN2, 4), 的中確率N3=round(pN3, 4), S5=round(s5, 3), 過去走あり=f"{known}/{len(P)}",
                             案=name, 券種=kind, 買い目=" ".join(combos), 点数=len(combos), 記録日時=now, モデル版=VERSION, 入力ハッシュ=digest))
    if skipped:
        print(f"結果が既にあるため記録しないレース: {len(skipped)}R")
    if not rows:
        print("記録できるレースなし"); return
    pd.DataFrame(rows).to_csv(out, index=False, encoding="utf-8-sig")
    print(f"記録: {out}（{len(rows)}行・{len(set(r['race_id'] for r in rows))}R・うち買い条件 {len(set(r['race_id'] for r in rows if r['買い条件']))}R）")


def score(date):
    f = OUT / f"{date}.csv"
    if not f.exists():
        print("記録なし"); return
    d = pd.read_csv(f, dtype={"race_id": str, "買い目": str})
    if "払戻" in d.columns and d["払戻"].notna().all():
        print("採点済み"); return
    pays = []
    for _, r in d.iterrows():
        snap = [json.loads(x.read_text()) for x in sorted((BASE / "cache/odds_snapshots" / r["race_id"]).glob("*.json"))]
        res = next((s for s in reversed(snap) if s.get("status") == "result"), None)
        rr = BASE / "cache/race_result" / f"{r['race_id']}.json"
        if not rr.exists() or not res:
            pays.append(np.nan); continue
        ents = json.loads(rr.read_text())["entries"]
        top = sorted([(e["rank"], int(e["horse_num"])) for e in ents if isinstance(e.get("rank"), int) and 1 <= e["rank"] <= 3])
        if len(top) != 3:
            pays.append(np.nan); continue          # 同着などは手で確認する
        t = [h for _, h in top]
        pay = 0.0
        if r["券種"] == "三連複" and "-".join(map(str, sorted(t))) in str(r["買い目"]).split():
            v = res["odds"].get("7", {}).get("".join(f"{x:02d}" for x in sorted(t)))
            pay = float(str(v[0]).replace(",", "")) * 100 if v else np.nan
        elif r["券種"] == "単勝" and str(t[0]) == str(r["買い目"]):
            v = res["odds"].get("1", {}).get(f"{t[0]:02d}")
            pay = float(v[0]) * 100 if v else np.nan
        pays.append(pay)
    d["投資"] = d["点数"] * 100; d["払戻"] = pays; d["採点日時"] = datetime.now().isoformat(timespec="seconds")
    d.to_csv(f, index=False, encoding="utf-8-sig")
    print(d[d.買い条件].groupby("案")[["投資", "払戻"]].sum())


def summary():
    fs = sorted(OUT.glob("*.csv"))
    if not fs: print("記録なし"); return
    d = pd.concat([pd.read_csv(f) for f in fs])
    d = d[d["払戻"].notna()] if "払戻" in d else d.iloc[0:0]
    for lab, x in (("買い条件", d[d.買い条件]), ("全レース", d)):
        g = x.groupby("案").agg(R=("race_id", "nunique"), 投資=("投資", "sum"), 払戻=("払戻", "sum"), 的中=("払戻", lambda v: (v > 0).sum()))
        g["的中率"] = g.的中 / g.R * 100; g["ROI"] = g.払戻 / g.投資.where(g.投資 > 0) * 100
        print(f"■ {lab}\n{g.round(1)}")


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--date"); a.add_argument("--score", action="store_true")
    a.add_argument("--summary", action="store_true"); a.add_argument("--force", action="store_true")
    x = a.parse_args()
    if x.summary: summary()
    elif x.score: score(x.date)
    else: record(x.date, x.force)
