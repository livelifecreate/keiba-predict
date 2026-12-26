"""消去候補の結果照合と累積集計（レース後・sim1_score.py の後に実行）。予想時の記録（消去判定/）は書き換えない。

  python3 hs_ops/elim_score.py --date 2026-12-27     照合（結果は sim1_score.py が保存した results/{日付}/sim1/結果/{race_id}.json）
  python3 hs_ops/elim_score.py --summary             全日の集計だけ作り直す
出力
  results/{日付}/sim1/消去判定/照合_馬.csv    馬ごと（着順・1〜3着/着外・実際の4角・上がり順位・ペース・馬場・3着内に来た候補の原因の分類）
  results/elim_summary.json                   規則 D1〜D6 の累積（全レース版・候補ありレース版・条件別）
テスト扱いの日（発走後に作った記録）は集計に入れない。取消・除外・競走中止・同着は別に数える（取消・除外は率から外す・中止は着外）。"""
import argparse, hashlib, json, sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
RULES = {"D1 消去候補Aのみ": ("消去候補A",), "D2 A+B": ("消去候補A", "消去候補B"), "D3 A+B+展開注意": ("消去候補A", "消去候補B", "展開注意"),
         "D4 SPL 3着内 ≦5%（分類を問わない）": "p5", "D5 SPL 3着内 ≦10%（分類を問わない）": "p10", "D6 SIM1 ⑥ すべて": "t6"}
PACE = {"S": "スロー", "M": "平均", "H": "ハイ"}
SMALL = 30   # これ未満のレース数は「参考」


def verify(d):
    for line in (d / "sha256.txt").read_text().splitlines():
        h, fn = line.split("  ")
        if hashlib.sha256((d / fn).read_bytes()).hexdigest() != h: return fn
    return None


def cause(x):
    """3着内に来た候補の原因の一次分類（Python の規則。主分類と該当した全分類）"""
    f = []
    note = f"{x.get('注意事項') or ''}{x.get('判定理由') or ''}"
    if "初条件など" in str(x.get("判定理由")): f.append("初条件")
    if any(k in note for k in ("昇級", "キャリア", "少戦績", "出走数", "データ不足")): f.append("昇級・成長・少戦績")
    if str(x.get("実際の馬場"))[:1] in ("稍", "重", "不"): f.append("馬場適性")
    a4, p4 = pd.to_numeric(x.get("実際4角"), errors="coerce"), pd.to_numeric(x.get("予想4角"), errors="coerce")
    au, pu = pd.to_numeric(x.get("実際上がり順位"), errors="coerce"), pd.to_numeric(x.get("予想上がり順位"), errors="coerce")
    if pd.notna(a4) and pd.notna(p4) and p4 - a4 >= 4: f.append("位置取り予測誤り")
    if pd.notna(au) and pd.notna(pu) and au <= 3 and pu - au >= 3: f.append("上がり能力過小評価")
    ap = x.get("実際のペース"); pp = x.get("予想ペース")
    if ap and pp and ap != pp: f.append("ペース予測誤り")
    if not f:
        if pd.isna(a4) and pd.isna(au): return "原因不明", ""
        f.append("基礎能力過小評価" if (pd.notna(a4) and pd.notna(p4) and abs(p4 - a4) < 4) else "その他")
    order = ["初条件", "昇級・成長・少戦績", "馬場適性", "位置取り予測誤り", "上がり能力過小評価", "ペース予測誤り", "基礎能力過小評価", "その他"]
    f.sort(key=order.index)
    return f[0], "・".join(f)


