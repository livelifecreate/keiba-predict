"""第2次検証のレポート（HTML＋PDF）。グラフは表と同じCSV・ledgerから作る。 → out/第2次検証レポート.pdf"""
import html, json, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import core as K
import common as C
from report import md2html            # 前回の Markdown→HTML 変換をそのまま使う

INK, INK2, GRID = "#1f1f1e", "#5f5e58", "#e4e3de"
COL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
esc = html.escape


def svg_open(w, h, title):
    return [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{esc(title)}">',
            f'<text x="0" y="16" font-size="13" font-weight="600" fill="{INK}">{esc(title)}</text>']


def legend(s, items, x, y):
    for k, (name, c) in enumerate(items):
        s.append(f'<rect x="{x + k*170}" y="{y-9}" width="10" height="10" rx="2" fill="{c}"/>'
                 f'<text x="{x + k*170 + 15}" y="{y}" font-size="10.5" fill="{INK}">{esc(name)}</text>')


def bars(groups, series, title, w=760, h=280, ymax=None, ref=None, fmt="{:.0f}%"):
    """groups: 横軸のラベル / series: [(名前, 値のリスト, 色)]"""
    pl, pr, pt, pb = 50, 10, 46, 30
    vals = [v for _, vs, _ in series for v in vs if not np.isnan(v)]
    top = ymax or max(vals) * 1.12
    Y = lambda v: pt + (1 - min(v, top) / top) * (h - pt - pb)
    s = svg_open(w, h, title); legend(s, [(n, c) for n, _, c in series], pl, 34)
    step = 10 ** np.floor(np.log10(top / 4)); step *= 2 if top / step > 8 else 1
    for t in np.arange(0, top, step):
        s.append(f'<line x1="{pl}" x2="{w-pr}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID}"/>'
                 f'<text x="{pl-6}" y="{Y(t)+4:.1f}" font-size="10" text-anchor="end" fill="{INK2}">{fmt.format(t)}</text>')
    if ref is not None:
        s.append(f'<line x1="{pl}" x2="{w-pr}" y1="{Y(ref):.1f}" y2="{Y(ref):.1f}" stroke="{INK}" stroke-dasharray="4 3"/>'
                 f'<text x="{pl+4}" y="{Y(ref)-4:.1f}" font-size="10" fill="{INK}">{fmt.format(ref)}</text>')
    gw = (w - pl - pr) / len(groups); bw = min(28, (gw - 12) / len(series))
    for i, g in enumerate(groups):
        x0 = pl + i * gw + (gw - bw * len(series) - 2 * (len(series) - 1)) / 2
        for j, (n, vs, c) in enumerate(series):
            v = vs[i]
            if np.isnan(v): continue
            x = x0 + j * (bw + 2); y = Y(v)
            s.append(f'<path d="M{x:.1f},{Y(0):.1f} V{y+4:.1f} q0,-4 4,-4 h{bw-8:.1f} q4,0 4,4 V{Y(0):.1f} Z" fill="{c}"><title>{esc(g)} {esc(n)}: {fmt.format(v)}</title></path>')
            lab = fmt.format(v) + ("↑" if v > top else "")
            s.append(f'<text x="{x+bw/2:.1f}" y="{y-3:.1f}" font-size="9" text-anchor="middle" fill="{INK2}">{lab}</text>')
        s.append(f'<text x="{pl+i*gw+gw/2:.1f}" y="{h-10}" font-size="10.5" text-anchor="middle" fill="{INK}">{esc(g)}</text>')
    s.append(f'<line x1="{pl}" x2="{w-pr}" y1="{Y(0):.1f}" y2="{Y(0):.1f}" stroke="{INK2}"/>')
    return "\n".join(s) + "</svg>"


