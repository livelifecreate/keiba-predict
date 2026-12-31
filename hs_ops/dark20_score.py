"""DARK20 の結果照合と集計（予想時点で固定した dark20_tickets.csv を採点する・研究用）。

  python3 hs_ops/dark20_score.py --date 2026-12-27   → results/{日付}/dark20/dark20_score.csv と results/dark20_summary.json
  python3 hs_ops/dark20_score.py --summary           集計だけ作り直す

採点のきまりは重賞専用（graded_score.py）と同じ: 公式払戻・取消/除外を含む点は返還（投資と払戻の両方に含める）・競走中止は外れ・
固定ファイルの sha256 が変わっていたら採点しない。表示テストの日と発走後に作った記録は集計に入れない。
指標: 的中率（1点以上当たったレースの割合）と 利益レース率（払戻 > 投資のレースの割合）を分ける。トリガミ = 当たったが払戻 < 投資。"""
import argparse, hashlib, json, sys, traceback
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(HERE), str(BASE / "research" / "next_gen" / "v116"), str(BASE)]
import dark20 as DK   # noqa: E402
import graded_score as GS   # noqa: E402


def score(d, dd=None):
    dd = Path(dd) if dd else BASE / "results" / d / "dark20"
    if not (dd / "dark20_tickets.csv").exists(): print(f"{d}: DARK20 の記録なし"); return 0
    for line in (dd / "sha256.txt").read_text().splitlines():
        h, fn = line.split("  ")
        if hashlib.sha256((dd / fn).read_bytes()).hexdigest() != h: print(f"⚠ {fn} が固定後に変わっているため採点しない"); return 1
    T = pd.read_csv(dd / "dark20_tickets.csv", dtype={"race_id": str, "組": str})
    J = json.loads((dd / "dark20.json").read_text(encoding="utf-8")); RS = {x["race_id"]: x for x in J["races"]}
    rows = []
    for rid in RS:
        try: res = GS.pays(d, rid)
        except Exception as ex: print(rid, "結果の取得に失敗", ex); res = None
        if res is None: continue
        fin, P = res; g = T[T.race_id == rid]
        for m in DK.METHODS:
            x = g[g.方式 == m]; inv = pay = 0; nhit = ref = 0
            for t in x.itertuples():
                c = frozenset(int(v) for v in str(t.組).split("-")); inv += t.金額
                if any(isinstance(fin.get(h), str) and fin.get(h) in ("取消", "除外") for h in c): pay += t.金額; ref += 1
                elif c in P.get(t.券種, {}): pay += P[t.券種][c] * t.金額 / 100; nhit += 1
            sel = RS[rid]["選出"]
            rows.append(dict(日付=d, race_id=rid, 発走=RS[rid]["発走"], 方式=m, 名前=DK.METHODS[m], 発走後=RS[rid]["発走後"], 区分=RS[rid]["区分"],
                             選出馬=sel["馬番"] if sel else None, 選出馬の着順=fin.get(sel["馬番"]) if sel else None,
                             購入=len(x) > 0, 点数=len(x), 投資=int(inv), 払戻=int(round(pay)), 的中=nhit > 0, 的中点数=nhit, 返還点数=ref))
    S = pd.DataFrame(rows); S.to_csv(dd / "dark20_score.csv", index=False, encoding="utf-8-sig")
    print(f"{d}: DARK20 {S.race_id.nunique() if len(S) else 0}R を照合")
    if len(S): print(S[S.購入][["race_id", "方式", "投資", "払戻", "的中"]].to_string(index=False))
    return 0


def stats(t):
    t = t[t.購入].sort_values(["日付", "発走", "race_id"])
    if not len(t): return dict(R=0)
    inv, pay = int(t.投資.sum()), int(t.払戻.sum()); net = t.払戻 - t.投資
    run = mx = runm = mxm = 0
    for h, v in zip(t.的中, net):
        run = 0 if h else run + 1; mx = max(mx, run); runm = runm + 1 if v < 0 else 0; mxm = max(mxm, runm)
    cum = net.cumsum(); dd = int((cum.cummax().clip(lower=0) - cum).max())
    return dict(R=len(t), 的中R=int(t.的中.sum()), 的中率=f"{t.的中.mean() * 100:.1f}%", 投資=f"{inv:,}円", 払戻=f"{pay:,}円", 収支=f"{pay - inv:+,}円",
                ROI=f"{pay / inv * 100:.1f}%" if inv else "—", 利益レース=int((net > 0).sum()), 利益レース率=f"{(net > 0).mean() * 100:.1f}%",
                トリガミ=int((t.的中 & (net < 0)).sum()), 収支ゼロ=int((net == 0).sum()), 最大連敗=mx, 最大連続赤字=mxm, 最大ドローダウン=f"{dd:,}円")


def summary():
    parts = []
    for f in sorted((BASE / "results").glob("*/dark20/dark20_score.csv")):
        meta = json.loads((f.parent / "dark20.json").read_text(encoding="utf-8"))["meta"]
        if meta.get("テスト"): continue
        parts.append(pd.read_csv(f, dtype={"race_id": str}))
    S = pd.concat(parts) if parts else pd.DataFrame()
    if len(S): S = S[~S.発走後]
    out = dict(期間=f"{S.日付.min()}〜{S.日付.max()}" if len(S) else "記録なし（2026-12-31 から記録）",
               対象R=int(S.race_id.nunique()) if len(S) else 0,
               方式={DK.METHODS[m]: stats(S[S.方式 == m]) for m in DK.METHODS if len(S) and (S.方式 == m).any()},
               判定の予定="第20.5次で固定した条件のまま、100R・200R の時点で確認する（途中で条件・金額を変えない）。100R では ROI の95%区間が約±49pt と広い。",
               注="研究用の並行記録（正式な購入推奨ではない）。対象は重賞専用と同じ G1〜G3・予想時点14頭以上。"
                  "過去の 143.1% は2026年93Rで見つけた結果（探索的）。的中率と利益レース率は別の指標。")
    (BASE / "results" / "dark20_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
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
        traceback.print_exc(); print("⚠ DARK20 の結果照合に失敗（HS・重賞専用の記録には影響なし）"); sys.exit(0)