def score(d):
    ed = BASE / "results" / d / "sim1" / "消去判定"; rd = BASE / "results" / d / "sim1" / "結果"
    if not (ed / "消去判定.json").exists(): print(f"{d}: 消去判定の記録なし"); return 0
    bad = verify(ed)
    if bad: print(f"⚠ {bad} が固定後に変わっているため照合しない"); return 1
    EJ = json.loads((ed / "消去判定.json").read_text(encoding="utf-8"))
    S = json.loads((BASE / "results" / d / "sim1" / "races.json").read_text(encoding="utf-8"))
    SR = {r["race_id"]: r for r in S["races"]}
    rows, miss = [], []
    for rid, x in EJ["races"].items():
        p = rd / f"{rid}.json"
        if not p.exists(): miss.append(rid); continue
        R = json.loads(p.read_text(encoding="utf-8")); E = {int(e["num"]): e for e in R.get("entries", [])}
        fins = [int(e["fin"]) for e in E.values() if str(e["fin"]).isdigit()]
        r = SR.get(rid, {})
        for k, h in x["horses"].items():
            n = int(k); e = E.get(n, {}); fr = str(e.get("fin", "")); fi = int(fr) if fr.isdigit() else None
            st = "完走" if fi else ("中止" if "中" in fr else "取消・除外" if fr else "結果なし")
            y = dict(日付=d, race_id=rid, 競馬場=r.get("場"), R=r.get("R"), レース名=r.get("レース名"), クラス=r.get("クラス"), 重賞=r.get("重賞"),
                     芝ダ=r.get("芝ダ"), 頭数=r.get("頭数"), 波乱度=(r.get("波乱度") or {}).get("段階"), 馬番=n, 馬名=h["馬名"], 消去判定=h["判定"] or "なし",
                     SPL3着内確率=h["SPL3着内確率"], 型=h["型"], 予想4角=h["予想4角"], 予想上がり順位=h["予想上がり順位"],
                     予想ペース=(r.get("ペース") or {}).get("想定"), 注意事項=h["注意事項"], 判定理由=h["判定理由"],
                     着順=fi, 状態=st, 同着=bool(fi and fins.count(fi) > 1), 結果区分=("1着" if fi == 1 else "2着" if fi == 2 else "3着" if fi == 3 else "着外"),
                     実際4角=(e.get("corners") or {}).get("4コーナー"), 実際上がり順位=e.get("l3_rank"), 実際のペース=PACE.get(R.get("pace_cls"), ""),
                     実際の馬場=R.get("track", ""))
            y["原因の分類"], y["該当した分類"] = cause(y) if (h["判定"] in ("消去候補A", "消去候補B", "展開注意") and fi and fi <= 3) else ("", "")
            rows.append(y)
    if not rows: print(f"{d}: 結果がまだ無いため照合しない（sim1_score.py の後に実行）"); return 0
    pd.DataFrame(rows).to_csv(ed / "照合_馬.csv", index=False, encoding="utf-8-sig")
    print(f"{d}: 消去判定の照合 {len(EJ['races']) - len(miss)}/{len(EJ['races'])}R" + (f"・結果なし {miss}" if miss else ""))
    return 0


def _pick(H, rule):
    if rule == "p5": return pd.to_numeric(H.SPL3着内確率, errors="coerce") <= 0.05
    if rule == "p10": return pd.to_numeric(H.SPL3着内確率, errors="coerce") <= 0.10
    if rule == "t6": return H.型 == "⑥複数の展開で厳しい"
    return H.消去判定.isin(rule)


def stats(H, rule):
    H = H[H.状態 != "取消・除外"]
    if H.empty: return dict(対象R=0)
    H = H.assign(候補=_pick(H, rule).values)
    per = []
    for rid, g in H.groupby("race_id"):
        c = g[g.候補]; f = pd.to_numeric(g.着順, errors="coerce")
        top = lambda k: set(g[f <= k].馬番)
        cs = set(c.馬番)
        per.append(dict(候補=len(cs), 残存=len(g) - len(cs), 勝=not (top(1) & cs), 連=not (top(2) & cs), 複=not (top(3) & cs),
                        複内=len(top(3) & cs)))
    P = pd.DataFrame(per); C = H[H.候補]; fc = pd.to_numeric(C.着順, errors="coerce")
    rate = lambda m: f"{m.mean() * 100:.1f}%" if len(C) else "—"
    def part(P):
        if P.empty: return dict(R数=0)
        return dict(R数=len(P), 平均消去頭数=round(P.候補.mean(), 2), 平均残存頭数=round(P.残存.mean(), 2),
                    勝ち馬残存率=f"{P.勝.mean() * 100:.1f}%", 一二着全頭残存率=f"{P.連.mean() * 100:.1f}%", 一二三着全頭残存率=f"{P.複.mean() * 100:.1f}%",
                    **{"候補が3着内に1頭のR": int((P.複内 == 1).sum()), "2頭のR": int((P.複内 == 2).sum()), "3頭のR": int((P.複内 == 3).sum())})
    n = int(P.shape[0])
    return dict(対象R=n, 候補ありR=int((P.候補 > 0).sum()), 候補頭数=len(C), 候補の勝率=rate(fc == 1), 連対率=rate(fc <= 2), 三着内率=rate(fc <= 3),
                着外率=rate(~(fc <= 3)), 全レース版=part(P), 候補ありレース版=part(P[P.候補 > 0]), 参考=n < SMALL)