def calib(bands, title, w=760, h=330):
    pl, pr, pt, pb = 56, 20, 46, 40
    top = 0.6
    X = lambda v: pl + v / top * (w - pl - pr); Y = lambda v: pt + (1 - v / top) * (h - pt - pb)
    s = svg_open(w, h, title)
    names = ["pN1", "pN2", "pN3"]; lab = {"pN1": "N1 軸×相手", "pN2": "N2 PL+Henery", "pN3": "N3 直接推定"}
    legend(s, [(lab[n], c) for n, c in zip(names, COL)], pl, 34)
    for t in np.arange(0, top + 1e-9, 0.1):
        s.append(f'<line x1="{pl}" x2="{w-pr}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID}"/><text x="{pl-6}" y="{Y(t)+4:.1f}" font-size="10" text-anchor="end" fill="{INK2}">{t*100:.0f}%</text>')
        s.append(f'<text x="{X(t):.1f}" y="{h-pb+14}" font-size="10" text-anchor="middle" fill="{INK2}">{t*100:.0f}%</text>')
    s.append(f'<line x1="{X(0)}" y1="{Y(0)}" x2="{X(top)}" y2="{Y(top)}" stroke="{INK2}" stroke-dasharray="4 3"/>')
    s.append(f'<text x="{(pl+w-pr)/2}" y="{h-6}" font-size="10" text-anchor="middle" fill="{INK2}">予測した的中確率（帯の平均）→ 縦: 実際の的中率。点線に近いほど予測が正確</text>')
    for n, c in zip(names, COL):
        b = bands[bands.モデル == n]
        pts = " ".join(f"{X(p/100):.1f},{Y(a/100):.1f}" for p, a in zip(b.平均予測, b.的中率))
        s.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2"/>')
        for _, r in b.iterrows():
            s.append(f'<circle cx="{X(r.平均予測/100):.1f}" cy="{Y(r.的中率/100):.1f}" r="4.5" fill="{c}" stroke="#fcfcfb" stroke-width="2">'
                     f'<title>{lab[n]} {r.帯}: 予測{r.平均予測:.1f}% 実際{r.的中率:.1f}%（{r.R}R）ROI {r.ROI:.0f}%</title></circle>')
    return "\n".join(s) + "</svg>"


def heat(cross, per, scope, title, w=760):
    d = cross[(cross.期間 == per) & (cross.範囲 == scope)]
    types = ["A 軸高・相手高", "B 軸高・相手低", "C 軸低・相手高", "D 軸低・相手低"]
    bets = list(dict.fromkeys(d.券種))
    short = ["単勝", "複勝", "馬連5頭BOX", "三連複1軸3点", "1軸6点", "1軸10点", "4頭BOX", "5頭BOX"]
    lw, cw, ch = 130, (w - 130) / len(bets), 34
    h = 50 + ch * len(types)
    def color(r):
        if pd.isna(r): return "#f0efec"
        t = float(np.clip((r - 100) / 100, -1, 1))
        a, b, g = np.array([0xeb, 0x68, 0x34]), np.array([0x2a, 0x78, 0xd6]), np.array([0xf0, 0xef, 0xec])
        c = g + (b - g) * t if t > 0 else g + (a - g) * (-t)
        return "#%02x%02x%02x" % tuple(int(x) for x in c)
    s = svg_open(w, h, title)
    for j, b in enumerate(short):
        s.append(f'<text x="{lw+j*cw+cw/2:.1f}" y="40" font-size="10" text-anchor="middle" fill="{INK2}">{esc(b)}</text>')
    for i, t in enumerate(types):
        y = 46 + i * ch
        R = d[d.タイプ == t].R.iloc[0] if len(d[d.タイプ == t]) else 0
        s.append(f'<text x="{lw-6}" y="{y+20}" font-size="10.5" text-anchor="end" fill="{INK}">{esc(t)}（{R}R）</text>')
        for j, b in enumerate(bets):
            x = d[(d.タイプ == t) & (d.券種 == b)]
            roi = x.ROI.iloc[0] if len(x) and R else np.nan; hit = x.的中率.iloc[0] if len(x) and R else np.nan
            ink = "#ffffff" if not pd.isna(roi) and abs(roi - 100) > 70 else INK
            s.append(f'<rect x="{lw+j*cw+1:.1f}" y="{y}" width="{cw-2:.1f}" height="{ch-2}" rx="3" fill="{color(roi)}"><title>{t} {b}: 的中{hit:.0f}% ROI{roi:.0f}%</title></rect>')
            if R:
                s.append(f'<text x="{lw+j*cw+cw/2:.1f}" y="{y+20}" font-size="9.5" text-anchor="middle" fill="{ink}">{hit:.0f}% / {roi:.0f}%</text>')
    return "\n".join(s) + "</svg>"


