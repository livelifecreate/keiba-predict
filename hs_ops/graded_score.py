"""重賞専用・検証運用の結果照合と集計（予想時点で固定した graded_tickets.csv を採点する）。

  python3 hs_ops/graded_score.py --date 2026-12-27     → results/{日付}/hs/graded_score.csv と results/graded_summary.json
  python3 hs_ops/graded_score.py --summary             集計だけ作り直す

採点のきまり: 払戻は netkeiba 結果ページの公式払戻（hs_score.result と同じ保存先 cache/hs_results）。同着・複数的中は合計。
取消・除外の馬を含む点は返還（購入額を投資に、返還金を払戻に含める）。競走中止は外れ。固定ファイルの sha256 が変わっていたら採点しない。
高配当 = そのレースの払戻が総投資の 5・10・20 倍以上（固定）。通常時の損失 = 高配当（5倍以上）にならなかったレースの収支合計。
表示テストの日（meta.テスト）と発走後に作った記録は集計に入れない。"""
import argparse, hashlib, json, sys, traceback
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(HERE), str(BASE / "research" / "next_gen" / "v116"), str(BASE)]
import graded as GR   # noqa: E402


def pays(d, rid):
    """→ (着順, {券種: {組: 100円あたり払戻}})。未確定なら None"""
    import hs_score as HSS, score116
    if HSS.result(d, rid) is None: return None
    fin, pay = score116.parse(BASE / "cache" / "hs_results" / d / f"{rid}.html")
    return fin, {k: {frozenset(c): y for c, y in v} for k, v in pay.items()}


def score(d, hd=None):
    hd = Path(hd) if hd else BASE / "results" / d / "hs"
    if not (hd / "graded_tickets.csv").exists(): print(f"{d}: 重賞専用の記録なし"); return 0
    for line in (hd / "sha256.txt").read_text().splitlines():
        h, fn = line.split("  ")
        if hashlib.sha256((hd / fn).read_bytes()).hexdigest() != h: print(f"⚠ {fn} が固定後に変わっているため採点しない"); return 1
    T = pd.read_csv(hd / "graded_tickets.csv", dtype={"race_id": str})
    rows = []
    for rid, g in T.groupby("race_id", sort=False):
        try: res = pays(d, rid)
        except Exception as ex: print(rid, "結果の取得に失敗", ex); res = None
        if res is None: continue
        fin, P = res
        for m, x in g.groupby("方式"):
            inv = pay = ref = 0; nhit = 0
            for t in x.itertuples():
                c = frozenset(int(v) for v in t.組.split("-")); inv += t.金額
                if any(isinstance(fin.get(h), str) and fin.get(h) in ("取消", "除外") for h in c): pay += t.金額; ref += 1
                elif c in P.get(t.券種, {}): pay += P[t.券種][c] * t.金額 / 100; nhit += 1
            rows.append(dict(日付=d, race_id=rid, 発走=x.発走.iloc[0], 出走予定頭数=int(x.出走予定頭数.iloc[0]), 方式=m, 名前=GR.METHODS[m],
                             発走後=bool(x.発走後.iloc[0]), 点数=len(x), 投資=int(inv), 払戻=int(round(pay)), 的中=nhit > 0, 的中点数=nhit, 返還点数=ref,
                             **{f"高配当{k}倍": pay >= k * inv for k in GR.HIGH}))
    S = pd.DataFrame(rows); S.to_csv(hd / "graded_score.csv", index=False, encoding="utf-8-sig")
    print(f"{d}: 重賞専用 {S.race_id.nunique() if len(S) else 0}R を照合")
    if len(S): print(S[["race_id", "方式", "投資", "払戻", "的中"]].to_string(index=False))
    return 0


def stats(t):
    t = t.sort_values(["日付", "発走", "race_id"]); inv, pay = int(t.投資.sum()), int(t.払戻.sum())
    run = mx = 0
    for h in t.的中:
        run = 0 if h else run + 1; mx = max(mx, run)
    cum = (t.払戻 - t.投資).cumsum(); dd = int((cum.cummax().clip(lower=0) - cum).max()) if len(t) else 0
    nh = t[~t["高配当5倍"]]
    return dict(R=len(t), 的中R=int(t.的中.sum()), 的中率=f"{t.的中.mean() * 100:.1f}%" if len(t) else "—", 投資=f"{inv:,}円", 払戻=f"{pay:,}円",
                収支=f"{pay - inv:+,}円", ROI=f"{pay / inv * 100:.1f}%" if inv else "—",
                **{f"高配当{k}倍以上の回数": int(t[f"高配当{k}倍"].sum()) for k in GR.HIGH},
                通常時の損失=f"{int((nh.払戻 - nh.投資).sum()):+,}円（高配当5倍以上を除く{len(nh)}R）", 最大連敗=mx, 最大ドローダウン=f"{dd:,}円")


def summary():
    parts = []
    for f in sorted((BASE / "results").glob("*/hs/graded_score.csv")):
        meta = json.loads((f.parent / "races.json").read_text(encoding="utf-8"))["meta"]
        if meta.get("テスト"): continue
        parts.append(pd.read_csv(f, dtype={"race_id": str}))
    S = pd.concat(parts) if parts else pd.DataFrame()
    if len(S): S = S[~S.発走後]
    out = dict(期間=f"{S.日付.min()}〜{S.日付.max()}" if len(S) else "記録なし（2026-12-31 から記録）",
               方式={GR.METHODS[m]: stats(S[S.方式 == m]) for m in GR.METHODS if len(S) and (S.方式 == m).any()},
               注="対象は G1・G2・G3 で予想時点の出走予定14頭以上。標準は B。A・C・D は研究用の並行記録。高配当 = 払戻がそのレースの総投資の5・10・20倍以上。"
                  "高配当を除いた ROI だけで採否を決めず、高配当を拾えた回数と通常時の損失を分けて見る。")
    (BASE / "results" / "graded_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date"); ap.add_argument("--summary", action="store_true"); a = ap.parse_args()
    rc = score(a.date) if a.date else 0
    summary()
    return rc


if __name__ == "__main__":
    try: sys.exit(main())
    except Exception:
        traceback.print_exc(); print("⚠ 重賞専用の結果照合に失敗（本番・HS の記録には影響なし）"); sys.exit(0)