def summary(include_test=False, path=None):
    HH, days, test = [], [], []
    for ed in sorted((BASE / "results").glob("*/sim1/消去判定")):
        if not (ed / "照合_馬.csv").exists(): continue
        m = json.loads((ed / "消去判定.json").read_text(encoding="utf-8"))["meta"]
        if m.get("テスト") and not include_test: test.append(ed.parents[1].name); continue
        days.append(ed.parents[1].name); HH.append(pd.read_csv(ed / "照合_馬.csv", dtype={"race_id": str}))
    out = dict(期間=f"{days[0]}〜{days[-1]}" if days else "記録なし", 日数=len(days), 除外した日=test,
               注=f"発走前に固定した消去判定だけを集計。レース数 {SMALL} 未満は「参考」。取消・除外は率から外し、競走中止は着外として数える。", 規則={}, 条件別={}, 別記録={})
    if HH:
        H = pd.concat(HH)
        H["頭数帯"] = pd.cut(pd.to_numeric(H.頭数, errors="coerce"), [0, 9, 13, 15, 16, 17, 18], labels=["〜9頭", "10〜13頭", "14〜15頭", "16頭", "17頭", "18頭"]).astype(str)
        g = H.レース名.fillna("").astype(str) + H.クラス.fillna("").astype(str)
        H["格"] = [("G1" if "GI" in s and "GII" not in s else "G2" if "GII" in s and "GIII" not in s else "G3" if "GIII" in s else "重賞") if b else "非重賞"
                  for s, b in zip(g, H.重賞.astype(str).isin(["True", "true", "1"]))]
        H["馬場"] = H.実際の馬場.fillna("").astype(str).str[:1].map({"良": "良", "稍": "稍重", "重": "重", "不": "不良"}).fillna("不明")
        for k, rule in RULES.items(): out["規則"][k] = stats(H, rule)
        conds = [("全", H)]
        conds += [("重賞", H[H.格 != "非重賞"])] + [(x, H[H.格 == x]) for x in ("G1", "G2", "G3", "非重賞")]
        conds += [(x, H[H.芝ダ == x]) for x in ("芝", "ダ")] + [(x, H[H.馬場 == x]) for x in ("良", "稍重", "重", "不良")]
        conds += [(x, H[H.頭数帯 == x]) for x in ("10〜13頭", "14〜15頭", "16頭", "17頭", "18頭")] + [(x, H[H.波乱度 == x]) for x in ("低波乱", "中波乱", "高波乱")]
        for lab, x in conds: out["条件別"][lab] = {k: stats(x, r) for k, r in RULES.items()}
        out["別記録"] = dict(取消・除外=int((H.状態 == "取消・除外").sum()), 競走中止=int((H.状態 == "中止").sum()), 同着の馬=int(H.同着.sum()),
                          結果なし=int((H.状態 == "結果なし").sum()))
        hit = H[H.原因の分類.fillna("") != ""]
        out["3着内に来た候補の原因"] = hit.原因の分類.value_counts().to_dict()
        out["3着内に来た候補"] = hit[["日付", "race_id", "レース名", "馬番", "馬名", "消去判定", "着順", "原因の分類", "該当した分類"]].to_dict("records")
    p = path or BASE / "results" / "elim_summary.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"消去判定の集計 → {p}（{len(days)}日）")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date"); ap.add_argument("--summary", action="store_true")
    ap.add_argument("--check-summary", help="動作確認用: テスト扱いの日も含めた集計をこのパスに書く（本番の集計は変えない）"); a = ap.parse_args()
    rc = score(a.date) if a.date else 0
    if a.check_summary: summary(True, Path(a.check_summary)); return rc
    summary(); return rc


if __name__ == "__main__":
    try: sys.exit(main())
    except Exception:
        import traceback; traceback.print_exc(); print("⚠ 消去判定の照合に失敗（H7・SPL・SIM1 の照合には影響なし）"); sys.exit(0)
