"""第18.5次の回帰テスト（第18次の17項目 hs_ops/test18.py に追加する項目）。外部アクセスなし。固定記録は読むだけ。
  python3 hs_ops/test185.py [--work <作業フォルダ>]
"""
import argparse, hashlib, json, re, subprocess, sys, tempfile
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent; V185 = BASE / "research/next_gen/v185"
sys.path[:0] = [str(HERE), str(V185)]
import sim2_status as ST, sim2_score as SS  # noqa: E402
R = []


def t(name, ok, note=""):
    R.append(dict(項目=name, 結果="合格" if ok else "不合格", 詳細=note)); print(("✅" if ok else "❌"), name, note)


def frozen_ok():
    bad = []
    for f in sorted(BASE.glob("results/*/*/sha256.txt")):
        for line in f.read_text().splitlines():
            if not line.strip(): continue
            h, fn = line.split("  ", 1)
            if (f.parent / fn).exists() and hashlib.sha256((f.parent / fn).read_bytes()).hexdigest() != h: bad.append(str(f.parent / fn))
    return bad


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--work"); a = ap.parse_args()
    W = Path(a.work or tempfile.mkdtemp()); W.mkdir(parents=True, exist_ok=True)
    d = "2026-12-27"; J = json.loads((BASE / f"results/{d}/sim2/races.json").read_text(encoding="utf-8"))
    cls = [ST.classify(J["meta"], r, d) for r in J["races"]]
    t("1 12-27 の SIM2 は研究用の実戦集計に入らない（全レース）", not any(c["集計対象"] for c in cls) and len(cls) == 10, f"{len(cls)}R・区分 {sorted({c['区分'] for c in cls})}")
    # 2・3 集計の段階: 12-27 の照合行（仮の行）を作り、買い目・馬の両方で落ちることを確かめる
    tix = pd.DataFrame([dict(日付=d, race_id=r["race_id"], 発走=r["発走"], 重賞=r["重賞"], 頭数=r["頭数"], 方式="P0", 投資=600, 払戻=0, 的中=False, トリガミ=False, 高配当=False, 入替=False,
                             救済=False, 喪失=False, テスト=False, 集計対象=True, 区分="正式な事前予測", 除外理由="") for r in J["races"]])      # わざと「集計対象=True」にしても管理ファイルで落ちるか
    out = {}; k = SS.keep(tix, out, "買い目")
    t("2 テスト日の買い目の集計に混入しない（集計対象の印が誤っていても管理ファイルで除外）", len(k) == 0, f"残り {len(k)} 行")
    hs = tix[["日付", "race_id", "テスト", "集計対象"]].assign(馬番=1); k2 = SS.keep(hs, {}, "馬")
    t("3 テスト日の馬別の集計に混入しない", len(k2) == 0, f"残り {len(k2)} 行")
    old = tix.drop(columns=["集計対象", "区分", "除外理由"]).assign(日付="2026-12-20"); k3 = SS.keep(old, {}, "買い目")
    t("4 第18.5次より前の照合ファイル（集計対象の列なし）は入れない", len(k3) == 0)
    m = dict(J["meta"], 実行方法="自動", テスト=False)
    late = ST.classify(dict(m, 予想確定時刻="2026-12-28 13:30:00", 実行開始時刻="2026-12-28 13:20:00"), dict(J["races"][0], 発走="13:25"), "2026-12-28")
    start_late = ST.classify(dict(m, 予想確定時刻="2026-12-28 13:20:00", 実行開始時刻="2026-12-28 13:30:00"), dict(J["races"][0], 発走="13:25"), "2026-12-28")
    pre = ST.classify(dict(m, 予想確定時刻="2026-12-28 10:01:00", 実行開始時刻="2026-12-28 10:00:00"), dict(J["races"][0], 発走="13:25", race_id="X"), "2026-12-28")
    unk = ST.classify(dict(m, 予想確定時刻="2026-12-28 10:01:00"), dict(J["races"][0], 発走=None), "2026-12-28")
    man = ST.classify(dict(m, 実行方法="手動", 予想確定時刻="2026-12-28 10:01:00"), dict(J["races"][0], 発走="13:25", race_id="X"), "2026-12-28")
    t("5 発走後に確定した予測は除外（予想確定時刻・実行開始時刻のどちらでも）", not late["集計対象"] and not start_late["集計対象"] and late["区分"] == "発走後の再現予測")
    t("6 判定不能・手動は除外、自動で発走前だけ集計に入る", pre["集計対象"] and not unk["集計対象"] and not man["集計対象"], f"{pre['区分']}／{unk['区分']}／{man['区分']}")
    hsum = BASE / "results/hs_summary.json"
    diff = subprocess.run(["git", "diff", "--quiet", "--", "results/hs_summary.json", "results/2026-12-27/hs"], cwd=BASE).returncode
    t("7 12-27 の正式な H7 の記録・収支は変わらない", diff == 0, "git 上の差分なし" if diff == 0 else "差分あり")
    # コース情報
    sys.path.insert(0, str(V185)); src = (V185 / "parse_jravan185.py").read_text(encoding="utf-8")
    ns = {"__file__": str(V185 / "parse_jravan185.py")}; exec(src.split("rows, items, evs = []")[0], ns)
    st = {f: ns["decode"](BASE / f"research/next_gen/v18/raw/jravan/{f}")[3] for f in ("crs04t2200.html", "crs05t2400.html")}
    txt = {f: ns["clean"](ns["decode"](BASE / f"research/next_gen/v18/raw/jravan/{f}")[0]) for f in st}
    t("8 文字コード違い（Shift_JIS）のページを正常に読める", all(v == "正常" for v in st.values()) and "約636m" in txt["crs04t2200.html"] and "約350m" in txt["crs05t2400.html"], str(st))
    I = pd.read_csv(V185 / "out/JRAVAN_項目別抽出_修正後.csv"); x = I[I.抽出値.notna() & (I.抽出値.astype(str) != "")]
    num = x[x.単位 == "m"]; bad = [r for r in num.itertuples() if str(r.抽出値).replace(".0", "") not in r.原文 and r.項目 != "坂の長さ"]
    t("9 原文と取り出した数値が一致する", not bad, f"数値 {len(num)} 件・食い違い {len(bad)}")
    J2 = pd.read_csv(V185 / "out/JRAVAN_コース形状_修正後.csv")
    t("10 スタート地点の取りこぼしがない（原文に「スタート」の記述があるページ）", (J2.JRAVAN_スタート地点.fillna("") != "").sum() == len(J2), f"{(J2.JRAVAN_スタート地点.fillna('') != '').sum()}/{len(J2)}")
    T = pd.read_csv(V185 / "out/最初のコーナーまでの距離_統合_修正後.csv")
    off = T[T.JRA公式.notna()]
    t("11 公式値が外部サイトの値で上書きされない", (off.採用した情報源 == "JRA公式").all() and (off.採用値m == off.JRA公式).all(), f"公式 {len(off)} 件")
    ng = T[(T.競馬場 == "新潟") & (T.芝ダ == "芝") & (T.距離 == 2000)].set_index("内外").採用値m.to_dict()
    t("12 内回りと外回りを混同しない（新潟芝2000m 内 436・外は別の値）", ng.get("内回り") == 436 and ng.get("外回り") != 436, str(ng))
    D = pd.read_csv(HERE / "course_display.csv")
    t("13 未確認の値を 0 にしない", (T.採用値m.fillna(-1) != 0).all() and (D.最初のコーナーまでm.fillna(-1) != 0).all() and
      D[D.最初のコーナー_確度 == "E"].最初のコーナーまでm.isna().all())
    ck = {(r.競馬場, r.芝ダ, r.距離): r for r in T.itertuples()}
    t("14 指摘の4件（新潟芝2200 636・京都芝1600内 700・中山芝2500 公式200 と JRA-VAN 192・中京芝2000 要確認）",
      ck[("新潟", "芝", 2200)].採用値m == 636 and T[(T.競馬場 == "京都") & (T.距離 == 1600) & (T.芝ダ == "芝") & (T.内外 == "内回り")].採用値m.iloc[0] == 700 and
      ck[("中山", "芝", 2500)].採用値m == 200 and ck[("中山", "芝", 2500)].JRAVAN == 192 and ck[("中京", "芝", 2000)].確認状態 == "要確認")
    E = pd.read_csv(V185 / "out/JRAVAN_過去成績にもとづく評価_モデル不使用_修正後.csv")
    leak = J2.形の記述_全文.fillna("").str.contains("止まらない|逃げ先行|届きにく|有利|好走")
    t("15 形の記述に成績・傾向の文が残らない", not leak.any(), f"残ったページ {int(leak.sum())}・成績側の文 {len(E)}")
    # 予想の値が変わらない（コース表示を入れた後で SIM2 を作業フォルダに作り直して固定記録と比べる）
    o = W / "p1227"; o.mkdir(exist_ok=True)
    for sub in ("調教", "コース表記"): subprocess.run(["cp", "-R", str(BASE / f"results/{d}/sim2/{sub}"), str(o)])
    subprocess.run(["cp", str(BASE / f"results/{d}/sim2/馬場情報.json"), str(o)])
    p = subprocess.run([sys.executable, str(HERE / "sim2_predict.py"), "--date", d, "--out", str(o), "--no-fetch"], capture_output=True, text=True)
    N = json.loads((o / "races.json").read_text(encoding="utf-8"))
    dif = sum(h1.get(k) != h2.get(k) for r1, r2 in zip(J["races"], N["races"]) for h1, h2 in zip(r1["horses"], r2["horses"])
              for k in ("H7順位", "V0順位", "V3順位", "M5順位", "M6順位", "SPL勝率順位", "消去"))
    tk = sum(r1["研究用の買い目"] != r2["研究用の買い目"] for r1, r2 in zip(J["races"], N["races"]))
    t("16 コース情報を足しても予想の値・研究用の買い目が変わらない", p.returncode == 0 and dif == 0 and tk == 0, f"順位などの違い {dif}・買い目の違い {tk}")
    t("17 予想の計算は表示用コース情報を読まない", not any("course_display" in (HERE / f).read_text(encoding="utf-8") for f in ("sim2_predict.py", "sim1_predict.py", "hs_predict.py", "sim2_core.py", "sim1_core.py")))
    b = frozen_ok(); t("18 過去の固定記録のハッシュが変わらない", not b, f"食い違い {len(b)}")
    sh = subprocess.run(["zsh", "-n", str(BASE / "tools/run_weekend_job.sh")]).returncode
    t("19 自動実行の手順書が正しい（構文・SIM2 に --run-kind 自動）", sh == 0 and "--run-kind 自動" in (BASE / "tools/run_weekend_job.sh").read_text(encoding="utf-8"))
    import course_display as CD
    CD.CSV = W / "存在しない.csv"; CD._T = None; r0 = CD.rows("中山", "芝", 2500, "内回り")
    import sim2_view as V; ov = V.overview(J["races"][0])
    t("20 表示用コース情報が読めなくても画面の概要は出る", r0 == [] and len(ov) > 10)
    pd.DataFrame(R).to_csv(W / "回帰テスト185.csv", index=False, encoding="utf-8-sig")
    n = sum(x["結果"] == "合格" for x in R); print(f"\n{n}/{len(R)} 合格 → {W / '回帰テスト185.csv'}")
    return 0 if n == len(R) else 2


if __name__ == "__main__":
    sys.exit(main())
