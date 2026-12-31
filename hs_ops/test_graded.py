"""重賞専用・検証運用と買い目カードの確認（2026-12-31）。外部アクセスなし。

  python3 hs_ops/test_graded.py [--remade 作り直した12/27の出力フォルダ]

1. 有馬記念（12/27）: H7 ②①⑩⑬⑮・SPL 複勝 ②①⑬⑮⑩・正式買い目 軸② 相手①⑬⑮⑩
2. H7 と SPL の相手が違う重賞（12/26 阪神C）・通常購入条件のレース（12/27 中山8R）
3. SPL 上位4頭に H7 の軸がいない場合・同率・取消除外（人工データ）
4. 第19次 方式E（core19.partners(p3, h7[0], 4)）と、研究データの14頭以上の重賞で選出が全部一致
5. 12/27 を新しいコード（--remade）と変更前のコード（--base）で同じ入力から作り、通常の方式（HS-A・HS-B・G0・H7通常・SPL通常）の対象と買い目が同じ
6. 表示サンプル（hs_ops/out/重賞方式_表示サンプル.html）"""
import argparse, copy, json, pickle, sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(HERE), str(BASE)]
import graded as GR, race_top as RT   # noqa: E402

OK = []


def check(name, cond, info=""):
    OK.append(bool(cond)); print(("合格 " if cond else "不合格 ") + name + (f"  {info}" if info else ""))


def race(d, rid):
    return [r for r in json.loads((BASE / "results" / d / "hs" / "races.json").read_text(encoding="utf-8"))["races"] if r["race_id"] == rid][0]


