"""消去候補の判定を発走前に固定する（SIM1 の記録の後に実行・表示と記録だけ）。

  python3 hs_ops/elim_predict.py --date 2026-12-27
  python3 hs_ops/elim_predict.py --date D --sim1-dir X --hs-dir Y --out Z    （別の場所の記録で試すとき）
入力: results/{日付}/sim1/races.json（SIM1 の分類）・results/{日付}/hs/races.json（SPL の3着内確率・丸める前）
出力: results/{日付}/sim1/消去判定/ 消去判定.json・消去判定.csv・report.html・sha256.txt（上書きしない）
H7・SPL・SIM1 の記録は読むだけで書き換えない。失敗しても H7・SPL・SIM1 には影響しない。"""
import argparse, hashlib, json, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path.insert(0, str(HERE))
import elim as EL
import sim1_view as V

COLS = ["race_id", "予想日時", "競馬場", "R", "レース名", "クラス", "重賞", "芝ダ", "距離", "頭数", "波乱度", "馬番", "馬名", "予想時点人気", "単勝オッズ",
        "H7順位", "SPL順位", "SPL連対率順位", "SPL3着内率順位", "SPL3着内確率", "SIM1順位", "スロー順位", "平均順位", "ハイ順位", "最高", "最低", "SIM1分類", "Q2", "予想4角", "予想上がり順位",
        "単騎逃げ候補", "消去判定", "注意事項", "判定理由", "矛盾"]


def build(D, HS):
    hsr = {r["race_id"]: r for r in (HS or {}).get("races", [])}
    EJ, rows = {}, []
    now = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
    for r in D["races"]:
        if r.get("状態") != "ok" or not r.get("horses"): continue
        p3 = {int(h["馬番"]): h.get("SPL3着内率") for h in (hsr.get(r["race_id"]) or {}).get("horses", [])}
        r = EL.normalize(r, hsr.get(r["race_id"]), D.get("meta"))   # SPL 順位は勝率順（丸める前）
        J = EL.judge_race(r, p3); EJ[r["race_id"]] = J
        hm = {int(h["馬番"]): h for h in r["horses"]}
        for n, x in sorted(J.items()):
            rows.append(dict(race_id=r["race_id"], 予想日時=now, 競馬場=r.get("場"), R=r.get("R"), レース名=r.get("レース名"), クラス=r.get("クラス"),
                             重賞=r.get("重賞"), 芝ダ=r.get("芝ダ"), 距離=r.get("距離"), 頭数=r.get("頭数"), 波乱度=(r.get("波乱度") or {}).get("段階"),
                             馬番=n, 馬名=x["馬名"], 予想時点人気=x["人気"], 単勝オッズ=x["オッズ"], H7順位=x["H7順位"], SPL順位=x["SPL順位"], SPL連対率順位=hm[n].get("SPL連対率順位"), SPL3着内率順位=hm[n].get("SPL3着内率順位"),
                             SPL3着内確率=x["SPL3着内確率"], SIM1順位=x["SIM1順位"], スロー順位=x["スロー順位"], 平均順位=x["平均順位"], ハイ順位=x["ハイ順位"],
                             最高=x["最高"], 最低=x["最低"], SIM1分類=x["型"], Q2=x["Q2"], 予想4角=x["予想4角"], 予想上がり順位=x["予想上がり順位"],
                             単騎逃げ候補=x["単騎逃げ候補"], 消去判定=x["判定"] or "なし", 注意事項=x["注意事項"], 判定理由=x["判定理由"], 矛盾="・".join(x["矛盾"])))
    return EJ, rows, now


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date", required=True)
    ap.add_argument("--sim1-dir"); ap.add_argument("--hs-dir"); ap.add_argument("--out"); a = ap.parse_args()
    sd = Path(a.sim1_dir) if a.sim1_dir else BASE / "results" / a.date / "sim1"
    hd = Path(a.hs_dir) if a.hs_dir else BASE / "results" / a.date / "hs"
    out = Path(a.out) if a.out else sd / "消去判定"
    if not (sd / "races.json").exists(): print(f"{a.date}: SIM1 の記録なし（消去判定は作らない）"); return 0
    if (out / "消去判定.json").exists(): print(f"⚠ {out} は固定済みのため上書きしない"); return 0
    D = json.loads((sd / "races.json").read_text(encoding="utf-8"))
    HS = json.loads((hd / "races.json").read_text(encoding="utf-8")) if (hd / "races.json").exists() else None
    EJ, rows, now = build(D, HS)
    m = D.get("meta", {})
    meta = dict(日付=a.date, 作成時刻=now, テスト=bool(m.get("テスト")), SIM1作成時刻=m.get("作成時刻"), SPLの値=("HS の記録（丸める前）" if HS else "SIM1 の記録（4桁）"),
                規則="SIM1 分類⑥ × SPL 3着内確率: ≦5% 消去候補A / ≦10% 消去候補B / ≦20% 展開注意 / それ以上 展開不利・能力評価あり。⑥以外で ≦5% は SPL低確率（参考）",
                注=m.get("注", ""))
    bad = EL.check(D, EJ)
    if bad: print("⚠ 判定の確認で不合格（記録はするので確認すること）: " + "／".join(bad[:10]))
    meta["確認"] = f"{'不合格 ' + str(len(bad)) + '件' if bad else '合格'}"
    TS = {rid: V.load_tens(a.date, rid, hd) for rid in EJ}
    hsr = {x["race_id"]: x for x in (HS or {}).get("races", [])}
    for r in D["races"]:
        if r["race_id"] in EJ: bad += EL.check_ranks(EL.normalize(r, hsr.get(r["race_id"]), m), TS.get(r["race_id"]))
    if bad: print("⚠ 確認で不合格: " + "／".join(bad[:10]))
    meta["確認"] = f"{'不合格 ' + str(len(bad)) + '件' if bad else '合格'}"
    meta["着順確率"] = f"{sum(1 for v in TS.values() if v)}/{len(EJ)}R（spl_tensor.npz）"
    out.mkdir(parents=True, exist_ok=True)
    js = dict(meta=meta, races={rid: dict(horses={str(k): v for k, v in J.items()}) for rid, J in EJ.items()})
    (out / "消去判定.json").write_text(json.dumps(js, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    import csv
    with open(out / "消去判定.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(rows)
    (out / "report.html").write_text(V.elim_page(D, EJ, HS, TS), encoding="utf-8")
    (out / "sha256.txt").write_text("".join(f"{hashlib.sha256((out / fn).read_bytes()).hexdigest()}  {fn}\n"
                                            for fn in ("消去判定.json", "消去判定.csv", "report.html")), encoding="utf-8")
    cnt = {c: sum(r["消去判定"] == c for r in rows) for c in EL.CATS if c}
    print(f"{a.date}: 消去判定 {len(EJ)}R・{len(rows)}頭 " + "・".join(f"{EL.LABEL[c]} {v}" for c, v in cnt.items() if v) + f" → {out}")
    return 0


if __name__ == "__main__":
    try: sys.exit(main())
    except Exception:
        import traceback; traceback.print_exc(); print("⚠ 消去判定の作成に失敗（H7・SPL・SIM1 には影響なし）"); sys.exit(0)
