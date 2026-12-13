"""第1章 集計修正の完全性確認 → out/audit2.md"""
import json, pickle, subprocess
import numpy as np, pandas as pd
import core as K
import common as C

L = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); L.append(s)


def main():
    rs = K.races()
    buy = [r for r in rs if C.buy_cond(r)]
    p("# 第1章 集計修正の完全性確認\n")
    # (1) 57.2% と A+B+C
    t3 = [r for r in buy if r["fin"][0] <= 3]
    p(f"## 1. 軸の3着内率 {len(t3)/len(buy)*100:.1f}%（{len(t3)}R）と 分類A+B+C 305R の差")
    odd = []
    for r in t3:
        P = r["nums"]; rank = {h: i + 1 for i, h in enumerate(P)}
        top = [P[i] for i in range(r["n"]) if r["fin"][i] <= 3]
        in25 = sum(1 for h in top if 2 <= rank[h] <= 5)
        pay = C.pay_of(r, "trio", C.trio_axis(P[0], P[1:5]))
        if pay == 0 and in25 >= 2:
            odd.append((r["rid"], r["day"], len(top), [int(x) for x in sorted(r["fin"][r["fin"] <= 3])], [(sorted(c), a) for c, a in r["pay_trio"]]))
    p(f"- 軸が3着内で、2〜5位から2頭以上が3着内なのに払戻0のレース: {len(odd)}R（前回の分類ではFに入っていた）")
    for o in odd:
        p(f"  - {o[1]} {o[0]}: 3着内の頭数 {o[2]}（着順 {o[3]}）・三連複払戻 {o[4]}")
    p("- 原因: 3着同着で3着内が4頭になり、払戻の組が「軸＋2〜5位の2頭」と一致しないケース（買った組の外の同着組で決着）。"
      "前回の分類は「2〜5位から何頭」で数えたため、的中でもB/Cでもない F に落ちた。分類のずれで、成績の計算には影響しない。")

    # (2) 発走時刻順
    p("\n## 2. 集計順序（発走時刻順か）")
    old = C.ledger([dict(day=r["day"], month=r["month"], dt=r["dt"], period=r["period"], n=r["n"], inv=600,
                         pay=C.pay_of(r, "trio", C.trio_axis(r["nums"][0], r["nums"][1:5])), rid=r["rid"]) for r in buy])
    new = K.run(rs, C.G0_trio, C.buy_cond)
    same_day = old.groupby("day").size()
    p(f"- 前回の並べ方: 日付だけで並べ替え（同じ日の中の順序は並べ替え処理任せ・安定ソートでない）。同じ日に複数の買い条件レースがある日 {int((same_day>1).sum())}日 / 全{len(same_day)}日")
    mo, mn = C.metrics(old), C.metrics(new)
    p(f"- 今回: 日付→発走時刻（race_result の start_time）→race_id の順に安定ソート。発走時刻の欠損 {sum(r['start']=='99:99' for r in rs)}R")
    p(f"- 三連複1軸6点の 最長連敗 {mo['最長連敗']} → {mn['最長連敗']} ／ 最大DD {mo['最大DD']:,.0f} → {mn['最大DD']:,.0f}円（的中率・ROIは並び順で変わらない）")

    # (3) 統合案の最大DD とグラフ
    p("\n## 3. 統合案の最大DD とグラフ表示の差")
    p("- 前回のドローダウン図の右端のラベルは「最後のレース時点の落ち込み」を表示しており、表の「最大DD（期間中で最も深い落ち込み）」と別の値だった"
      "（例: H+I 表 20,470円 / 図のラベル 1.0万円）。今回のグラフは表と同じ ledger から作り、ラベルも最大DDを表示する。")

    # (4) 同着・取消・返還・欠損
    p("\n## 4. 同着・取消・返還・欠損払戻")
    nan_r = [r for r in buy if np.isnan(r["fin"]).any()]
    nan_top5 = [r for r in nan_r if np.isnan(r["fin"][:5]).any()]
    dead3 = [r for r in buy if (r["fin"] <= 3).sum() > 3]
    dead1 = [r for r in buy if (r["fin"] == 1).sum() > 1]
    multi = [r for r in buy if len(r["pay_trio"]) > 1]
    p(f"- 着順が無い馬（取消・除外・中止）を含むレース: {len(nan_r)}R。うち案G上位5頭に含まれるもの: {len(nan_top5)}R")
    for r in nan_top5:
        i = [k for k in range(5) if np.isnan(r["fin"][k])]
        p(f"  - {r['day']} {r['rid']}: 案G{[k+1 for k in i]}位の {[r['nums'][k] for k in i]}番に着順なし")
    p("  - 取消・除外の馬を含む組は返還されるが、検証では「外れ（払戻0）・投資は満額」で数えている（保守的＝実際より少し不利）。"
      "採点済みCSVに取消馬が残るかはデータ次第で、件数が少ないため結果への影響は小さい。")
    p(f"- 3着内が4頭以上（3着同着）: {len(dead3)}R、1着同着: {len(dead1)}R、三連複の払戻が2組以上: {len(multi)}R。払戻は払戻表の組をそのまま照合しており、同着の複数組はどちらに当たっても払戻を数える。")
    p("- 単勝は払戻表でなく 単勝オッズ×100 で計算している（1着同着のときは実際の払戻と異なりうる。該当 " + str(len(dead1)) + "R）。")
    au = C.build_races(mode="fixed")["audit"]
    p(f"- 払戻の欠損で除外: {au.get('除外: 三連複/馬連/ワイドの払戻欠損', 0)}R、race_id対応なし: {au.get('除外: race_id対応なし', 0)}R、8頭未満: {au.get('除外: 8頭未満', 0)}R（2勝以上 1950R 中）")
    p(f"- 複勝の払戻データが無い（または読めない）買い条件レース: {sum(r['pay_fuku'] is None for r in buy)}R（複勝ROIはこれを除いて計算）")

    # (5) WF の将来情報
    p("\n## 5. 学習期間内WF の将来情報の混入")
    p("- **見つかった混入**: 前回は案Gの重み（v3・能力以外・巧者の3つ）を学習期間全体（〜2025-06）で推定しており、学習期間内の fold 評価（2025-01〜06）でも"
      "評価対象の期間を含めて推定した重みを使っていた。案I の fold 評価・閾値選択と、案K の閾値選択がこの影響を受ける（テスト期間の評価は影響なし）。")
    M = json.loads((K.OUT / "models.json").read_text())
    for a, b in K.BLOCKS:
        u_of, w = K.refit_u(rs, a)
        ch = sum(1 for r in rs if a <= r["dt"] < b and int(np.argmax(u_of[r["rid"]])) != 0)
        nn = sum(1 for r in rs if a <= r["dt"] < b)
        p(f"  - 区切り {a.date()}（その前のデータだけで推定）: 重み {np.round(w,3).tolist()}（全体推定は {list(C.build_races(mode='fixed')['weights'].values())}）、"
          f"評価区間 {nn}R のうち予想1位が入れ替わるレース {ch}R")
    p("- **今回の対応**: 学習期間を四半期で区切り（2024-10〜12 / 2025-01〜03 / 2025-04〜06）、各区切りの評価には"
      "その前のデータだけで推定した 案Gの重み・案I・案M・案N3・γ を使う（時系列OOF）。最初の区間（2024-06〜09）は評価に使わない。"
      "テスト期間は本番と同じ重み・学習期間全体で推定したモデル。")
    p("- 過去走の特徴量（horse_full_history）はレース日より前の走だけを使っており、混入はない。能力指数θもレース日時点の値。")

    # (6) 既存ツールの修正対象
    p("\n## 6. 既存の検証ツールの修正対象（本番の予想処理は対象外）")
    grp = subprocess.run("grep -rl 'groupby(\\[\"日付\", \"レース名\"\\])' analyze verify", shell=True, capture_output=True, text=True, cwd=C.BASE).stdout.split()
    pay = subprocess.run("grep -rl 'parse_horse_nums\\|get_payout' analyze verify --include=*.py", shell=True, capture_output=True, text=True, cwd=C.BASE).stdout.split()
    p("| ファイル | (日付,レース名)で集計 | 払戻の読み取り（parse_horse_nums/get_payout） |")
    p("|---|---|---|")
    for f in sorted(set(grp) | set(pay)):
        p(f"| `{f}` | {'○' if f in grp else ''} | {'○' if f in pay else ''} |")
    p("\n- 中心は `verify/bet_analysis2.py`（`load_races` の集計キーと `parse_horse_nums` の区切り方）。ここを直せば大半の analyze スクリプトが直る。")
    p("- 本番側: `plan_d.py`（能力指数）は `analyze/ability_index.load_races`（race_id 単位）を使っており影響なし。"
      "`tools/update_race_log.py` / `record_bet.py` は独自の `load_races(day)`（予想CSV単位）で影響なし。")
    (K.OUT / "audit2.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
