"""HS 運用レイヤー: 結果照合と記録の集計（予想を固定したあとに実行する別プロセス）。

  python3 hs_ops/hs_score.py --date 2026-12-20     結果ページ（netkeiba・1レース1回）を読み、固定した買い目を採点 → results/{日付}/hs/score.csv
  python3 hs_ops/hs_score.py --summary             全日程を集計 → results/hs_summary.json（表示テストの日は入れない）

採点のきまり: 1点100円・三連複。払戻は公式（100円あたり）、同着は全組。取消・除外の馬を含む点は返還
（購入額を投資に含め、返還金100円を払戻に含める）。競走中止は外れ。固定ファイルの sha256 が変わっていたら採点しない。
方式は G0 / H7通常 / SPL通常 / HS_A / HS_B を独立に記録する（条件は途中で変えない）。"""
import argparse, hashlib, json, sys, time, traceback
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(BASE / "research" / "next_gen" / "v116"), str(BASE)]
METHODS = ["G0", "H7通常", "SPL通常", "HS_A", "HS_B"]
LABEL = {"G0": "G0（本番の案G・比較）", "H7通常": "H7通常 6点", "SPL通常": "SPL通常 6点", "HS_A": "HS-A（的中率重視）", "HS_B": "HS-B（回収率重視）"}


def result(d, rid):
    """結果ページ → (着順 {馬番: 着順 or 文字}, 三連複の払戻 {frozenset: 円})。未確定なら None"""
    import requests, score116
    from netkeiba_race_scraper import HEADERS
    p = BASE / "cache" / "hs_results" / d / f"{rid}.html"; p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        time.sleep(1.5)
        r = requests.get(f"https://race.netkeiba.com/race/result.html?race_id={rid}", headers=HEADERS, timeout=20)
        if r.status_code != 200 or len(r.content) < 5000: return None
        r.encoding = r.apparent_encoding; p.write_text(r.text, encoding="utf-8")
    fin, pay = score116.parse(p)
    trio = {frozenset(c): y for c, y in pay.get("3連複", [])}
    if not fin or not trio: p.unlink(missing_ok=True); return None
    return fin, trio


def score(d):
    hd = BASE / "results" / d / "hs"
    for line in (hd / "sha256.txt").read_text().splitlines():
        h, fn = line.split("  ")
        if hashlib.sha256((hd / fn).read_bytes()).hexdigest() != h: print(f"⚠ {fn} が固定後に変わっているため採点しない"); return 1
    T = pd.read_csv(hd / "tickets.csv", dtype={"race_id": str}).fillna({"買い目": ""})
    rows, got = [], {}
    for rid in T.race_id.unique():
        try: got[rid] = result(d, rid)
        except Exception as ex: print(rid, "結果の取得に失敗", ex); got[rid] = None
    for _, t in T.iterrows():
        res = got.get(t.race_id)
        if res is None: continue
        fin, trio = res
        cs = [frozenset(int(x) for x in c.split("-")) for c in t.買い目.split(";") if c] if t.対象 else []
        inv = pay = ref = 0; hit = False
        for c in cs:
            inv += 100
            if any(isinstance(fin.get(h), str) and fin.get(h) in ("取消", "除外") for h in c): pay += 100; ref += 1
            elif c in trio: pay += trio[c]; hit = True
        top3 = "-".join(str(h) for h, k in sorted(fin.items(), key=lambda x: (x[1] if isinstance(x[1], int) else 99)) if isinstance(k, int) and k <= 3)
        rows.append(dict(日付=d, race_id=t.race_id, 発走=t.発走, 方式=t.方式, 対象=bool(t.対象), 見送り理由=t.見送り理由, 点数=len(cs), 投資=inv, 払戻=pay,
                         的中=hit, 返還点数=ref, トリガミ=hit and pay < inv, 着順上位3=top3))
    S = pd.DataFrame(rows)
    S.to_csv(hd / "score.csv", index=False, encoding="utf-8-sig")
    print(f"{d}: 結果 {sum(v is not None for v in got.values())}/{len(got)}R を照合")
    if len(S): print(S[S.対象].groupby("方式").agg(R=("race_id", "size"), 的中=("的中", "sum"), 投資=("投資", "sum"), 払戻=("払戻", "sum")).to_string())
    return 0


def stats(S):
    S = S.sort_values(["日付", "発走", "race_id"])
    t = S[S.対象]; inv, pay = int(t.投資.sum()), int(t.払戻.sum())
    run = mx = 0
    for h in t.的中:
        run = 0 if h else run + 1; mx = max(mx, run)
    cum = (t.払戻 - t.投資).cumsum(); dd = int((cum.cummax().clip(lower=0) - cum).max()) if len(t) else 0

    def ex(k):
        if len(t) <= k: return "—"
        s = t.sort_values("払戻", ascending=False).iloc[k:]
        return f"{s.払戻.sum() / s.投資.sum() * 100:.1f}%" if s.投資.sum() else "—"
    hits = int(t.的中.sum())
    return dict(対象R=len(t), 見送りR=int((~S.対象).sum()), 的中R=hits, 的中率=f"{hits / len(t) * 100:.1f}%" if len(t) else "—",
                投資=f"{inv:,}円", 払戻=f"{pay:,}円", 収支=f"{pay - inv:+,}円", ROI=f"{pay / inv * 100:.1f}%" if inv else "—",
                最大連敗=mx, 最大ドローダウン=f"{dd:,}円", 上位1件除外ROI=ex(1), 上位3件除外ROI=ex(3),
                トリガミ率=f"{int(t.トリガミ.sum()) / hits * 100:.0f}%（的中{hits}回中）" if hits else "—")


def summary():
    parts = []
    for f in sorted((BASE / "results").glob("*/hs/score.csv")):
        meta = json.loads((f.parent / "races.json").read_text(encoding="utf-8"))["meta"]
        if meta.get("テスト"): continue
        parts.append(pd.read_csv(f, dtype={"race_id": str}))
    if not parts:
        out = dict(期間="記録なし", 方式={}, 注="2026-12-20 から記録。表示テストの日は含めない。")
    else:
        S = pd.concat(parts)
        out = dict(期間=f"{S.日付.min()}〜{S.日付.max()}", 方式={LABEL[m]: stats(S[S.方式 == m]) for m in METHODS if (S.方式 == m).any()},
                   注="G0・H7通常・SPL通常は購入条件（2勝以上・10〜13頭・重賞以外）の全レース、HS-A・HS-B はそれぞれの条件を満たすレースが対象。"
                      "見送りR = 条件を満たさなかったレース。返還は投資と払戻の両方に含める。トリガミ率 = 的中したのに払戻が投資額未満だった割合。")
    (BASE / "results" / "hs_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date"); ap.add_argument("--summary", action="store_true"); a = ap.parse_args()
    rc = score(a.date) if a.date else 0
    if a.summary or a.date: summary()
    return rc


if __name__ == "__main__":
    try: sys.exit(main())
    except Exception:
        traceback.print_exc(); print("⚠ HS の結果照合に失敗（本番の記録には影響なし）"); sys.exit(0)
