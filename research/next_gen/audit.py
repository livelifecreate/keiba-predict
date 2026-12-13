"""
第3章 ベースライン監査: 資料（2026-12-13）の数値の再現と、資料上の差異の原因調査
出力: out/audit.md, out/audit_*.csv
使い方: python3 audit.py
"""
import csv, glob, json, re
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def fav_idx(r):
    w = np.where(r["pop"] == 1)[0]
    return int(w[0]) if len(w) == 1 else None


def base_bets(r, swap=True):
    P = r["nums"]; fi = fav_idx(r)
    rel = P[1:5]
    if swap and fi is not None and fi >= 5:
        rel = P[1:4] + [P[fi]]
    return dict(trio=C.trio_axis(P[0], rel), uma=C.box2(P[:5]), tan={P[0]})


def run(races, label):
    rows = {k: [] for k in ("trio", "trio_noswap", "uma", "tan", "fuku", "wide")}
    for r in races:
        if not C.buy_cond(r):
            continue
        b, b0 = base_bets(r, True), base_bets(r, False)
        base = dict(day=r["day"], month=r["month"], dt=r["dt"], period=r["period"], n=r["n"])
        rows["trio"].append({**base, "inv": 600, "pay": C.pay_of(r, "trio", b["trio"])})
        rows["trio_noswap"].append({**base, "inv": 600, "pay": C.pay_of(r, "trio", b0["trio"])})
        rows["uma"].append({**base, "inv": 1000, "pay": C.pay_of(r, "uma", b["uma"])})
        rows["tan"].append({**base, "inv": 100, "pay": C.pay_of(r, "tan", b["tan"])})
        rows["fuku"].append({**base, "inv": 100, "pay": C.pay_of(r, "fuku", b["tan"]) or 0})
        rows["wide"].append({**base, "inv": 1000, "pay": C.pay_of(r, "wide", b["uma"])})
    p(f"\n### {label}")
    p("| 買い方 | R | 的中率 | ROI | 学習 | テスト | 除3 | 最長連敗 | 最大DD |")
    p("|---|---|---|---|---|---|---|---|---|")
    out = {}
    for k, lab in (("trio", "三連複1軸6点（1番人気入替あり・確定人気）"), ("trio_noswap", "三連複1軸6点（入替なし）"),
                   ("uma", "馬連5頭BOX"), ("tan", "単勝1位"), ("fuku", "複勝1位"), ("wide", "ワイド5頭BOX")):
        m = C.metrics(C.ledger(rows[k]))
        out[k] = m
        p(f"| {lab} | {m['R']} | {m['的中率']:.1f}% | {m['ROI']:.0f}% | {m['ROI_train']:.0f}% | {m['ROI_test']:.0f}% | {m['除3ROI']:.0f}% | {m['最長連敗']} | {m['最大DD']:,.0f}円 |")
    return out


