"""
最終レポート（日本語PDF）を作る。各章の out/*.md と cache/ledgers.pkl（integrate.py が作成）を読む。
python3 report.py → out/次世代ロジック検証レポート.html / .pdf
"""
import html, pickle, re, subprocess
from collections import OrderedDict
import numpy as np, pandas as pd
import common as C

COL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]          # 既定の検証済み配色（順番固定）
INK, INK2, GRID = "#1f1f1e", "#5f5e58", "#e4e3de"


def md2html(md):
    out, tbl, ul = [], [], False
    def inline(s):
        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    def flush():
        nonlocal tbl
        if tbl:
            rows = [r for r in tbl if not re.match(r"^\|[-| ]+\|$", r)]
            h = "<table>"
            for i, r in enumerate(rows):
                cells = [c.strip() for c in r.strip("|").split("|")]
                t = "th" if i == 0 else "td"
                h += "<tr>" + "".join(f"<{t}>{inline(c)}</{t}>" for c in cells) + "</tr>"
            out.append(h + "</table>"); tbl = []
    for line in md.splitlines():
        if line.startswith("|"):
            tbl.append(line); continue
        flush()
        if ul and not line.startswith(("- ", "  - ")):
            out.append("</ul>"); ul = False
        if line.startswith("#"):
            n = len(line) - len(line.lstrip("#")); n = min(n + 1, 4)
            out.append(f"<h{n}>{inline(line.lstrip('#').strip())}</h{n}>")
        elif line.startswith(("- ", "  - ")):
            if not ul: out.append("<ul>"); ul = True
            out.append(f"<li{' class=sub' if line.startswith('  ') else ''}>{inline(line.strip()[2:])}</li>")
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
    flush()
    if ul: out.append("</ul>")
    return "\n".join(out)


def line_chart(series, title, kind="cum", w=760, h=300):
    """series: OrderedDict 名前→ledger。kind=cum 累積収支 / dd ドローダウン"""
    pad_l, pad_r, pad_t, pad_b = 70, 200, 30, 36
    ys = {}
    for k, d in series.items():
        d = d.sort_values(["dt"]) if "dt" in d else d
        c = np.cumsum((d["pay"] - d["inv"]).values)
        ys[k] = c if kind == "cum" else c - np.maximum.accumulate(np.r_[0, c])[1:]
    n = max(len(v) for v in ys.values())
    lo = min(min(v.min(), 0) for v in ys.values()); hi = max(max(v.max(), 0) for v in ys.values())
    hi = hi + (hi - lo) * 0.05 or 1
    X = lambda i, m: pad_l + i / max(m - 1, 1) * (w - pad_l - pad_r)
    Y = lambda v: pad_t + (hi - v) / (hi - lo) * (h - pad_t - pad_b)
    s = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{html.escape(title)}">',
         f'<text x="{pad_l}" y="18" font-size="13" font-weight="600" fill="{INK}">{html.escape(title)}</text>']
    step = 10 ** np.floor(np.log10(max(hi - lo, 1) / 4)); step *= 2 if (hi - lo) / step > 8 else 1
    for t in np.arange(np.ceil(lo / step) * step, hi, step):
        s.append(f'<line x1="{pad_l}" x2="{w-pad_r}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID if t else INK2}" stroke-width="1"/>')
        s.append(f'<text x="{pad_l-6}" y="{Y(t)+4:.1f}" font-size="10" text-anchor="end" fill="{INK2}">{t/10000:+.1f}万</text>' if step < 10000 else f'<text x="{pad_l-6}" y="{Y(t)+4:.1f}" font-size="10" text-anchor="end" fill="{INK2}">{t/10000:+.0f}万</text>')
    s.append(f'<text x="{(w-pad_r+pad_l)/2}" y="{h-8}" font-size="10" text-anchor="middle" fill="{INK2}">買い条件のレース（日付順）</text>')
    ends = []
    for (k, v), c in zip(ys.items(), COL):
        pts = " ".join(f"{X(i, len(v)):.1f},{Y(y):.1f}" for i, y in enumerate(v))
        s.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round"><title>{html.escape(k)}</title></polyline>')
        ends.append([Y(v[-1]), k, c, v[-1]])
    ends.sort()
    for i in range(1, len(ends)):                      # ラベルの重なりを避ける
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 14)
    for y, k, c, v in ends:
        s.append(f'<circle cx="{w-pad_r+6}" cy="{y-4:.1f}" r="4" fill="{c}"/><text x="{w-pad_r+14}" y="{y:.1f}" font-size="10.5" fill="{INK}">{html.escape(k[:16])} {v/10000:+.1f}万</text>')
    return "\n".join(s) + "</svg>"


