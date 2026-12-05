"""
前走「ハイペースで逃げた」馬の次走（2026-12-05）

web調査（SPAIA: 2022年・1800m以上で1000m通過59秒未満の逃げ馬の次走 複勝率34.5%・単回収249%・n=58）から。
「理由のある負け」の6区分（comeback_test / excused_loss_test）に入っていない理由なので、手元データで確認する。
定義は結果を見る前に固定:
  ハイペース = 前走の(前半3F−後半3F)が、同じ芝ダ×距離帯(〜1400/1500-1700/1800-2000/2100〜)の全走で最も前傾な25%
  逃げ       = 前走の最初のコーナー通過が1番手
  潰れた     = 前走6着以下 / 粘った = 5着以内
比較: 前走ハイペース逃げ（全体・潰れた・粘った）と、参考に「前走逃げ・ハイペースでない・6着以下」。
期待値: 人気見込み（頭数帯×人気）と案G見込み（頭数帯×案G順位）。単勝・複勝ROIは実払戻。学習(〜2025/06)/テスト別。
範囲: 全馬 / 案G上位5頭 / 案G上位3頭 / 買い条件内の案G上位5頭。
使い方: python3 analyze/highpace_front_test.py
"""
import json, re, sys
from pathlib import Path
import numpy as np, pandas as pd
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import front_ace_blend_test as FA
import ability_blend_backtest as B
import verify.bet_analysis2 as ba2

TRAIN_END = FA.TRAIN_END


def dband(d):
    return 0 if d <= 1400 else 1 if d <= 1700 else 2 if d <= 2000 else 3


def histories():
    id2name = {}
    for p in (BASE / "cache" / "race_result").glob("*.json"):
        for e in json.loads(p.read_text()).get("entries", []):
            if e.get("horse_id"):
                id2name[e["horse_id"]] = e.get("horse_name", "")
    out = {}
    for p in (BASE / "cache" / "horse_full_history").glob("*.json"):
        nm = id2name.get(p.stem)
        if not nm:
            continue
        rows = []
        for r in json.loads(p.read_text()):
            m = re.match(r"(\d{4})/(\d{2})/(\d{2})", r.get("date_raw", ""))
            dm = re.match(r"^(芝|ダ)(\d+)", r.get("dist_raw", ""))
            pm = re.match(r"^(\d+\.\d)-(\d+\.\d)$", str(r.get("pace", "")))
            if not m or not dm or not str(r.get("pos_raw", "")).isdigit():
                continue
            c1 = str(r.get("corner", "")).split("-")[0]
            rows.append(dict(dt=pd.Timestamp(*map(int, m.groups())), pos=int(r["pos_raw"]),
                             surf=dm.group(1), band=dband(int(dm.group(2))),
                             diff=float(pm.group(1)) - float(pm.group(2)) if pm else np.nan,
                             lead=c1 == "1"))
        out[nm] = sorted(rows, key=lambda x: x["dt"])
    return out


def main():
    df = FA.build()
    u, w = B.fit_util(df, ["v3_c", "rest_sum", "ace"], 0.5)
    df["r"] = pd.Series(-u, index=df.index).groupby(df["rid"]).rank(method="first")
    df["expG3"] = df.groupby(["nbin", "r"], observed=True)["top3"].transform("mean")
    print(f"重み {w}")

    H = histories()
    # ハイペースの基準（芝ダ×距離帯の前傾25%点）。全走から作る（前後半差の分布は時期でほぼ変わらない前提）
    allrows = pd.DataFrame([x for h in H.values() for x in h])
    q = allrows.dropna(subset=["diff"]).groupby(["surf", "band"])["diff"].quantile(0.25).to_dict()
    print("ハイペースの基準（前半3F−後半3F がこれ以下）:", {k: round(v, 1) for k, v in sorted(q.items())})

    prev = []
    for nm, dt in zip(df["馬名"], df["dt"]):
        h = [x for x in H.get(nm, []) if x["dt"] < dt]
        prev.append(h[-1] if h else None)
    df["hp_lead"] = [bool(p) and p["lead"] and not np.isnan(p["diff"]) and p["diff"] <= q[(p["surf"], p["band"])] for p in prev]
    df["lead_nohp"] = [bool(p) and p["lead"] and not np.isnan(p["diff"]) and p["diff"] > q[(p["surf"], p["band"])] for p in prev]
    df["ppos"] = [p["pos"] if p else 0 for p in prev]

    def line(x, lab):
        if len(x) < 30:
            print(f"  {lab:<30} n={len(x):>4}（少数）"); return
        tr, te = x[x.dt < TRAIN_END], x[x.dt >= TRAIN_END]
        dP = lambda y: (y.top3.mean() - y.exp3.mean()) * 100
        dG = lambda y: (y.top3.mean() - y.expG3.mean()) * 100
        y = x[x.has_fk]
        print(f"  {lab:<30} n={len(x):>4} 3着内{x.top3.mean()*100:5.1f}%"
              f" 人気比{dP(x):+5.1f}（{dP(tr):+5.1f}/{dP(te):+5.1f}） 案G比{dG(x):+5.1f}（{dG(tr):+5.1f}/{dG(te):+5.1f}）"
              f" 単勝{x.win.mean():4.0f}%（{tr.win.mean():.0f}/{te.win.mean():.0f}）"
              f" 複勝{y.place.mean():4.0f}%（{y[y.dt<TRAIN_END].place.mean():.0f}/{y[y.dt>=TRAIN_END].place.mean():.0f}・人気期待{y.expP.mean():.0f}%）")

    buy = df["出走頭数"].astype(int).between(10, 13) & (df["クラス"] != "重賞")
    for scope, s in (("全馬", df), ("案G上位5頭", df[df.r <= 5]), ("案G上位3頭", df[df.r <= 3]),
                     ("買い条件内の案G上位5頭", df[buy & (df.r <= 5)])):
        print(f"\n■ {scope}")
        line(s, "（参考）この範囲の全体")
        line(s[s.hp_lead], "前走ハイペース逃げ（全体）")
        line(s[s.hp_lead & (s.ppos >= 6)], "  うち潰れた（6着以下）")
        line(s[s.hp_lead & (s.ppos <= 5)], "  うち粘った（5着以内）")
        line(s[s.lead_nohp & (s.ppos >= 6)], "参考: 逃げ・ハイペースでない・6着以下")


if __name__ == "__main__":
    main()
