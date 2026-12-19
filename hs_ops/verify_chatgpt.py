"""ChatGPT の HS-A / HS-B 集計（第11.5次 再監査用データ・修正後 ALL 変種・購入条件）を既存CSVから軽く再計算して照合する。
  python3 hs_ops/verify_chatgpt.py   → hs_ops/out/verify_chatgpt.csv
返還: 購入額は投資に含め、返還金は払戻に含める（tickets_all の 払戻 は返還込み）。学習・新しいモデルは使わない。"""
from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parents[1]; EX = BASE / "research" / "next_gen" / "v115" / "export"
OUT = Path(__file__).resolve().parent / "out"; OUT.mkdir(exist_ok=True)


def main():
    T = pd.read_csv(EX / "tickets_all.csv", dtype={"race_id": str})
    S = pd.read_csv(EX / "model_scores.csv", dtype={"race_id": str}, usecols=["race_id", "馬番", "p1:SPL", "変種"])
    T = T[(T.変種 == "ALL") & (T.B == True)]
    S = S[S.変種 == "ALL"]
    spl1 = S.sort_values(["race_id", "p1:SPL", "馬番"], ascending=[True, False, True]).groupby("race_id").馬番.first()   # SPL 勝率1位（同率は馬番の小さい方）
    H = T[T.model == "H7"].set_index("race_id")
    h7ax = H.順.str.split(",").str[0].astype(int)
    agree = (h7ax == spl1.reindex(h7ax.index)).rename("一致")
    W = {"G0純粋": T[T.model == "G0"], "G0人気入替あり": T[T.model == "G0入替"], "H7通常6点": T[T.model == "H7"],
         "HS-A": T[(T.model == "H7") & T.race_id.map(agree)], "HS-B": T[(T.model == "F3") & T.race_id.map(agree) & (T.点数 > 0)]}
    rows = []
    for k, d in W.items():
        top3 = d.nlargest(3, "払戻")
        r = dict(方式=k, R=len(d), 的中=int(d.当たり.sum()), 的中率=round(d.当たり.mean() * 100, 1), 投資=int(d.投資.sum()), 払戻=int(d.払戻.sum()),
                 収支=int(d.払戻.sum() - d.投資.sum()), ROI=round(d.払戻.sum() / d.投資.sum() * 100, 1),
                 高配当上位3R除外ROI=round((d.払戻.sum() - top3.払戻.sum()) / (d.投資.sum() - top3.投資.sum()) * 100, 1))
        for p in ("選定", "評価", "実戦"):
            e = d[d.per == p]; r[f"ROI_{p}"] = round(e.払戻.sum() / e.投資.sum() * 100, 1) if len(e) else None; r[f"R_{p}"] = len(e)
        rows.append(r)
    R = pd.DataFrame(rows); R.to_csv(OUT / "verify_chatgpt.csv", index=False, encoding="utf-8-sig")
    print(R.to_string(index=False))
    print(f"\nHS-A の対象 {int(agree.sum())}R / 購入条件 {len(agree)}R・HS-B で独自0点の見送り {int(((T.model=='F3') & T.race_id.map(agree) & (T.点数==0)).sum())}R")


if __name__ == "__main__":
    main()