def heatmap(series, w=760):
    months = sorted(set().union(*[set(d["month"]) for d in series.values()]))
    cw = (w - 190) / len(months); ch = 26; h = 60 + ch * len(series)
    def color(r):
        if np.isnan(r): return "#f0efec"
        t = float(np.clip((r - 100) / 100, -1, 1))
        a, b = (np.array([0xeb, 0x68, 0x34]), np.array([0x2a, 0x78, 0xd6]))
        g = np.array([0xf0, 0xef, 0xec]); c = g + (b - g) * t if t > 0 else g + (a - g) * (-t)
        return "#%02x%02x%02x" % tuple(int(x) for x in c)
    s = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="月別ROI">',
         f'<text x="0" y="16" font-size="13" font-weight="600" fill="{INK}">月別ROI（橙=100%未満・灰=100%・青=100%超、200%以上は同色）</text>']
    for j, m in enumerate(months):
        if j % 2 == 0:
            s.append(f'<text x="{190+j*cw+cw/2:.1f}" y="40" font-size="9" text-anchor="middle" fill="{INK2}">{m[2:4]}/{m[5:7]}</text>')
    for i, (k, d) in enumerate(series.items()):
        y = 48 + i * ch
        s.append(f'<text x="184" y="{y+17}" font-size="10.5" text-anchor="end" fill="{INK}">{html.escape(k)}</text>')
        g = d.groupby("month")[["inv", "pay"]].sum()
        for j, m in enumerate(months):
            r = g.pay[m] / g.inv[m] * 100 if m in g.index and g.inv[m] else np.nan
            s.append(f'<rect x="{190+j*cw+1:.1f}" y="{y}" width="{cw-2:.1f}" height="{ch-2}" rx="2" fill="{color(r)}"><title>{k} {m}: ROI {r:.0f}%</title></rect>')
    return "\n".join(s) + "</svg>"


def scatter(df, w=760, h=380):
    pad_l, pad_b, pad_t, pad_r = 60, 40, 30, 260
    x0, x1 = 21, 29; y0, y1 = 100, 170
    X = lambda v: pad_l + (v - x0) / (x1 - x0) * (w - pad_l - pad_r)
    Y = lambda v: pad_t + (y1 - v) / (y1 - y0) * (h - pad_t - pad_b)
    s = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="的中率とROI">',
         f'<text x="{pad_l}" y="18" font-size="13" font-weight="600" fill="{INK}">的中率とROI（統合案・買い条件・全期間。破線=目標 28% / 130%）</text>']
    for t in range(100, 171, 10):
        s.append(f'<line x1="{pad_l}" x2="{w-pad_r}" y1="{Y(t)}" y2="{Y(t)}" stroke="{INK2 if t==100 else GRID}"/><text x="{pad_l-6}" y="{Y(t)+4}" font-size="10" text-anchor="end" fill="{INK2}">{t}%</text>')
    for t in range(21, 30, 1):
        s.append(f'<text x="{X(t)}" y="{h-pad_b+16}" font-size="10" text-anchor="middle" fill="{INK2}">{t}%</text>')
    s.append(f'<line x1="{X(28)}" x2="{X(28)}" y1="{pad_t}" y2="{h-pad_b}" stroke="{INK2}" stroke-dasharray="4 3"/><line x1="{pad_l}" x2="{w-pad_r}" y1="{Y(130)}" y2="{Y(130)}" stroke="{INK2}" stroke-dasharray="4 3"/>')
    s.append(f'<text x="{(w+pad_l)/2}" y="{h-6}" font-size="10" text-anchor="middle" fill="{INK2}">的中率</text>')
    placed = []
    for _, r in df.iterrows():
        x, y = X(np.clip(r["的中率"], x0, x1)), Y(np.clip(r["ROI"], y0, y1))
        c = COL[0] if r["ROI_train"] < r["ROI_test"] and r["ROI_train"] >= 100 else COL[1] if r["ROI_train"] < 100 else COL[2]
        s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{c}" stroke="#fcfcfb" stroke-width="2"><title>{html.escape(r["案"])} 的中{r["的中率"]:.1f}% ROI{r["ROI"]:.0f}%</title></circle>')
        ly = y + 4
        while any(abs(ly - py) < 11 and abs(x - px) < 150 for px, py in placed): ly += 11
        placed.append((x, ly))
        s.append(f'<text x="{x+8:.1f}" y="{ly:.1f}" font-size="9.5" fill="{INK}">{html.escape(r["案"][:22])}</text>')
    s.append(f'<g font-size="10" fill="{INK}"><circle cx="{w-230}" cy="{h-pad_b-36}" r="5" fill="{COL[1]}"/><text x="{w-220}" y="{h-pad_b-32}">学習期間100%未満</text>'
             f'<circle cx="{w-230}" cy="{h-pad_b-20}" r="5" fill="{COL[2]}"/><text x="{w-220}" y="{h-pad_b-16}">学習100%以上・テスト≦学習</text>'
             f'<circle cx="{w-230}" cy="{h-pad_b-4}" r="5" fill="{COL[0]}"/><text x="{w-220}" y="{h-pad_b}">学習100%以上・テスト＞学習</text></g>')
    return "\n".join(s) + "</svg>"