def cum_chart(series, title, w=760, h=300):
    pl, pr, pt, pb = 64, 230, 30, 34
    ys = {k: np.cumsum((d.pay - d.inv).values) for k, d in series.items()}
    lo = min(min(v.min(), 0) for v in ys.values()); hi = max(v.max() for v in ys.values()) * 1.05
    n = max(len(v) for v in ys.values())
    X = lambda i: pl + i / max(n - 1, 1) * (w - pl - pr); Y = lambda v: pt + (hi - v) / (hi - lo) * (h - pt - pb)
    s = svg_open(w, h, title)
    step = 10 ** np.floor(np.log10((hi - lo) / 4)); step *= 2 if (hi - lo) / step > 8 else 1
    for t in np.arange(np.ceil(lo / step) * step, hi, step):
        s.append(f'<line x1="{pl}" x2="{w-pr}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID if t else INK2}"/><text x="{pl-6}" y="{Y(t)+4:.1f}" font-size="10" text-anchor="end" fill="{INK2}">{t/10000:+.1f}万</text>')
    s.append(f'<text x="{(pl+w-pr)/2}" y="{h-8}" font-size="10" text-anchor="middle" fill="{INK2}">買い条件のレース（発走時刻順・2024-10〜2026-09）</text>')
    ends = []
    for (k, v), c in zip(ys.items(), COL):
        s.append(f'<polyline points="{" ".join(f"{X(i):.1f},{Y(y):.1f}" for i, y in enumerate(v))}" fill="none" stroke="{c}" stroke-width="2"/>')
        m = C.metrics(series[k])
        ends.append([Y(v[-1]), k, c, v[-1], m["最大DD"]])
    ends.sort()
    for i in range(1, len(ends)): ends[i][0] = max(ends[i][0], ends[i - 1][0] + 28)
    for y, k, c, v, dd in ends:
        s.append(f'<circle cx="{w-pr+8}" cy="{y-4:.1f}" r="4" fill="{c}"/><text x="{w-pr+16}" y="{y:.1f}" font-size="10.5" fill="{INK}">{esc(k)} 最終 {v/10000:+.1f}万</text>'
                 f'<text x="{w-pr+16}" y="{y+13:.1f}" font-size="10" fill="{INK2}">最大DD {dd/10000:.1f}万（表と同じ値）</text>')
    return "\n".join(s) + "</svg>"