def s1(d, rid):
    p = BASE / "results" / d / "sim1" / "races.json"
    if not p.exists(): return None, None
    x = [r for r in json.loads(p.read_text(encoding="utf-8"))["races"] if r["race_id"] == rid]
    if not x: return None, None
    import sim1_view
    try: J = sim1_view.load_elim(d, x[0])
    except Exception: J = None
    return x[0], J


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--remade", help="新しいコードで作った12/27"); ap.add_argument("--base", help="変更前のコードで同じ入力から作った12/27（無ければ固定済みの記録）"); a = ap.parse_args()
    # 1. 有馬記念
    ar = race("2026-12-27", "202606050811"); p = RT.plan(ar)
    check("有馬 H7順位 ②①⑩⑬⑮", ar["H7順"][:5] == [2, 1, 10, 13, 15], ar["H7順"][:5])
    check("有馬 SPL複勝順位 ②①⑬⑮⑩", GR.spl_order(ar)[:5] == [2, 1, 13, 15, 10], GR.spl_order(ar)[:5])
    check("有馬 対象（重賞・14頭以上）", GR.is_target(ar) and p["種類"] == "gr", f"出走予定{GR.n_runners(ar)}頭")
    check("有馬 正式買い目 軸② 相手①⑬⑮⑩", p["軸"] == 2 and p["相手"] == [1, 13, 15, 10], (p["軸"], p["相手"]))
    ks = ["-".join(map(str, sorted(c))) for c, _ in p["組"]]
    check("有馬 6通り（馬番の昇順・重複なし）", ks == ["1-2-10", "1-2-13", "1-2-15", "2-10-13", "2-10-15", "2-13-15"], ks)
    # 2. 相手が違う重賞・通常購入条件
    hc = race("2026-12-26", "202609050711"); ph = RT.plan(hc); sh = GR.select(hc)
    check("阪神C 対象・H7相手と SPL相手が違う", GR.is_target(hc) and sh["H7相手"] != sh["SPL相手"], f"H7 {sh['H7相手']} / SPL {sh['SPL相手']}")
    check("阪神C 正式買い目は SPL 相手（3着内確率の順）", ph["相手"] == [x for x in GR.spl_order(hc) if x != ph["軸"]][:4], ph["相手"])
    check("阪神C SPL勝率の順と取り違えていない", ph["相手"] == sh["SPL相手"] and [h["馬番"] for h in sorted(hc["horses"], key=lambda h: -h["SPL3着内率"])][:5] == GR.spl_order(hc)[:5])
    nr = race("2026-12-27", "202609050808"); pn = RT.plan(nr)
    hsA = [x for x in pd.read_csv(BASE / "results/2026-12-27/hs/tickets.csv", dtype={"race_id": str}).itertuples() if x.race_id == nr["race_id"] and x.方式 == "HS_A"][0]
    check("阪神8R（通常購入条件）は HS-A の H7 方式のまま", pn["種類"] == "buy" and not GR.is_target(nr)
          and sorted("-".join(map(str, sorted(c))) for c, _ in pn["組"]) == sorted(hsA.買い目.split(";")), pn["判定"])
    # 3. 人工データ
    t = copy.deepcopy(ar); axh = [h for h in t["horses"] if h["馬番"] == 2][0]; axh["SPL3着内率"] = 0.01
    st = GR.select(t)
    check("SPL上位4頭に H7 の軸がいない: 軸は H7 1位のまま・相手は軸を除く SPL 上位4頭", 2 not in GR.spl_order(t)[:4] and st["軸"] == 2
          and st["SPL相手"] == GR.spl_order(t)[:4], st)
    t = copy.deepcopy(ar)
    for h in t["horses"]:
        if h["馬番"] in (13, 15): h["SPL3着内率"] = 0.30
    check("同率は馬番の小さい方を先", GR.spl_order(t).index(13) < GR.spl_order(t).index(15))
    t = copy.deepcopy(ar); [h for h in t["horses"] if h["馬番"] == 13][0]["単勝オッズ"] = None
    st = GR.select(t)
    check("オッズの無い馬は取消・除外とみなして頭数と相手から外す", GR.n_runners(t) == 15 and 13 not in st["SPL相手"] and st["SPL相手"] == [1, 15, 10, 11], st)
    t = copy.deepcopy(ar); t["horses"] = t["horses"][:13]; t["H7順"] = [h["馬番"] for h in t["horses"]]
    check("重賞でも13頭なら対象外（見送り）", not GR.is_target(t) and RT.plan(t)["種類"] == "skip")
    # 4. 第19次 方式E と同じ選出
    rp = BASE / "research/next_gen/v19/out/races19.pkl"
    if rp.exists():
        sys.path.insert(0, str(rp.parents[1])); import core19 as C
        RS = [d for d in pickle.load(open(rp, "rb"))  # 第19次でこのシステム自身が作ったファイル
               if d["重賞"] and d["n"] >= 14]
        bad = 0
        for d in RS:
            fake = dict(H7順=d["h7"], horses=[dict(馬番=n, SPL3着内率=d["pt3"][n], 単勝オッズ=1.0) for n in d["h7"]])
            if GR.select(fake)["SPL相手"] != C.partners(d["p3"], d["h7"][0], 4): bad += 1
        check(f"第19次 方式E と選出が一致（研究データの14頭以上の重賞 {len(RS)}R）", bad == 0, f"不一致 {bad}R")
    # 5. 作り直した 12/27 と固定済みの記録
    if a.remade:
        R = Path(a.remade)
        BD = Path(a.base) if a.base else BASE / "results/2026-12-27/hs"
        A = pd.read_csv(BD / "tickets.csv", dtype={"race_id": str}).fillna("")
        B = pd.read_csv(R / "tickets.csv", dtype={"race_id": str}).fillna("")
        cols = ["race_id", "方式", "対象", "見送り理由", "点数", "買い目"]
        m = A[cols].merge(B[cols], on=["race_id", "方式"], suffixes=("_固定", "_新"))
        diff = [(x.race_id, x.方式) for x in m.itertuples() if (x.対象_固定, x.点数_固定, x.買い目_固定) != (x.対象_新, x.点数_新, x.買い目_新)]
        check(f"12/27 新旧のコード: 通常の方式（{len(m)}件）の対象・買い目が同じ", len(m) == len(A) and not diff, diff[:5])
        oj = {r["race_id"]: r for r in json.loads((BD / "races.json").read_text(encoding="utf-8"))["races"]}
        nj = {r["race_id"]: r for r in json.loads((R / "races.json").read_text(encoding="utf-8"))["races"]}
        keys = ["購入条件", "HS_A", "HS_B", "H7順", "SPL順", "P1順"]
        dd = [(k, rid) for rid in oj for k in keys if oj[rid][k] != nj[rid][k]]
        check("12/27 新旧のコード: 購入条件・HS-A・HS-B・各順位が同じ", not dd, dd[:5])
        g = nj["202606050811"].get("重賞専用")
        check("12/27 作り直し: 有馬に重賞専用 A・B・C・D が固定される", g and set(g["方式"]) == set("ABCD") and g["方式"]["D"]["投資"] == 800, g and {m: x["投資"] for m, x in g["方式"].items()})
        import graded_score as GS
        GS.score("2026-12-27", R)
        S = pd.read_csv(R / "graded_score.csv", dtype={"race_id": str}); print(S[["方式", "投資", "払戻", "的中", "高配当5倍", "高配当10倍", "高配当20倍"]].to_string(index=False))
        check("12/27 作り直し: 有馬の A・B・C・D を採点できる（返還・払戻の処理）", len(S) == 4)
    # 6. 表示サンプル
    body = []
    for d, rid, ttl in (("2026-12-27", "202606050811", "① 有馬記念（重賞専用・H7 と SPL の相手が同じ）"),
                        ("2026-12-26", "202609050711", "② 阪神C（重賞専用・H7 と SPL の相手が違う）"),
                        ("2026-12-27", "202609050808", "③ 通常購入条件（HS-A）")):
        r = race(d, rid); sr, J = s1(d, rid)
        body.append(f"<h2 style='font-family:sans-serif;border-top:3px solid #1f2328;padding-top:8px;margin-top:28px'>{ttl}　{d} {r['場']}{r['R']}R {r['レース名']}</h2>"
                    + RT.render(r, sr, J))
    out = HERE / "out" / "重賞方式_表示サンプル.html"
    out.write_text("<!doctype html><html lang='ja'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
                   "<title>買い目カード 表示サンプル</title></head><body style='background:#ffffff;margin:0 auto;max-width:1100px;padding:12px 16px'>"
                   "<p style='font-family:sans-serif;color:#59636e'>表示サンプル（保存済みの予想データから作成。12/26・12/27 は重賞専用の記録を始める前の日のため「表示のみ」）。</p>"
                   + "".join(body) + "</body></html>", encoding="utf-8")
    print("表示サンプル →", out)
    print(f"\n{sum(OK)}/{len(OK)} 合格")
    return 0 if all(OK) else 2


if __name__ == "__main__":
    sys.exit(main())