CONCL = """# 結論（採用・保留・却下）

本番のロジック・自動予想・買い目は一切変更していない。以下は「並行記録（shadow_log.py）で将来のレースを見てから判断する」前提の仕分け。

| 項目 | 判定 | 理由 |
|---|---|---|
| 集計の不具合修正（同名レースの衝突・払戻の馬番の読み違い） | **採用（検証の基盤）** | 旧集計は 270R を除外し、ワイド208R・複勝119R・三連単121R の払戻を読み違えていた。修正後の基準は三連複1軸6点 22.6%/118%（学習95・テスト134・除3 83） |
| 案H 芝=三連複6点 / ダ=単勝1位 | **保留（最有力・並行記録へ）** | 535R で 25.8%/154%、除3 100%、現行比ROI差の95%区間 +12〜+68。ダートの三連複は学習21%・テスト87%と両期間で弱い。ただしデータを見たあとに立てた仮説で、9/25 の検証（旧集計・旧順位）ではダート103%と逆の結果。将来のレースで確認が必要 |
| 案I 1位のpが低いときだけ軸変更 | 保留 | 全体 126%（テスト148%）だが、変えたのは62Rで獲得5・喪失1。少数 |
| 案K 10〜13頭かつS5≧閾値 | 保留 | 的中25.7%・最長連敗12・最大DD縮小。ただし学習81%/テスト142%で向きが不一致 |
| 1番人気入替（P1＝本番の方式） | 現状維持 | 確定人気の参考値で買い条件 +4R・収支ほぼ同じ。P2・P3 は P1 を上回らない。朝の人気での実戦データはまだ26R |
| 案J 組み合わせ確率で6点を選ぶ | **却下** | どの方式も現行以下（確率の高い組ほど配当が安い） |
| 案L 同時好走の補正 | **却下** | 先行×先行は一緒に来やすい等の傾向は再現するが、組み合わせ選択に使うとテスト80%に悪化 |
| 統合 H+I / H+K | 保留 | H+I 165%（除3 109%）、H+K 的中27.5%（目標28%に最も近い）。どちらも H の確認が前提 |

**改善目標（的中28%・ROI130%・除3 100%・連敗20以下・DD縮小・点数増加なし）をすべて満たす案は無い。** 的中28%はどの案も未達、連敗20以下は案Kのみ。

## 次にやること
1. 毎週の予想後に `python3 research/next_gen/shadow_log.py --date 日付`、結果記録後に `--score` を実行して、H・K・H+K と本番を並べて記録する（自動実行への組み込みはユーザー判断）。
2. 3か月（約150R）たまったら `--summary` で比較。案Hのダートの三連複が将来も弱いかを最優先で確認する。
3. 既存の検証ツール（verify/bet_analysis2.py）の集計キーと払戻の読み取りを修正版に合わせる（本番の予想には影響しない）。
"""


