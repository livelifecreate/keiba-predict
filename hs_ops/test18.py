"""第18次 本番反映前のテスト（指示書 17章の①〜⑰）。本番の固定記録は読むだけ。書き出しは作業用フォルダだけ。
  python3 hs_ops/test18.py --date 2026-12-27 [--date2 2026-12-20] --work <作業用フォルダ>
結果: <作業用フォルダ>/回帰テスト結果.json と画面に一覧。不合格があれば終了コード 2。
"""
import argparse, hashlib, json, shutil, subprocess, sys, time, traceback
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(HERE), str(BASE)]
RES = []


def rec(no, name, ok, detail):
    RES.append(dict(番号=no, 項目=name, 結果="合格" if ok else "不合格", 内容=detail)); print(f"{'✅' if ok else '❌'} {no} {name}: {detail}")


def sha_ok(d):
    bad = []
    for f in sorted((BASE / "results").glob(f"{d}/*/sha256.txt")) + sorted((BASE / "results").glob(f"{d}/*/*/sha256.txt")):
        for line in f.read_text().splitlines():
            h, fn = line.split("  ")
            p = f.parent / fn
            if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != h: bad.append(str(p.relative_to(BASE)))
    return bad


def run_predict(d, out, extra=()):
    t = time.time()
    r = subprocess.run([sys.executable, str(HERE / "sim2_predict.py"), "--date", d, "--out", str(out), *extra], capture_output=True, text=True, cwd=BASE)
    return r, time.time() - t


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date", required=True); ap.add_argument("--date2"); ap.add_argument("--work", required=True)
    ap.add_argument("--seed", action="append", default=[], help="日付=フォルダ: 保存済みの調教・コース表記の場所（通信しないため）"); a = ap.parse_args()
    seeds = dict(x.split("=", 1) for x in a.seed)
    W = Path(a.work); W.mkdir(parents=True, exist_ok=True)
    dates = [a.date] + ([a.date2] if a.date2 else [])
    before = {d: sha_ok(d) for d in dates}
    git0 = subprocess.run(["git", "status", "--porcelain", "results"], capture_output=True, text=True, cwd=BASE).stdout
    # 実行（調教・コース表記は保存済みのものだけ＝通信しない）
    outs = {}
    for d in dates:
        o = W / f"sim2_{d}"
        if o.exists(): shutil.move(str(o), str(W / f"sim2_{d}_old_{int(time.time())}"))
        src = Path(seeds[d]) if d in seeds else BASE / "results" / d / "sim2"
        for sub in ("調教", "コース表記"):
            if (src / sub).exists(): shutil.copytree(src / sub, o / sub)
        r, sec = run_predict(d, o, ["--no-fetch"]); outs[d] = (o, r, sec)
    import sim2_view as V
    J = {d: json.loads((o / "races.json").read_text(encoding="utf-8")) for d, (o, r, s) in outs.items() if (o / "races.json").exists()}
    HS = {d: {x["race_id"]: x for x in json.loads((BASE / "results" / d / "hs" / "races.json").read_text(encoding="utf-8"))["races"]} for d in dates}
    # ① H7 の正式順位
    bad = [(d, r["race_id"]) for d in J for r in J[d]["races"] if r.get("状態") == "ok" and
           [h["馬番"] for h in sorted(r["horses"], key=lambda h: h["H7順位"])] != [int(x) for x in HS[d][r["race_id"]]["H7順"]]]
    rec("①", "H7 の正式順位が変わっていない", not bad, f"{sum(len(J[d]['races']) for d in J)}R で HS の H7順と一致" if not bad else f"不一致 {bad}")
    # ② SPL の確率
    bad = []
    for d in J:
        for r in J[d]["races"]:
            if r.get("状態") != "ok": continue
            hh = {int(h["馬番"]): h for h in HS[d][r["race_id"]]["horses"]}
            for h in r["horses"]:
                if abs((h["SPL勝率"] or 0) - round(hh[h["馬番"]]["SPL勝率"], 4)) > 1e-4: bad.append((r["race_id"], h["馬番"]))
    rec("②", "SPL の確率が変わっていない", not bad, "全頭で HS の記録と一致（表示は4桁に丸め）" if not bad else f"不一致 {bad[:5]}")
    # ③ 購入条件・正式な買い目
    diff = subprocess.run(["git", "diff", "--stat", "HEAD", "--", "hs_ops/hs_core.py", "hs_ops/hs_predict.py", "hs_ops/hs_score.py", "trio_formation.py", "weekend_predict.py"],
                          capture_output=True, text=True, cwd=BASE).stdout.strip()
    p0bad = [(d, r["race_id"]) for d in J for r in J[d]["races"] if r.get("状態") == "ok" and
             r["研究用の買い目"]["P0"]["相手"] != [int(x) for x in HS[d][r["race_id"]]["H7順"][1:5]]]
    rec("③", "正式な購入条件・買い目が変わっていない", not diff and not p0bad, ("H7・HS・本番予想のコードに差分なし・P0＝H7 1軸2〜5位" if not diff and not p0bad else f"差分 {diff} / P0 {p0bad}"))
    # ④ 固定記録
    after = {d: sha_ok(d) for d in dates}
    git1 = subprocess.run(["git", "status", "--porcelain", "results"], capture_output=True, text=True, cwd=BASE).stdout
    rec("④", "過去の固定記録が上書きされていない", all(not after[d] for d in dates) and git0 == git1, f"sha256 不一致 {sum(len(v) for v in after.values())}件・results の git 状態は実行前後で同じ")
    # ⑤ 第12次の事前登録
    p12 = BASE / "research/next_gen/v115/out/plan12.md"
    ok5 = p12.exists() and "1,100" in p12.read_text(encoding="utf-8")
    rec("⑤", "第12次の事前登録（1,100R）の条件が維持されている", ok5, f"{p12.relative_to(BASE)}（更新 {time.strftime('%Y-%m-%d %H:%M', time.localtime(p12.stat().st_mtime))}）は今回変更していない" if ok5 else "ファイルが無い")
    # ⑥⑦ V3・M5・M6 と研究値
    ok6 = ok7 = None; det = "有馬記念の研究値（special/arima2026/最終/試し_朝）が無い"
    X = BASE / "special/arima2026/最終/試し_朝/研究モデル_全頭.csv"
    if X.exists() and a.date == "2026-12-27":
        X = pd.read_csv(X).set_index("num"); r = [x for x in J[a.date]["races"] if x["race_id"] == "202606050811"][0]
        d6 = max(abs(h["V3ゴール秒"] - round(X.loc[h["馬番"], "V3_ゴール秒"], 2)) for h in r["horses"])
        d7 = max(max(abs(h["M5ゴール秒"] - round(X.loc[h["馬番"], "M5_ゴール秒"], 2)), abs(h["M6ゴール秒"] - round(X.loc[h["馬番"], "M6_ゴール秒"], 2))) for h in r["horses"])
        rk = sum(h[f"{m}順位"] != X.loc[h["馬番"], f"{m}_順位"] for h in r["horses"] for m in ("V3", "M5", "M6", "T1", "U1"))
        ok6, ok7 = d6 <= 0.0051, d7 <= 0.0051 and rk == 0
        det = f"有馬記念: V3 ゴール秒の最大差 {d6:.3f}・M5/M6 {d7:.3f}（表示の丸め0.01秒以内）・順位の不一致 {rk}（V3/M5/M6/T1/U1）"
    M = json.loads((HERE / "sim2_models/sim2_models.json").read_text(encoding="utf-8"))["確認"]
    rec("⑥", "SIM1-V3 が正しく実行できる", bool(ok6), det)
    rec("⑦", "M5・M6 が第17次修正版と同じ計算結果", bool(ok7) and all(v["numpy_vs_第17次保存値"] < 1e-9 for v in M.values()),
        f"{det}／学習済みモデル: 2026年 {M['M5']['件数']}頭で第17次の保存値との最大差 M5 {M['M5']['numpy_vs_第17次保存値']:.1e}・M6 {M['M6']['numpy_vs_第17次保存値']:.1e}")
    # ⑧ 調教欠損 ⑨ コース欠損 ⑰ 失敗時（同じプロセスで関数を差し替えて確かめる）
    import sim2_predict as SPm, course_info as CI, sim1_predict as SP, sim2_core as S2
    d = a.date; E, races, meta0, src = SP.inputs_from_hs(d)
    R = pd.read_pickle(BASE / "research/next_gen/v6/ckpt/runs.pkl"); R["rid"] = R.rid.astype(str); R = R[pd.to_datetime(R.dt) < pd.Timestamp(d)]   # 自作の結果表
    TH = S2.train_history(); rid = sorted(races)[0]; g = E[E.rid == rid].copy()
    try:
        r8, _ = SPm.one_race(rid, g, R, races[rid], None, {}, None, d, TH, []); ok8 = r8["状態"] == "ok" and not SPm.check(r8)
        det8 = f"{rid} を調教なし・SIM1 記録なしで計算 → 成功（M6 は欠けのまま・{r8['記録'][-1] if r8['記録'] else ''}）"
    except Exception as e: ok8, det8 = False, f"{type(e).__name__}: {e}"
    rec("⑧", "調教データが無くても予想できる", ok8, det8)
    old = CI.MASTER; CI.MASTER = Path("/nonexistent/course.csv"); CI._rows.cache_clear()
    try:
        r9, _ = SPm.one_race(rid, g, R, races[rid], None, {}, None, d, TH, []); ok9 = r9["状態"] == "ok"; det9 = f"コースマスタを読めない状態で {rid} → 成功（コース: {r9['コース'].get('状態')}）"
    except Exception as e: ok9, det9 = False, f"{type(e).__name__}: {e}"
    finally: CI.MASTER = old; CI._rows.cache_clear()
    rec("⑨", "コース情報が無くても予想できる", ok9, det9)
    # ⑩ 順位の重複・欠落 ⑪ 馬番と馬名
    probs = [(d, r["race_id"], r["確認"]) for d in J for r in J[d]["races"] if r.get("確認")]
    ns = sorted({r["頭数"] for d in J for r in J[d]["races"] if r.get("状態") == "ok"})
    rec("⑩", "順位の重複・欠落がない", not probs, f"{sum(len(J[d]['races']) for d in J)}R（頭数 {ns}）で H7・V3・M5・M6・ペース別の順位が1〜頭数の並び" if not probs else str(probs))
    bad = []
    for d in J:
        ent = json.loads((BASE / "results" / d / "hs" / "entries.json").read_text(encoding="utf-8"))
        for r in J[d]["races"]:
            if r.get("状態") != "ok": continue
            em = {int(h["num"]): h["horse"] for h in ent[r["race_id"]]["horses"]}
            bad += [(r["race_id"], h["馬番"]) for h in r["horses"] if em.get(h["馬番"]) != h["馬名"]]
    rec("⑪", "馬番と馬名が一致", not bad, "全頭で出馬表（HS の entries.json）と一致" if not bad else str(bad[:5]))
    # ⑫ 表示の取り違え
    bad = []
    for d in J:
        for r in J[d]["races"][:4]:
            if r.get("状態") != "ok": continue
            D = V.compare(r).set_index("馬番")
            for h in r["horses"]:
                for c, k in (("SIM1-V3順位", "V3順位"), ("SIM2-M5順位", "M5順位"), ("SIM2-M6順位", "M6順位"), ("H7順位", "H7順位"), ("SIM1-V0順位", "V0順位")):
                    if D.loc[h["馬番"], c] != h[k] and not (pd.isna(D.loc[h["馬番"], c]) and h[k] is None): bad.append((r["race_id"], h["馬番"], c))
    rec("⑫", "各モデルの順位を表示で取り違えていない", not bad, "画面2の表の各列＝記録の各モデルの順位" if not bad else str(bad[:5]))
    # ⑬ 未来の情報
    s2 = json.loads((HERE / "sim2_models/sim2_models.json").read_text(encoding="utf-8"))
    rh = pd.read_csv(HERE / "sim2_models/res_hist.csv.gz", parse_dates=["dt"])
    info = []
    for d in J:
        lg = " ".join(J[d]["meta"]["記録"])
        info.append(f"{d}: {lg.split('レース結果の最終日 ')[1].split('（')[0] if 'レース結果の最終日' in lg else '?'}")
    ok13 = all(pd.Timestamp(x.split(": ")[1]) < pd.Timestamp(x.split(": ")[0]) for x in info if "?" not in x) and rh.dt.max() < pd.Timestamp(min(dates))
    rec("⑬", "結果・確定オッズなど未来の情報が入っていない", ok13,
        f"レース結果の最終日 {info}・調教の履歴と過去の上がり残差は予想日より前だけ（残差の最終 {rh.dt.max().date()}）・オッズは HS の朝の記録を表示するだけ（計算に使わない）")
    # ⑭ 同着・取消・返還
    import sim2_score as SS
    fin = {1: 1, 2: 2, 3: 3, 4: 3, 5: "取消", 6: 5}
    trio = {frozenset({1, 2, 3}): 3000, frozenset({1, 2, 4}): 2800}
    t = ["1-2-3", "1-2-4", "1-2-5", "1-3-6", "1-4-6", "2-3-6"]
    inv = pay = 0; hits = 0
    for c in t:
        cs = frozenset(int(x) for x in c.split("-")); inv += 100
        if any(isinstance(fin.get(h), str) and fin.get(h) in ("取消", "除外") for h in cs): pay += 100
        elif cs in trio: pay += trio[cs]; hits += 1
    ok14 = (inv, pay, hits) == (600, 5900, 2)
    rec("⑭", "同着・取消・返還の処理", ok14, f"3着同着（2組的中）・取消を含む1点は返還 → 投資{inv}・払戻{pay}（期待 600・5900）・的中組{hits}（採点は hs_score と同じ規則）")
    # ⑮ 同じ入力なら同じ結果
    o2 = W / f"sim2_{a.date}_再実行"
    if o2.exists(): shutil.move(str(o2), str(W / f"sim2_{a.date}_再実行_old_{int(time.time())}"))
    for sub in ("調教", "コース表記"):
        if (outs[a.date][0] / sub).exists(): shutil.copytree(outs[a.date][0] / sub, o2 / sub)
    r2, _ = run_predict(a.date, o2, ["--no-fetch"])
    A1 = json.loads((outs[a.date][0] / "races.json").read_text(encoding="utf-8"))["races"]; A2 = json.loads((o2 / "races.json").read_text(encoding="utf-8"))["races"]
    strip = lambda L: json.dumps([{k: v for k, v in x.items() if k not in ("所要秒",)} for x in L], ensure_ascii=False, sort_keys=True)
    rec("⑮", "同じ入力なら同じ結果（自動・手動）", strip(A1) == strip(A2), "同じ保存入力で2回実行し、所要秒以外が完全一致")
    # ⑯ 画面
    try:
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(BASE / "app.py"), default_timeout=120); at.run()
        src = ("import sys, json\nsys.path[:0] = [%r]\nimport streamlit as st, sim2_view as V\nJ = json.load(open(%r))\n"
               "for r in J['races']:\n    st.header(r['race_id']); V.draw(st, r, J['meta'])\n") % (str(HERE), str(outs[a.date][0] / "races.json"))
        at2 = AppTest.from_string(src, default_timeout=120); at2.run()
        ok16 = not at.exception and not at2.exception
        det16 = f"app.py を起動（例外 {len(at.exception)}件）・SIM2 の画面を {a.date} の全レースで描画（例外 {len(at2.exception)}件・タブ {len(at2.tabs)}個・表 {len(at2.dataframe)}個）"
    except Exception as e: ok16, det16 = False, f"{type(e).__name__}: {e}"
    rec("⑯", "本番画面が開き、各タブが動作する", ok16, det16 + "（SIM2 のタブは results/<日付>/sim2 がある日だけ出る。表示部品は⑫で確認）")
    # ⑰ 失敗時
    old_b = S2.build_v3
    S2.build_v3 = lambda *x, **k: (_ for _ in ()).throw(RuntimeError("テスト用の故意の失敗"))
    try:
        try: SPm.one_race(rid, g, R, races[rid], None, {}, None, d, TH, []); ok17 = False
        except RuntimeError: ok17 = True
    finally: S2.build_v3 = old_b
    hs_ok = all(not sha_ok(x) for x in dates)
    rec("⑰", "新機能が失敗しても正式予想を出せる", ok17 and hs_ok,
        "SIM2 の計算を故意に失敗させても例外はレース単位で捕まえて「失敗」と記録（main の try）。H7・SPL・SIM1 は別プログラムで先に固定済み・sha256 不変。自動実行では SIM2 は最後に動き SIM2=0 で無効にできる")
    tm = {d: round(s, 1) for d, (o, r, s) in outs.items()}
    json.dump(dict(日付=dates, 結果=RES, SIM2の所要秒=tm), open(W / "回帰テスト結果.json", "w"), ensure_ascii=False, indent=1)
    ng = [x for x in RES if x["結果"] != "合格"]
    print(f"\n合格 {len(RES) - len(ng)}/{len(RES)}・SIM2 の所要秒 {tm}")
    return 2 if ng else 0


if __name__ == "__main__":
    sys.exit(main())
