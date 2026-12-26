"""SIM1 の結果照合（レース後）。予想時の記録（results/{日付}/sim1/）は書き換えず、結果は別ファイルに保存する。

  python3 hs_ops/sim1_score.py --date 2026-12-27     hs_score.py の後に実行（結果ページは hs_score.py が保存したもの・cache/hs_results/{日付}/）
  python3 hs_ops/sim1_score.py --summary             全日の集計だけ作り直す
出力
  results/{日付}/sim1/結果/{race_id}.json  結果ページから読んだ着順・通過順・上がり・ペース・ラップ（第13次の解析関数 fetch_result13.parse）
  results/{日付}/sim1/照合_レース.csv      レースごとの照合（評価・軸の着順・三連複の的中と収支・波乱の実際）
  results/{日付}/sim1/照合_馬.csv     馬ごとの照合（予想4角・上がり順位と実際）
  results/sim1_summary.json                 全日の集計（HS-A・S・A・HS-B・H7・SPL・SIM1・重賞・単騎逃げ候補・波乱度の段階ごとに別々）
テスト扱いの日（発走後に作った記録・再現テスト）は集計に入れない。収支は hs_score.py の score.csv（返還を投資と払戻の両方に含める）を使う。"""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(HERE), str(BASE / "research" / "next_gen" / "v13" / "b")]


def verify(sd):
    for line in (sd / "sha256.txt").read_text().splitlines():
        h, fn = line.split("  ")
        if hashlib.sha256((sd / fn).read_bytes()).hexdigest() != h: return fn
    return None