def main():
    L = pickle.load(open(C.CACHE / "ledgers.pkl", "rb"))   # integrate.py が作った自作ファイル
    sel = OrderedDict((k, L[k]) for k in ("G0 現行の三連複1軸6点（基準）", "H 芝ダ切替", "H+I", "K レース選別"))
    sel2 = OrderedDict((k, L[k]) for k in ("G0 現行の三連複1軸6点（基準）", "H 芝ダ切替", "H+I", "本番（三連複6点＋馬連BOX）"))
    allr = pd.read_csv(C.OUT / "all_results.csv")
    sc = pd.read_csv(C.OUT / "integrate_results.csv")
    sc = sc[~sc["案"].str.contains("本番")]
    sc["案"] = sc["案"].str.replace("G0 現行の三連複1軸6点（基準）", "G0 現行")
    parts = [md2html(CONCL),
             "<h2>グラフ</h2>", line_chart(sel2, "累積収支（100円単位・買い条件 535R）"),
             line_chart(sel, "ドローダウン（直前の最高値からの下落）", kind="dd"), heatmap(sel), scatter(sc)]
    for f in ("audit", "plan_h", "failure", "swap", "plan_i", "plan_j", "plan_k", "plan_l", "integrate", "odds_morning"):
        parts.append('<div class="pb"></div>' + md2html((C.OUT / f"{f}.md").read_text()))
    parts.append('<div class="pb"></div>' + md2html((C.HERE / "data_value.md").read_text()))
    parts.append('<div class="pb"></div>' + md2html((C.HERE / "PLAN.md").read_text()))
    css = """
:root{--surface:#fcfcfb;--ink:#1f1f1e;--ink2:#5f5e58;--grid:#e4e3de}
body{background:var(--surface);color:var(--ink);font-family:"Hiragino Sans","Hiragino Kaku Gothic ProN",sans-serif;font-size:10.5px;line-height:1.55;margin:0;padding:0 4px}
h1{font-size:19px;border-bottom:2px solid var(--ink);padding-bottom:4px;margin:16px 0 8px}
h2{font-size:15px;margin:14px 0 6px;border-left:4px solid #2a78d6;padding-left:6px}
h3,h4{font-size:12.5px;margin:10px 0 4px}
table{border-collapse:collapse;margin:6px 0 10px;width:100%;font-size:9.5px;page-break-inside:auto}
tr{page-break-inside:avoid}
th,td{border:1px solid var(--grid);padding:2px 4px;text-align:left;vertical-align:top}
th{background:#f0efec}
td:not(:first-child){font-variant-numeric:tabular-nums}
p{margin:3px 0}ul{margin:3px 0 6px 18px;padding:0}li.sub{margin-left:14px;color:var(--ink2)}
code{font-family:Menlo,monospace;font-size:9px;background:#f0efec;padding:0 2px}
svg{margin:6px 0 14px;page-break-inside:avoid}
.pb{page-break-before:always}
.cover{padding:40px 0 10px}.cover h1{font-size:24px;border:none}.cover p{color:var(--ink2)}
@page{size:A4;margin:12mm 11mm}
"""
    cover = ('<div class="cover"><h1>案G 次世代ロジック検証レポート</h1>'
             '<p>2026-12-13 作成 ／ 対象: 2勝以上 2024-06-15〜2026-09-13（学習〜2025-06・テスト2025-07〜）＋実戦 2026-09-27〜12-12</p>'
             '<p>本番の予想ロジック・自動実行・買い目は変更していません。コードと結果: <code>research/next_gen/</code></p></div>')
    doc = f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>次世代ロジック検証</title><style>{css}</style></head><body>{cover}{"".join(parts)}</body></html>'
    hp = C.OUT / "次世代ロジック検証レポート.html"; pp = C.OUT / "次世代ロジック検証レポート.pdf"
    hp.write_text(doc, encoding="utf-8")
    subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new", "--disable-gpu",
                    "--no-pdf-header-footer", f"--print-to-pdf={pp}", str(hp)], check=True, capture_output=True)
    print(pp)


if __name__ == "__main__":
    main()
