"""第18次: SIM2 の固定記録の採点と集計（研究用。正式な収支 results/hs_summary.json とは別のファイル）。
  python3 hs_ops/sim2_score.py --date 2026-12-27   → results/{日付}/sim2/照合_買い目.csv・照合_馬.csv
  python3 hs_ops/sim2_score.py --summary           → results/sim2_summary.json
結果ページは hs_score.py と同じ保存（cache/hs_results/{日付}/{race_id}.html）を使う（無ければ1レース1回だけ読む）。
採点のきまりは hs_score と同じ: 1点100円・三連複・同着は全組・取消/除外を含む点は返還（投資と払戻の両方に含める）・競走中止は外れ。
固定ファイルの sha256 が変わっていたら採点しない。研究用の買い目 P0〜P3 は購入していない仮想の比較。
"""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(HERE)]
import hs_score as HSS  # noqa: E402
import sim2_status as ST  # noqa: E402

ALERTS = ("伏兵", "危険な人気馬", "見落とし注意")


def score(d, sd=None):
    sd = Path(sd) if sd else BASE / "results" / d / "sim2"
    for line in (sd / "sha256.txt").read_text().splitlines():
        h, fn = line.split("  ")
        if hashlib.sha256((sd / fn).read_bytes()).hexdigest() != h: print(f"⚠ {fn} が固定後に変わっているため採点しない"); return 1
    J = json.loads((sd / "races.json").read_text(encoding="utf-8")); meta = J["meta"]
    tix, hs = [], []
    for r in J["races"]:
        if r.get("状態") != "ok": continue
        try: res = HSS.result(d, r["race_id"])
        except Exception as e: print(r["race_id"], "結果の取得に失敗", e); res = None
        if res is None: continue
        fin, trio = res
        cl = ST.classify(meta, r, d)           # 第18.5次: 固定記録の値ではなく、いまの規則と管理ファイルで判定し直す
        if r.get("集計の区分") and r["集計の区分"].get("区分") != cl["区分"]: print(f"  ⚠ {r['race_id']}: 予想時の区分 {r['集計の区分']['区分']} と照合時 {cl['区分']} が違う（照合時を使う）")
        tag = dict(区分=cl["区分"], 集計対象=cl["集計対象"], 除外理由=cl["除外理由"])
        top3 = {h for h, k in fin.items() if isinstance(k, int) and k <= 3}
        p0 = None
        for p, t in r["研究用の買い目"].items():
            inv = pay = ref = 0; hit = False
            for c in t["組"]:
                cs = frozenset(int(x) for x in c.split("-")); inv += 100
                if any(isinstance(fin.get(h), str) and fin.get(h) in ("取消", "除外") for h in cs): pay += 100; ref += 1
                elif cs in trio: pay += trio[cs]; hit = True
            row = dict(日付=d, race_id=r["race_id"], 発走=r["発走"], 重賞=r["重賞"], 頭数=r["頭数"], 購入条件=r.get("購入条件"), 方式=p, 入替=bool(t["入替"]),
                       入替の内容=(f"{t['入替']['外す']}→{t['入替']['入れる']}（{t['入替']['理由']}）" if t["入替"] else ""), 投資=inv, 払戻=pay, 的中=hit,
                       返還点数=ref, トリガミ=hit and pay < inv, 高配当=hit and pay >= 10000, テスト=bool(meta.get("テスト")), **tag)
            if p == "P0": p0 = row
            row["救済"] = bool(p != "P0" and hit and p0 and not p0["的中"]); row["喪失"] = bool(p != "P0" and not hit and p0 and p0["的中"])
            tix.append(row)
        for h in r["horses"]:
            k = fin.get(h["馬番"])
            o = dict(日付=d, race_id=r["race_id"], 重賞=r["重賞"], 頭数=r["頭数"], 馬番=h["馬番"], 馬名=h["馬名"], 人気=h.get("人気"), 着順=k,
                     三着内=h["馬番"] in top3, H7順位=h["H7順位"], V0順位=h.get("V0順位"), V3順位=h["V3順位"], M5順位=h["M5順位"], M6順位=h["M6順位"],
                     T1順位=h.get("T1順位"), U1順位=h.get("U1順位"), SPL勝率順位=h.get("SPL勝率順位"), 消去=h.get("消去") or "",
                     V3最悪=h.get("V3最悪"), テスト=bool(meta.get("テスト")), **tag)
            for a in ALERTS: o[a] = "／".join(h.get(a) or [])
            hs.append(o)
    if tix: pd.DataFrame(tix).to_csv(sd / "照合_買い目.csv", index=False, encoding="utf-8-sig")
    if hs: pd.DataFrame(hs).to_csv(sd / "照合_馬.csv", index=False, encoding="utf-8-sig")
    n_in = len({t["race_id"] for t in tix if t["集計対象"]})
    print(f"{d}: SIM2 照合 {len({t['race_id'] for t in tix})}R（うち研究用の実戦集計に入る {n_in}R）")
    return 0


def tstats(t):
    t = t.sort_values(["日付", "発走", "race_id"]); inv, pay = int(t.投資.sum()), int(t.払戻.sum()); n = len(t); hits = int(t.的中.sum())
    run = mx = 0
    for h in t.的中: run = 0 if h else run + 1; mx = max(mx, run)
    def ex(k):
        s = t.sort_values("払戻", ascending=False).iloc[k:]
        return f"{s.払戻.sum() / s.投資.sum() * 100:.1f}%" if len(t) > k and s.投資.sum() else "—"
    return dict(R=n, 的中R=hits, 的中率=f"{hits / n * 100:.1f}%" if n else "—", 回収率=f"{pay / inv * 100:.1f}%" if inv else "—", 収支=f"{pay - inv:+,}円",
                トリガミ率=f"{int(t.トリガミ.sum()) / hits * 100:.0f}%" if hits else "—", 入替回数=int(t.入替.sum()), 救済=int(t.救済.sum()), 喪失=int(t.喪失.sum()),
                純増=int(t.救済.sum() - t.喪失.sum()), 高配当的中=int(t.高配当.sum()), 上位1件除外=ex(1), 上位3件除外=ex(3), 最大連敗=mx)