def main():
    leg = C.build_races(mode="legacy"); fix = C.build_races(mode="fixed")
    p("# データ品質監査レポート（第3章）")
    p(f"\n案Gの重み（学習〜2025/06・再推定で一致を確認）: {leg['weights']}")
    p("\n## 1. 集計母数（1950R と 1642R の差）")
    p(f"- バックテスト入力（採点済みCSV）の2勝以上のレース: {leg['n_df_races']}R（2024-06-15〜2026-09-13）")
    p(f"- 旧集計（日付＋レース名でまとめる）: {leg['audit']}")
    p(f"- 修正版（race_id 単位）: {fix['audit']}")
    p("- **原因: 既存の集計は (日付, レース名) をレースの識別子にしていたため、同じ日に別場・別Rで同名のレース（例: 3歳以上2勝クラス）が"
      "1つにまとめられ『馬番重複』で除外されていた（103キー・270R）。払戻の対応表（verify/bet_analysis2.load_races）も同じキーのため、"
      "衝突したレースは払戻の取り違えも起こり得る（除外されていたので成績には混入していない）。**")
    p(f"- 修正版の買い条件R: {sum(C.buy_cond(r) for r in fix['races'])}R（旧 446R）")

    p("\n## 2. ベースライン再現")
    o_leg = run(leg["races"], "旧集計（資料と同じ方法）")
    o_fix = run(fix["races"], "修正版（race_id 単位・以後の比較の基準）")
    p("\n### 払戻の読み取りの修正（修正版のみ適用）")
    p("- 払戻データは馬番が連結された文字列（例 '9118'）。既存の読み取り（verify/bet_analysis2.parse_horse_nums）は区切り方の候補の最初を採るため、"
      "'9-11-8' を '9-1-18' と読むことがあった。修正版は実際の着順と矛盾しない区切り方を選ぶ。")
    for k, v in sorted(fix["parse_log"].items()):
        p(f"  - {k}: {v}R")
    p("- 影響: ワイド・複勝・三連単の過去の検証値（CLAUDE.md・資料のワイド/複勝/三連単マルチ）は誤読を含む。三連複・馬連・単勝はほぼ影響なし。")
    p("\n資料の値: 三連複1軸6点 23.8% / 130%（学習102・テスト148・除3 88%）、馬連5頭BOX 50.2% / 114%、単勝1位 29.1% / 108%。")

    p("\n## 3. 資料上の差異")
    rs = [r for r in leg["races"] if C.buy_cond(r)]
    # (a) 3着内率 vs 複勝的中率
    t3 = [r["fin"][0] <= 3 for r in rs]
    fk = [(r["pay_fuku"] or {}).get(r["nums"][0], 0) > 0 for r in rs]
    diff = [(r["key"], r["rid"], r["nums"][0], r["fin"][0], r["pay_fuku"]) for r, a, b in zip(rs, t3, fk) if a != b]
    p(f"\n### (a) 予想1位の3着内率 {np.mean(t3)*100:.1f}% と 複勝的中率 {np.mean(fk)*100:.1f}% の差（{len(diff)}R）")
    cats = {"複勝払戻データなし": 0, "払戻に馬番なし（着順は3着内）": 0, "その他": 0}
    for key, rid, h, f, pf in diff:
        if pf is None: cats["複勝払戻データなし"] += 1
        elif f <= 3 and h not in pf: cats["払戻に馬番なし（着順は3着内）"] += 1
        else: cats["その他"] += 1
    p(f"- 内訳: {cats}")
    p("- 原因: 複勝の払戻の馬番の読み違い（例 '9118' を 9-1-18 と読む）。修正版では起きない（修正版の複勝的中率 57.2%）。")
    ex = [d for d in diff][:8]
    for key, rid, h, f, pf in ex:
        p(f"  - {key} {rid} 予想1位{h}番 着順{f:.0f} 複勝払戻{pf}")
    # (b) 三連複 vs 三連単マルチ
    p("\n### (b) 三連複1軸6点 23.8% と 三連単1位軸マルチ 21.5% の差")
    n_tr = n_mu = 0; miss = []
    for r in rs:
        P = r["nums"]
        b0 = C.trio_axis(P[0], P[1:5])
        h_tr = C.pay_of(r, "trio", b0) > 0
        h_mu = r["pay_tri3"] is not None and any(P[0] in c and set(c) <= set(P[:5]) for c, a in r["pay_tri3"])
        n_tr += h_tr; n_mu += h_mu
        if h_tr != h_mu:
            miss.append((r["key"], r["rid"], r["pay_tri3"], r["pay_trio"]))
    p(f"- 入替なしの三連複 {n_tr}R（{n_tr/len(rs)*100:.1f}%）/ 三連単マルチ {n_mu}R（{n_mu/len(rs)*100:.1f}%）。資料の三連複23.8%は入替あり、マルチ21.5%は入替なしで、まず定義が違う。")
    p(f"- 入替なし同士でも {len(miss)}R 食い違う。例:")
    for m in miss[:8]:
        p(f"  - {m[0]} {m[1]} 三連単払戻={m[2]} 三連複払戻={m[3]}")
    # (c) 連敗
    p(f"\n### (c) 最長連敗 25 と 26 の差")
    p(f"- 入替あり {o_leg['trio']['最長連敗']}R / 入替なし {o_leg['trio_noswap']['最長連敗']}R。資料の表（25）は入替あり、CLAUDE.md の過去の記載（26）は入替前の値。")

    # (d) 実戦 58R と 54R
    p("\n### (d) 実戦 58R と 回収率の算出 54R の差")
    day = None; rows = []
    for line in open(C.BASE / "RACE_LOG.md", encoding="utf-8"):
        m = re.match(r"## (\d{4}-\d{2}-\d{2})", line)
        if m: day = m.group(1); continue
        c = [x.strip() for x in line.split("|")]
        if day and len(c) > 11 and c[2].isdigit() and "★買い" in c[5] and re.findall(r"(\d+)番", c[8]):
            rows.append((day, c[1], int(c[2]), c[3]))
    rid = {}
    for f in glob.glob(str(C.BASE / "results" / "2026-*" / "*" / "score_*.csv")):
        mm = re.search(r"_(\d+)R_", f)
        if not mm: continue
        rr = list(csv.reader(open(f, encoding="utf-8-sig")))
        rid[(Path(f).parts[-3], Path(f).parts[-2], int(mm.group(1)))] = next((x[2] for x in rr if x and x[0] == "■レース情報" and len(x) > 2), "")
    nos = []
    for k in rows:
        r_ = rid.get(k[:3], "")
        st = [json.loads(x.read_text()).get("status") for x in sorted((C.BASE / "cache/odds_snapshots" / r_).glob("*.json"))] if r_ else []
        if "result" not in st:
            nos.append((k, r_, st))
    p(f"- 実戦の買いサイン {len(rows)}R のうち、確定オッズの記録が無いのは {len(nos)}R:")
    for k, r_, st in nos:
        p(f"  - {k[0]} {k[1]}{k[2]}R {k[3]} race_id={r_} 記録={st or 'なし'}")
    p("- 原因: オッズの記録（odds_snapshot.py）は予想時と結果記録時に取る。開始前の日・記録失敗の日は確定オッズが無く、払戻を計算できない。"
      "RACE_LOG の的中判定（◎）は着順と上位5頭だけで行うので 58R 全部ある。")

    # (e) 12/12 仕様変更の適用レース
    p("\n### (e) 1番人気入れ替え（2026-12-12 導入）が実際に適用されたレース")
    sw = []
    for f in sorted(glob.glob(str(C.BASE / "results" / "2026-*" / "*" / "score_*.csv"))):
        for row in csv.reader(open(f, encoding="utf-8-sig")):
            if row and row[0] == "■三連複1軸-相手" and len(row) > 2 and "入替" in row[2]:
                sw.append((Path(f).parts[-3], Path(f).name, row[2]))
    p(f"- 入替の表示があるCSV: {len(sw)}件")
    for s in sw:
        p(f"  - {s[0]} {s[1]}: {s[2]}")
    p("- 入替のコードが入ったのは 2026-12-12 夜。最初に効くのは 12/13（日）の予想（前夜の試行と 10:00 の自動実行）。"
      "12/12 以前の RACE_LOG・実戦成績はすべて入替なし。")
    (C.OUT / "audit.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