CONCL = """# 結論（第2次検証）

## 要約
- **採用できる新ルールは見つからなかった。** 軸信頼度・相手信頼度・的中確率は「当たりやすさ」をそれなりに当てる（後述）が、どれも回収率の改善にはつながらなかった。市場のオッズが同じ情報を織り込んでいるため。
- **的中確率は表示する価値がある。** 6点の的中確率（N2）はテスト期間で AUC 0.71（2勝以上）・0.63（買い条件）、一定予測より Brier が小さく、帯ごとの実際の的中率もおおむね予測どおり上がる（10%未満 8% → 40%以上 55%）。ただし確率が高い帯ほど配当が安く、ROI は帯によって 64〜158% とばらばらで、確率の高さで買う・見送るを決める根拠にはならない。
- **集計の基盤は今回の修正で整った。** 発走時刻順・同着の扱い・学習期間内の時系列OOF（前回は学習期間内の評価に、その期間を含めて推定した案Gの重みを使っていた）を直した。修正後も前回の結論（H・I・K は保留、J・L は不採用）は変わらない。

## 章ごとの結論
| 章 | テーマ | 結果 | 判定 |
|---|---|---|---|
| 1 | 集計の完全性 | 57.2% と A+B+C 305R の差は3着同着の1R（分類のずれ・成績には影響なし）。発走時刻順にしても最長連敗27・最大DD 34,110円は同じ。前回の図のDDラベルは「最後の時点の落ち込み」で表の最大DDと別の値だった→今回は同じledgerから作成。学習期間内WFに案Gの重みの将来情報が混入していた→時系列OOFに修正 | 修正済み |
| 2 | 案I 軸信頼度 S〜D | テスト期間で区分どおりに3着内率が並ぶ（S 80% / A 67% / B 56% / C 54% / D 36%）。校正はほぼ合っており補正は不要（補正しても Brier 0.2323→0.2321）。ROI は区分と無関係（買い条件の C が352%は数件の高配当） | 表示向き・買い方には使わない |
| 3 | 案M 相手信頼度 | 軸が3着内のときの相手捕捉を AUC 0.67（2勝以上）で予測できるが、買い条件の中では 0.55 と弱い（買い条件は既に似たレースに絞られているため） | 単独では弱い |
| 4 | 案N 6点の的中確率 | N2（PL+Henery）が最も良い（テスト AUC 0.71・Brier 0.1470 vs 一定 0.1655）。N1 は僅差、N3（直接推定）は改善しない。確率帯ごとのROIは単調でない | 表示向き |
| 5 | 軸×相手のクロス | テストの買い条件で「C 軸低・相手高」の三連複が高いが、学習期間では再現せず（89%）、51Rで数件依存 | 探索のみ・候補にしない |
| 6 | 6点の各組 | 1-3-4 は学習45% / テスト339%で再現しない。最大払戻1件が組の払戻の60%。残り5点は98% | 組の削除はしない |
| 7 | H+I の詳細 | テストでは H より +0〜+57pt だが学習期間（OOF）では -15〜+9pt。軸が替わった29Rの得は実質1レース（+19,320円）で、それを除くと +2,780円 | 不採用（I は効いていない） |
| 8 | 過去モデルとの一致度 | 案Gの派生モデル同士の順位相関は 0.93〜0.97（ほぼ同じモデル）、LightGBM は 0.81。全モデル一致の1位は3着内が高い（テスト 69%）が、案Iの確率に足すと予測が悪化（情報は案Iに含まれている） | 不採用 |
| 9 | 並行記録の拡張 | `v2/shadow_log2.py`。7案＋軸・相手信頼度＋的中確率N1〜N3を記録、凍結（記録日時・モデル版・入力ハッシュ・上書き禁止・結果のあるレースは記録しない）。12/13 分を発走前に記録済み | 本番には未接続 |

## 将来の検証に回すもの（今回の数字は採用の根拠にしない）
- 的中確率（N2）と軸信頼度は、並行記録で実戦の値を貯め、半年後に「予測どおりの的中率が出ているか」を確認する。
- 芝ダ切替（H）は前回、全期間の成績を見て作った仮説。並行記録で事前に固定した形のまま実戦成績を見る。
- 1-3-4・軸低×相手高などテスト期間だけ良い組み合わせは、結果を見た選択なので扱わない。
"""