def score(d):
    import fetch_result13 as F
    sd = BASE / "results" / d / "sim1"
    if not (sd / "races.json").exists(): print(f"{d}: SIM1 の記録なし"); return 0
    bad = verify(sd)
    if bad: print(f"⚠ {bad} が固定後に変わっているため照合しない"); return 1
    D = json.loads((sd / "races.json").read_text(encoding="utf-8"))
    HS = BASE / "results" / d / "hs" / "score.csv"
    K = pd.read_csv(HS, dtype={"race_id": str}) if HS.exists() else pd.DataFrame(columns=["race_id", "方式"])
    rd = sd / "結果"; rd.mkdir(exist_ok=True)
    rr, hh, miss = [], [], []
    for r in D["races"]:
        rid = r["race_id"]; p = BASE / "cache" / "hs_results" / d / f"{rid}.html"
        if not p.exists(): miss.append(f"{rid} 結果ページなし"); continue
        x = F.parse(p.read_text(encoding="utf-8"), rid)
        if not x or not x.get("entries"): miss.append(f"{rid} 結果表なし"); continue
        (rd / f"{rid}.json").write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
        E = {int(e["num"]): e for e in x["entries"]}
        fin = {n: (int(e["fin"]) if str(e["fin"]).isdigit() else str(e["fin"])) for n, e in E.items()}
        pop = {n: (int(e["pop"]) if str(e.get("pop", "")).isdigit() else None) for n, e in E.items()}
        top3 = {n for n, f in fin.items() if isinstance(f, int) and f <= 3}
        nfin = sum(isinstance(f, int) for f in fin.values())
        c4 = {n: (e.get("corners") or {}).get("4コーナー") for n, e in E.items()}
        if all(v is None for v in c4.values()): miss.append(f"{rid} 4角の通過順なし")
        ok = r.get("状態") == "ok"
        ax = r.get("H7軸"); s1 = r.get("SIM1の1位")
        k = K[K.race_id == rid].set_index("方式") if len(K) else pd.DataFrame()
        get = lambda m, c: (k.loc[m, c] if m in k.index else np.nan)
        favs = [n for n, v in pop.items() if v == 1]
        u1 = bool(favs and not (isinstance(fin.get(favs[0]), int) and fin[favs[0]] <= 3)) if favs else None
        u2 = sum(1 for n, v in pop.items() if v and v <= 3 and not (isinstance(fin.get(n), int) and fin[n] <= 3)) >= 2
        nn = r.get("頭数") or len(E)
        u3 = any(v and v > nn / 2 for n, v in pop.items() if n in top3)
        lone = (r.get("ペース") or {}).get("単騎逃げ候補", [])
        rr.append(dict(日付=d, race_id=rid, 場=r["場"], R=r["R"], レース名=r["レース名"], 重賞=r.get("重賞"), 頭数=nn, 評価=r["評価"], HS_A=r.get("HS_A"),
                       軸Q2=r.get("軸Q2"), H7軸=ax, H7軸着順=fin.get(ax), SIM1の1位=s1, SIM1の1位着順=fin.get(s1) if ok else None,
                       SPL勝率1位=r.get("SPL勝率1位"), SPL1位着順=fin.get(r.get("SPL勝率1位")), 軸勝率=r.get("軸勝率"), 軸3着内率=r.get("軸3着内率"),
                       予想ペース=(r.get("ペース") or {}).get("想定"), 実際のペース=x.get("pace_cls"), 前半3F=(x.get("laps") or {}).get("front3f"),
                       波乱度=(r.get("波乱度") or {}).get("段階"), 実際_1番人気3着外=u1, 実際_上位人気2頭以上3着外=u2, 実際_人気薄3着内=u3,
                       三連複払戻=(t4 := trio_u4(d, rid)), 実際_三連複1万円以上=(None if t4 is None else t4 >= 10000), 単騎逃げ候補=";".join(map(str, lone)),
                       単騎逃げ候補の3着内=";".join(str(n) for n in lone if n in top3),
                       H7通常_投資=get("H7通常", "投資"), H7通常_払戻=get("H7通常", "払戻"), H7通常_対象=get("H7通常", "対象"),
                       HS_A_投資=get("HS_A", "投資"), HS_A_払戻=get("HS_A", "払戻"), HS_B_投資=get("HS_B", "投資"), HS_B_払戻=get("HS_B", "払戻"),
                       HS_B_対象=get("HS_B", "対象"), 着順上位3=get("H7通常", "着順上位3"), 状態=r.get("状態"), 完走=nfin))
        for h in r.get("horses", []):
            n = h["馬番"]; e = E.get(n, {})
            hh.append(dict(日付=d, race_id=rid, 馬番=n, 馬名=h["馬名"], 着順=fin.get(n), 人気=pop.get(n), H7順位=h["H7順位"], SPL順位=h["SPL順位"],
                           SPL3着内率=h["三着内率"], SIM1順位=h["SIM1順位"], 予想4角=h["予想4角"], 実際4角=c4.get(n), 予想上がり順位=h["予想上がり順位"],
                           実際上がり順位=e.get("l3_rank"), Q2=h["Q2"], 型=h["型"], 単騎逃げ候補=n in lone))
    pd.DataFrame(rr).to_csv(sd / "照合_レース.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(hh).to_csv(sd / "照合_馬.csv", index=False, encoding="utf-8-sig")
    print(f"{d}: SIM1 照合 {len(rr)}/{len(D['races'])}R" + (f"・注意 {miss}" if miss else ""))
    return 0


def trio_u4(d, rid):
    p = BASE / "cache" / "hs_results" / d / f"{rid}.html"
    if not p.exists(): return None
    sys.path.insert(0, str(BASE / "research" / "next_gen" / "v116"))
    import score116
    fin, pay = score116.parse(p)
    v = [y for c, y in pay.get("3連複", [])]
    return max(v) if v else None


def pl(rows, inv, ret):
    """収支の集計（hs_score.stats と同じ考え方の簡易版）"""
    x = rows[rows[inv] > 0]
    if x.empty: return dict(対象R=0)
    I, P = float(x[inv].sum()), float(x[ret].sum()); hit = x[ret] > 0
    srt = sorted(x[ret], reverse=True)
    ex = lambda k: f"{(P - sum(srt[:k])) / I * 100:.1f}%"
    streak = best = 0
    for h in hit:
        streak = 0 if h else streak + 1; best = max(best, streak)
    return dict(対象R=len(x), 的中R=int(hit.sum()), 的中率=f"{hit.mean() * 100:.1f}%", 投資=f"{int(I):,}円", 払戻=f"{int(P):,}円",
                収支=f"{int(P - I):+,}円", ROI=f"{P / I * 100:.1f}%", 最大連敗=best, 上位1件除外ROI=ex(1), 上位3件除外ROI=ex(3))


def summary(include_test=False, path=None):
    RR, HH, days = [], [], []
    for sd in sorted((BASE / "results").glob("*/sim1")):
        if not (sd / "照合_レース.csv").exists(): continue
        m = json.loads((sd / "races.json").read_text(encoding="utf-8"))["meta"]
        if m.get("テスト") and not include_test: continue
        days.append(sd.parent.name)
        RR.append(pd.read_csv(sd / "照合_レース.csv", dtype={"race_id": str})); HH.append(pd.read_csv(sd / "照合_馬.csv", dtype={"race_id": str}))
    out = dict(期間=f"{days[0]}〜{days[-1]}" if days else "記録なし", 日数=len(days),
               注="発走前に固定した SIM1 の記録だけを集計（発走後に作った記録・再現テストは除外）。少数のうちは偶然の幅が大きい。", 方式={}, SIM1={})
    if RR:
        R = pd.concat(RR); H = pd.concat(HH)
        num = lambda c: pd.to_numeric(R[c], errors="coerce").fillna(0)
        for c in ("H7通常_投資", "H7通常_払戻", "HS_A_投資", "HS_A_払戻", "HS_B_投資", "HS_B_払戻"): R[c] = num(c)
        out["方式"]["H7通常 6点（購入条件内）"] = pl(R, "H7通常_投資", "H7通常_払戻")
        out["方式"]["HS-A"] = pl(R, "HS_A_投資", "HS_A_払戻")
        out["方式"]["S（HS-A かつ軸Q2）"] = pl(R[R.評価 == "S"], "HS_A_投資", "HS_A_払戻")
        out["方式"]["A（HS-A・軸Q2でない）"] = pl(R[R.評価 == "A"], "HS_A_投資", "HS_A_払戻")
        out["方式"]["判定保留"] = pl(R[R.評価 == "判定保留"], "HS_A_投資", "HS_A_払戻")
        out["方式"]["HS-B（研究の並行記録）"] = pl(R, "HS_B_投資", "HS_B_払戻")
        f = lambda s: pd.to_numeric(s, errors="coerce")
        top = lambda s: f"{(f(s).between(1, 3)).mean() * 100:.1f}%（{len(s)}R）" if len(s) else "—"
        win = lambda s: f"{(f(s) == 1).mean() * 100:.1f}%" if len(s) else "—"
        for lab, x in (("全レース", R), ("評価S", R[R.評価 == "S"]), ("評価A", R[R.評価 == "A"]), ("重賞", R[R.重賞 == True])):
            out["SIM1"][lab] = dict(H7軸_勝率=win(x.H7軸着順), H7軸_3着内=top(x.H7軸着順), SPL1位_勝率=win(x.SPL1位着順), SPL1位_3着内=top(x.SPL1位着順),
                                    SIM1の1位_勝率=win(x.SIM1の1位着順), SIM1の1位_3着内=top(x.SIM1の1位着順))
        h = H[f(H.実際4角).notna()]
        out["SIM1"]["4角の予想誤差"] = f"{(f(h.予想4角) - f(h.実際4角)).abs().mean():.2f}番手（{len(h)}頭）" if len(h) else "4角の記録なし"
        q = H[H.Q2 == "○"]
        out["SIM1"]["Q2の馬の3着内率"] = f"{f(q.着順).between(1, 3).mean() * 100:.1f}%（{len(q)}頭・SPLの見込み {f(q.SPL3着内率).mean() * 100:.1f}%）" if len(q) else "—"
        L = H[H.単騎逃げ候補 == True]
        out["SIM1"]["単騎逃げ候補"] = f"3着内 {f(L.着順).between(1, 3).mean() * 100:.1f}%（{len(L)}頭・SPLの見込み {f(L.SPL3着内率).mean() * 100:.1f}%）" if len(L) else "該当なし"
        out["波乱度"] = {t: dict(R数=int((R.波乱度 == t).sum()),
                               実際_上位人気2頭以上3着外=f"{(R[R.波乱度 == t].実際_上位人気2頭以上3着外 == True).mean() * 100:.1f}%" if (R.波乱度 == t).any() else "—",
                               実際_三連複1万円以上=f"{(R[R.波乱度 == t].実際_三連複1万円以上 == True).mean() * 100:.1f}%（第13次の参考 {({'低波乱': 19.0, '中波乱': 33.8, '高波乱': 52.6})[t]}%）" if (R.波乱度 == t).any() else "—")
                      for t in ("低波乱", "中波乱", "高波乱")}
    p = path or BASE / "results" / "sim1_summary.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"集計 → {p}（{len(days)}日）")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date"); ap.add_argument("--summary", action="store_true")
    ap.add_argument("--check-summary", help="動作確認用: テスト扱いの日も含めた集計をこのパスに書く（本番の集計は変えない）"); a = ap.parse_args()
    rc = score(a.date) if a.date else 0
    if a.check_summary: summary(True, Path(a.check_summary)); return rc
    summary()
    return rc


if __name__ == "__main__":
    try: sys.exit(main())
    except Exception:
        import traceback; traceback.print_exc(); print("⚠ SIM1 の結果照合に失敗（H7・SPL の照合には影響なし）"); sys.exit(0)