def keep(X, out, nm):
    """研究用の実戦集計に入れる行だけ残す。集計対象の列が無い（第18.5次より前の）照合ファイルは入れない。管理ファイルの除外は集計のたびに当て直す"""
    X = X.copy(); X["race_id"] = X.race_id.astype(str)
    ok = X["集計対象"].astype(str).str.lower().isin(["true", "1"]) if "集計対象" in X else pd.Series(False, index=X.index)
    reg = X.apply(lambda r: ST.excluded(str(r.日付), r.race_id) is not None, axis=1)
    ok = ok & ~reg & ~X.テスト.astype(str).str.lower().isin(["true", "1"])
    ex = X[~ok]
    out.setdefault("集計から外した記録", {})[nm] = dict(日数=int(ex.日付.nunique()), レース数=int(ex.race_id.nunique()), 行数=len(ex),
        内訳={f"{d}": sorted(set(ex[ex.日付 == d].get("区分", pd.Series(["不明"])).fillna("不明").astype(str))) for d in sorted(ex.日付.unique())})
    return X[ok]


def summary():
    T = [pd.read_csv(f, dtype={"race_id": str}) for f in sorted((BASE / "results").glob("*/sim2/照合_買い目.csv"))]
    H = [pd.read_csv(f, dtype={"race_id": str}) for f in sorted((BASE / "results").glob("*/sim2/照合_馬.csv"))]
    out = dict(注="研究用の比較（購入していない仮想の6点・均等金額）。正式な収支は results/hs_summary.json。テストの日（発走後の作成など）は入れない。30R 未満は参考。")
    if T:
        T = keep(pd.concat(T), out, "買い目")
        out["期間"] = f"{T.日付.min()}〜{T.日付.max()}" if len(T) else "記録なし"
        out["買い目"] = {}
        for p in ("P0", "P1", "P2", "P3"):
            t = T[T.方式 == p]
            if not len(t): continue
            g = dict(全レース=tstats(t), 重賞=tstats(t[t.重賞.astype(bool)]) if t.重賞.astype(bool).any() else None,
                     非重賞=tstats(t[~t.重賞.astype(bool)]) if (~t.重賞.astype(bool)).any() else None)
            for nm, lo, hi in (("〜9頭", 0, 9), ("10〜13頭", 10, 13), ("14〜15頭", 14, 15), ("16〜18頭", 16, 18)):
                s = t[t.頭数.between(lo, hi)]
                if len(s): g[nm] = tstats(s)
            out["買い目"][p] = g
    if H:
        H = keep(pd.concat(H), out, "馬")
        rows = {}
        for a in ALERTS:
            s = H[H[a].fillna("").astype(str) != ""]
            rows[a] = dict(該当頭数=len(s), 三着内=int(s.三着内.sum()), 三着内率=f"{s.三着内.mean() * 100:.1f}%" if len(s) else "—",
                           勝ち=int((pd.to_numeric(s.着順, errors="coerce") == 1).sum()))
        out["注目の条件"] = rows
        # 14章: 既存の消去判定（変更しない）と、V3・M5・M6 で下位だった馬の3着内率の比較（研究用）
        el = {}
        for k in ("A：", "B：", "展開注意", "上がり注意", "判断保留"):
            s = H[H.消去.fillna("").astype(str).str.contains(k)]
            el[k.rstrip("：")] = dict(頭数=len(s), 三着内=int(s.三着内.sum()), 三着内率=f"{s.三着内.mean() * 100:.1f}%" if len(s) else "—")
        for m in ("V3", "M5", "M6"):
            r = pd.to_numeric(H[f"{m}順位"], errors="coerce"); s = H[r > (H.頭数 * 0.75).apply(np.ceil)]
            el[f"{m} 下位25%"] = dict(頭数=len(s), 三着内=int(s.三着内.sum()), 三着内率=f"{s.三着内.mean() * 100:.1f}%" if len(s) else "—")
        out["消去の比較"] = el
        mods = {}
        for m in ("H7", "V0", "V3", "M5", "M6", "T1", "U1"):
            c = f"{m}順位"; s = H[pd.to_numeric(H[c], errors="coerce").notna()]
            if not len(s): continue
            top = s[s[c] == 1]; t5 = s[s[c] <= 5]
            mods[m] = dict(R=int(s.race_id.nunique()), 一位の三着内率=f"{top.三着内.mean() * 100:.1f}%" if len(top) else "—",
                           上位5頭の三着内馬の捕捉=f"{t5.三着内.sum() / max(s.三着内.sum(), 1) * 100:.1f}%")
        out["モデル別"] = mods
    (BASE / "results" / "sim2_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:3000])
    return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date"); ap.add_argument("--summary", action="store_true"); ap.add_argument("--dir", help="動作確認用: 固定記録の場所")
    a = ap.parse_args()
    rc = score(a.date, a.dir) if a.date else 0
    if a.summary or (a.date and not a.dir): summary()
    return rc


if __name__ == "__main__":
    sys.exit(main())