def main():
    rs = K.races(); H, R, M = K.build_predictions(); K.attach(rs, H, R)
    ax = pd.read_csv(K.OUT / "ch2_axis.csv"); bands = pd.read_csv(K.OUT / "ch4_bands.csv"); cross = pd.read_csv(K.OUT / "ch5_cross.csv")
    combos = pd.read_csv(K.OUT / "ch6_combos.csv")
    t = ax[ax.区分 == "テスト期間・2勝以上・重賞以外（8頭以上）"]
    g1 = bars(list(t.信頼度), [("予測した3着内率（平均）", list(t.平均予測), COL[1]), ("実際の3着内率", list(t.三着内率), COL[0])],
              "案I 軸信頼度の区分ごとの3着内率（テスト期間・2勝以上重賞以外 921R）", ymax=100)
    t2 = ax[ax.区分 == "テスト期間・10〜13頭・重賞以外（買い条件）"]
    g1b = bars(list(t2.信頼度), [("三連複1軸6点 的中率", list(t2["三連複1軸6点_的中"]), COL[0]), ("三連複1軸6点 ROI", list(t2["三連複1軸6点_ROI"]), COL[1])],
               "軸信頼度の区分ごとの三連複1軸6点（テスト期間・買い条件 316R）※ROIは400%で切り詰め", ymax=400, ref=100)
    g2 = calib(bands, "案N 6点の的中確率の校正（テスト期間・2勝以上重賞以外 921R）")
    g3 = heat(cross, "test", "買い条件", "軸×相手のタイプ別 的中率 / ROI（テスト期間・買い条件）橙=100%未満・青=100%超")
    g3b = heat(cross, "oof", "買い条件", "同（学習期間OOF・買い条件）— テスト期間の傾向が再現するか")
    g4 = bars(list(combos.組), [("学習期間", list(combos.ROI_train), COL[0]), ("テスト期間", list(combos.ROI_test), COL[1])],
              "6点の各組のROI（買い条件・各組100円）※400%で切り詰め", ymax=400, ref=100)
    ev = [r for r in rs if r["kind"] in ("oof", "test")]
    thr = json.load(open(K.OUT / "ch7_thr.json"))["I_thr"]
    def newk(r): return 0 if r["pI_axis"] >= thr else int(np.nanargmax(r["pI"][:3]))
    fH = lambda r: [("tan", {r["nums"][0]}, 100)] if r["surf"] != "芝" else [("trio", C.trio_axis(r["nums"][0], r["nums"][1:5]), 100)]
    def fHI(r):
        if r["surf"] != "芝": return [("tan", {r["nums"][0]}, 100)]
        k = newk(r); P = r["nums"]; return [("trio", C.trio_axis(P[k], [h for j, h in enumerate(P[:5]) if j != k]), 100)]
    sel = {"G0 三連複1軸6点": K.run(ev, C.G0_trio, C.buy_cond), "H 芝ダ切替": K.run(ev, fH, C.buy_cond), "H+I": K.run(ev, fHI, C.buy_cond)}
    g5 = cum_chart(sel, "累積収支（100円単位・ダートは単勝100円）")
    parts = [md2html(CONCL), "<h2>グラフ</h2>", g1, g1b, g2, g3, g3b, g4, g5]
    for f in ("audit2", "ch2_axis", "ch3", "ch4", "ch5", "ch6", "ch7", "ch8"):
        parts.append('<div class="pb"></div>' + md2html((K.OUT / f"{f}.md").read_text()))
    parts.append('<div class="pb"></div>' + md2html((HERE / "README.md").read_text()))
    css = (HERE.parent / "report.py").read_text().split('css = """')[1].split('"""')[0]
    cover = ('<div class="cover"><h1>案G 次世代ロジック 第2次検証レポート</h1><p>軸信頼度・相手信頼度・馬券的中確率</p>'
             '<p>2026-12-13 作成 ／ 対象: 2勝以上 2024-06〜2026-09（学習〜2025-06・時系列OOF 2024-10〜2025-06・テスト 2025-07〜）</p>'
             '<p>本番の予想ロジック・自動実行・公開・購入処理は変更していません。コードと結果: <code>research/next_gen/v2/</code></p></div>')
    doc = f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>第2次検証</title><style>{css}</style></head><body>{cover}{"".join(parts)}</body></html>'
    hp, pp = K.OUT / "第2次検証レポート.html", K.OUT / "第2次検証レポート.pdf"
    hp.write_text(doc, encoding="utf-8")
    subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new", "--disable-gpu",
                    "--no-pdf-header-footer", f"--print-to-pdf={pp}", str(hp)], check=True, capture_output=True)
    print(pp)


if __name__ == "__main__":
    main()
