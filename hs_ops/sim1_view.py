"""SIM1 の表示（HTML）。app.py と report.html の両方で使う。データは results/{日付}/sim1/races.json。
役割: H7 = 最終順位・軸・相手 / SPL = 勝率・連対率・3着内率 / SIM1 = 展開。3つを混ぜた点は作らない。"""
import html as _h
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

CSS = """
.s1{--bg:#fff;--fg:#1d1d1f;--mut:#6b6b70;--ln:#e3e3e6;--card:#f7f7f8;--s:#0b6e4f;--sbg:#e3f4ec;--a:#1f5fa8;--abg:#e6eefa;--b:#6b6b70;--bbg:#eeeeef;
 --hold:#8a5a00;--holdbg:#fbf0da;--warn:#a33a1a;--good:#0b6e4f;font:14px/1.55 -apple-system,"Hiragino Sans","Noto Sans JP",sans-serif;color:var(--fg);background:var(--bg)}
.s1 h2{font-size:18px;margin:18px 0 6px}.s1 h3{font-size:15px;margin:14px 0 4px}.s1 .mut{color:var(--mut);font-size:12px}
.s1 .card{background:var(--card);border:1px solid var(--ln);border-radius:8px;padding:10px 12px;margin:8px 0}
.s1 .g{display:inline-block;font-weight:700;border-radius:6px;padding:1px 9px;margin-right:6px}
.s1 .gS{background:var(--sbg);color:var(--s)}.s1 .gA{background:var(--abg);color:var(--a)}.s1 .gB{background:var(--bbg);color:var(--b)}
.s1 .g判定保留,.s1 .g対象外{background:var(--holdbg);color:var(--hold)}
.s1 .kv{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:2px 14px}.s1 .kv div b{font-weight:600}
.s1 .tw{overflow-x:auto}.s1 table{border-collapse:collapse;font-size:12.5px;white-space:nowrap}
.s1 th,.s1 td{border-bottom:1px solid var(--ln);padding:3px 6px;text-align:right}.s1 th{color:var(--mut);font-weight:600;position:sticky;top:0;background:var(--bg)}
.s1 td.l,.s1 th.l{text-align:left}.s1 .warn{color:var(--warn)}.s1 .good{color:var(--good)}
.s1 ul{margin:4px 0 4px 18px;padding:0}.s1 .seq{font-family:ui-monospace,Menlo,monospace;letter-spacing:.5px}
.s1 details>summary{cursor:pointer;color:var(--a)}
@media (max-width:600px){.s1{font-size:13px}.s1 .kv{grid-template-columns:1fr 1fr}}
"""
DARK_CSS = """
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .s1{--bg:#161618;--fg:#ececef;--mut:#a0a0a8;--ln:#34343a;--card:#1f1f23;--sbg:#12392c;--s:#7fd8b0;
 --abg:#182a44;--a:#8db8ef;--bbg:#2a2a2e;--b:#b0b0b8;--holdbg:#3a2c10;--hold:#f0c46a;--warn:#ff9b7a;--good:#7fd8b0}}
:root[data-theme="dark"] .s1{--bg:#161618;--fg:#ececef;--mut:#a0a0a8;--ln:#34343a;--card:#1f1f23;--sbg:#12392c;--s:#7fd8b0;--abg:#182a44;--a:#8db8ef;--bbg:#2a2a2e;
 --b:#b0b0b8;--holdbg:#3a2c10;--hold:#f0c46a;--warn:#ff9b7a;--good:#7fd8b0}
"""


def e(x): return _h.escape("—" if x is None or x == "" else str(x))
def pct(x, d=1): return "—" if x is None else f"{x * 100:.{d}f}%"
def num(x, d=2, plus=False): return "—" if x is None else (f"{x:+.{d}f}" if plus else f"{x:.{d}f}")


def load(d):
    p = BASE / "results" / d / "sim1" / "races.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def grade(g): return f'<span class="g g{e(g)}">{e(g)}</span>'


def header(r):
    pc = r.get("ペース") or {}; up = r.get("波乱度") or {}
    hm = {int(h["馬番"]): h for h in r.get("horses", [])}
    nm = lambda n: f"{e(n)} {e(hm[n]['馬名'])}" if n in hm else e(n)
    s = [f'<h2>{e(r["場"])}{e(r["R"])}R {e(r["レース名"])} {grade(r["評価"])}</h2>',
         f'<div class="mut">{e(r["芝ダ"])}{e(r["距離"])}m・{e(r["クラス"])}・{e(r["頭数"])}頭・発走 {e(r["発走"])}・馬場 {e(r.get("馬場"))}・オッズ {e(r.get("オッズ取得時刻"))}</div>',
         f'<div class="card"><div><b>評価 {e(r["評価"])}</b>: {e(r["評価理由"])}</div><div class="kv" style="margin-top:6px">',
         f'<div>H7 の軸: <b>{nm(r["H7軸"])}</b></div><div>SPL 勝率1位: <b>{nm(r.get("SPL勝率1位"))}</b></div>',
         f'<div>SIM1 の1位: <b>{nm(r.get("SIM1の1位"))}</b></div>',
         f'<div>一致: {"H7・SPL・SIM1 すべて一致" if r.get("三者一致") else ("H7 と SPL が一致" if r.get("H7とSPL一致") else "不一致")}</div>',
         f'<div>軸の Q2: <b>{e(r.get("軸Q2"))}</b></div>',
         f'<div>軸の勝率 {pct(r.get("軸勝率"))}・連対率 {pct(r.get("軸連対率"))}・3着内率 {pct(r.get("軸3着内率"))}<span class="mut">（SPL・このレースの確率）</span></div>',
         f'<div>ペース想定: <b>{e(pc.get("想定"))}</b>（スロー{e(pc.get("スロー"))}%・平均{e(pc.get("平均"))}%・ハイ{e(pc.get("ハイ"))}%）</div>',
         f'<div>波乱度: <b>{e(up.get("段階"))}</b></div>',
         f'<div>単騎逃げ候補: {", ".join(nm(x) for x in pc.get("単騎逃げ候補", [])) or "なし"}</div>',
         f'<div>注目の穴馬: {", ".join(nm(x) for x in r.get("注目穴馬", [])) or "なし"}</div>',
         f'<div>注意の人気馬: {", ".join(nm(x) for x in r.get("注意の人気馬", [])) or "なし"}</div>',
         f'<div>初めての条件の馬: {len(r.get("初条件の馬", []))}頭</div></div></div>',
         f'<div class="card mut">過去の成績（この評価のレース全体の実績。このレースの確率や回収率ではない）: {e(r.get("評価の過去実績"))}</div>']
    return "".join(s)


def table(r):
    rows = ['<div class="tw"><table><tr><th>馬番</th><th class="l">馬名</th><th>枠</th><th class="l">騎手</th><th>人気</th><th>オッズ</th>'
            '<th>H7</th><th>軸点</th><th>相手点</th><th>SPL</th><th>勝率</th><th>連対率</th><th>3着内率</th>'
            '<th>SIM1</th><th>4角</th><th>上がり</th><th>Q2</th><th class="l">注意事項</th></tr>']
    for h in r["horses"]:
        warn = "・".join(x for x in [h.get("条件の注意")] + h.get("注意", []) if x)
        rows.append(f'<tr><td>{h["馬番"]}</td><td class="l">{e(h["馬名"])}</td><td>{e(h["枠"] and int(h["枠"]))}</td><td class="l">{e(h["騎手"])}</td>'
                    f'<td>{e(h["人気"] and int(h["人気"]))}</td><td>{num(h["オッズ"], 1)}</td><td><b>{h["H7順位"]}</b></td><td>{num(h["H7軸点"])}</td>'
                    f'<td>{num(h["H7相手点"])}</td><td>{e(h["SPL順位"])}</td><td>{pct(h["勝率"])}</td><td>{pct(h["連対率"])}</td><td>{pct(h["三着内率"])}</td>'
                    f'<td>{h["SIM1順位"]}</td><td>{h["予想4角"]}</td><td>{h["予想上がり順位"]}</td><td>{e(h["Q2"])}</td><td class="l">{e(warn)}</td></tr>')
    rows.append("</table></div>")
    return ('<h3>全馬の比較（並びは H7 の順位）</h3><div class="mut">人気・オッズは予想時点（' + e(r.get("オッズ取得時刻")) +
            '）。H7 = 最終順位・軸・相手、SPL = 勝率（順位は勝率順）、SIM1 = 展開（ゴールの予測順）。4角・上がりは SIM1 の予想順位。'
            'Q2 = 予想4角が上位40%以内かつ予想上がりが上位25%以内（不明 = データ不足）。</div>' + "".join(rows))


def rankings(r):
    H = r["horses"]
    h7 = sorted(H, key=lambda h: h["H7順位"]); spl = sorted([h for h in H if h["SPL順位"]], key=lambda h: h["SPL順位"])
    sim = sorted(H, key=lambda h: h["SIM1順位"])
    a = ['<h3>それぞれの順位</h3><div class="kv" style="grid-template-columns:repeat(auto-fill,minmax(330px,1fr))">',
         "<div><b>H7</b>（軸・相手）<br>" + "<br>".join(f'{h["H7順位"]}. {h["馬番"]} {e(h["馬名"])}' + (" ＝軸" if i == 0 else " 相手" if i < 5 else "　対象外")
                                              for i, h in enumerate(h7)) + "</div>",
         "<div><b>SPL</b>（勝率順）<br>" + "<br>".join(f'{h["SPL順位"]}. {h["馬番"]} {e(h["馬名"])} 勝率{pct(h["勝率"])}・3着内{pct(h["三着内率"])}' for h in spl) + "</div></div>",
         '<h3>SIM1（シナリオ統合・ゴールの予測順）</h3><div class="mut">秒はレース内の相対値（レース平均または先頭との差）で、実際の走破タイムではない。'
         '予測着差 = SIM1 1位との差（目安）。Q2 はゴールの予測とは別の位置予測（SIM1-C）で判定。</div><div class="tw"><table><tr><th>順</th><th>馬番</th><th class="l">馬名</th>'
         '<th>最初</th><th>3角</th><th>4角</th><th>600m差(秒)</th><th>上がり(秒)</th><th>上がり順</th><th>予測着差</th><th>Q2</th><th class="l">強み</th><th class="l">弱み</th></tr>']
    for h in sim:
        a.append(f'<tr><td>{h["SIM1順位"]}</td><td>{h["馬番"]}</td><td class="l">{e(h["馬名"])}</td><td>{h["予想最初"]}</td><td>{h["予想3角"]}</td><td>{h["予想4角"]}</td>'
                 f'<td>{num(h["残り600m差秒"])}</td><td>{num(h["上がり偏差秒"], 2, True)}</td><td>{h["予想上がり順位"]}</td><td>{num(h["予測着差秒"])}</td>'
                 f'<td>{e(h["Q2"])}</td><td class="l good">{e("・".join(h["注目"]))}</td><td class="l warn">{e("・".join(h["注意"]))}</td></tr>')
    a.append("</table></div>")
    return "".join(a)


def development(r):
    pc = r["ペース"]; c = r["コース"]; f = r["隊列"]
    seq = lambda xs: '<span class="seq">' + " ".join(e(x) for x in xs) + "</span>"
    s = ['<h3>展開の想定</h3><div class="card"><div class="kv">',
         f'<div>回り: {e(c["回り"])}</div><div>最後の直線: {e(c["直線m"])}m</div><div>高低差: {e(c["高低差m"])}m</div><div>ゴール前の上り坂: {e(c["ゴール前の上り坂"])}</div>',
         f'<div>内回り/外回り: {e(c["内回り外回り"])}</div><div>最初のコーナーまで: {e(c["最初のコーナーまでの距離"])}</div></div><div class="mut">{e(c["出典"])}</div></div>',
         f'<div>ペース: スロー <b>{pc["スロー"]}%</b>・平均 <b>{pc["平均"]}%</b>・ハイ <b>{pc["ハイ"]}%</b>（基準ラップからのずれの予測 {num(pc["基準からのずれ秒"], 2, True)}秒・プラスがスロー）</div>',
         f'<div>逃げ候補: {seq(pc["逃げ候補"])}・単騎逃げ候補: {seq(pc["単騎逃げ候補"]) if pc["単騎逃げ候補"] else "なし"}・先行馬 {pc["先行馬の数"]}頭（逃げた経験の多い馬 {pc["逃げ馬の数"]}頭）</div>',
         f'<div>見込み: {e(pc["見込み"])}</div>',
         '<h3>予想の隊列（馬番・前から）</h3><table>']
    for k, v in f.items(): s.append(f'<tr><th class="l">{e(k)}</th><td class="l">{seq(v)}</td></tr>')
    s.append(f'</table><div class="mut">{e(r["隊列の注"])} 馬場の内外・馬身差は予測しない。</div>')
    return "".join(s)


def scenarios(r):
    H = sorted(r["horses"], key=lambda h: h["SIM1順位"])
    s = ['<h3>ペース別の着順予想</h3><div class="mut">統合 = 3つのペースのゴール予測をペースの確率で加重平均した順位（順位の平均ではない）。</div><div class="kv">']
    for k, v in r["シナリオ上位5頭"].items():
        pr = r["ペース"].get(k)
        s.append(f'<div><b>{e(k)}</b>{f"（{pr}%）" if pr is not None else ""}: <span class="seq">{" ".join(map(str, v))}</span></div>')
    s.append('</div><details><summary>全馬のペース別順位</summary><div class="tw"><table><tr><th>馬番</th><th class="l">馬名</th><th>スロー</th><th>平均</th><th>ハイ</th>'
             '<th>統合</th><th>最高</th><th>最低</th><th>振れ幅</th><th class="l">型</th></tr>')
    for h in H:
        s.append(f'<tr><td>{h["馬番"]}</td><td class="l">{e(h["馬名"])}</td><td>{h["スロー順位"]}</td><td>{h["平均順位"]}</td><td>{h["ハイ順位"]}</td>'
                 f'<td><b>{h["SIM1順位"]}</b></td><td>{h["最高"]}</td><td>{h["最低"]}</td><td>{h["振れ幅"]}</td>'
                 f'<td class="l">{e(h["型"])}{(" <span class=mut>※" + e(h["型の注"]) + "</span>") if h["型の注"] else ""}</td></tr>')
    s.append("</table></div></details>")
    return "".join(s)


def upset(r):
    u = r.get("波乱度")
    if not u: return '<h3>波乱度</h3><div>計算できず</div>'
    return (f'<h3>波乱度（市場の情報を使わない予測）: {e(u["段階"])}</h3><div class="kv">'
            f'<div>1番人気が3着外: {u["U1_1番人気3着外"]}%</div><div>上位3人気のうち2頭以上が3着外: {u["U2_上位人気2頭以上3着外"]}%</div>'
            f'<div>人気薄（下半分）が3着内: {u["U3_人気薄が3着内"]}%</div><div>三連複1万円以上: {u["U4_三連複1万円以上"]}%</div></div>'
            f'<div class="mut">段階は「上位人気2頭以上が3着外」の確率で決める（境目は第13次の学習期間の三分位で固定）。参考: {e(u["参考_三連複1万円以上の実績"])}。買い目は変えない。</div>')


def comments(r):
    g = r.get("注目", []); b = r.get("注意", []); f = r.get("初条件の馬", [])
    det = [f'{h["馬番"]} {e(h["馬名"])}: {e(h["条件の注意"])}{("／" + e(h["条件の注意詳細"])) if h.get("条件の注意詳細") else ""}'
           for h in r["horses"] if h.get("条件の注意") or h.get("条件の注意詳細")]
    return ('<h3>注目</h3><ul>' + "".join(f"<li>{e(x)}</li>" for x in g) + ("" if g else "<li>なし</li>") + '</ul>'
            '<h3>注意</h3><ul>' + "".join(f'<li class="warn">{e(x)}</li>' for x in b) + ("" if b else "<li>なし</li>") + '</ul>'
            + (f'<details><summary>馬ごとの条件の注意（{len(det)}頭・「通算成績上で初」= 記録で確認できる範囲では初）</summary><ul>' + "".join(f"<li>{x}</li>" for x in det) + "</ul></details>" if det else "")
            + '<div class="mut">コメントは表示だけで、順位・買い目は自動では変えない。</div>')


def final(r):
    s = ['<h3>最終予想（H7 の順位）</h3><div class="tw"><table><tr><th>印</th><th>馬番</th><th class="l">馬名</th><th>H7</th><th>SPL</th><th>SIM1</th>'
         '<th>勝率</th><th>3着内率</th><th>Q2</th><th class="l">理由</th></tr>']
    for x in r["最終予想"]:
        s.append(f'<tr><td><b>{x["印"]}</b></td><td>{x["馬番"]}</td><td class="l">{e(x["馬名"])}</td><td>{x["H7順位"]}</td><td>{e(x["SPL順位"])}</td>'
                 f'<td>{x["SIM1順位"]}</td><td>{pct(x["勝率"])}</td><td>{pct(x["三着内率"])}</td><td>{e(x["Q2"])}</td><td class="l">{e(x["理由"])}</td></tr>')
    s.append("</table></div>")
    tk = r.get("買い目") or []
    s.append('<div><b>三連複 H7 1位軸・相手2〜5位（6点）</b>' + (" ＝HS-A の買い目" if r.get("HS_A") else "（HS-A 対象外のため参考）") + '</div><ul>')
    for t in tk:
        o = t.get("オッズ")
        s.append(f'<li><span class="seq">{e(t["組"])}</span>（H7 {e(t.get("H7順位"))}）{"・" + num(o, 1) + "倍" if o else ""}</li>')
    s.append('</ul><div class="mut">買い目は自動では変えない。HS-B（H7 の6点から P1 と共通の組を除いた残り）は研究用の並行記録で、ここでは扱わない。実際の購入は行わない。</div>')
    return "".join(s)


def render_race(r, style=True):
    st = f"<style>{CSS}</style>" if style else ""   # 画面（Streamlit）では明るい配色だけ（HS の表示と同じ）
    if r.get("状態") != "ok":
        return st + (f'<div class="s1"><h2>{e(r.get("場"))}{e(r.get("R"))}R {e(r.get("レース名"))} {grade(r["評価"])}</h2>'
                f'<div class="card warn">SIM1 の計算に失敗: {e(r.get("状態"))}。H7・SPL の予想はそのまま使える。評価: {e(r["評価理由"])}</div></div>')
    chk = r.get("確認") or []
    return st + ('<div class="s1">' + header(r) + final(r) + table(r) + rankings(r) + development(r) + scenarios(r) + upset(r) + comments(r)
            + "".join(f'<div class="warn">⚠ 確認: {e(x)}</div>' for x in chk) + "</div>")


def render_day(D, style=True):
    st = f"<style>{CSS}</style>" if style else ""   # 画面（Streamlit）では明るい配色だけ（HS の表示と同じ）
    R = D["races"]
    def row(r):
        ax = next((h for h in r.get("horses", []) if h["馬番"] == r.get("H7軸")), {})
        warn = "⚠" if (r.get("状態") != "ok" or ax.get("欠け") or r.get("注意の人気馬") or str(r.get("馬場", ""))[:1] in ("重", "不")) else ""
        pc = r.get("ペース") or {}; up = r.get("波乱度") or {}
        return (f'<tr><td>{e(r.get("発走"))}</td><td>{e(r.get("場"))}</td><td>{e(r.get("R"))}</td><td class="l">{e(r.get("レース名"))}</td><td>{e(r.get("頭数"))}</td>'
                f'<td>{grade(r["評価"])}</td><td>{e(r.get("H7軸"))}</td><td>{e(r.get("SPL勝率1位"))}</td><td>{e(r.get("SIM1の1位"))}</td>'
                f'<td>{pct(r.get("軸勝率"))}</td><td>{pct(r.get("軸3着内率"))}</td><td>{e(r.get("軸Q2"))}</td><td>{e(pc.get("想定"))}</td>'
                f'<td>{e(up.get("段階"))}</td><td class="warn">{warn}</td></tr>')
    head = ('<tr><th>発走</th><th>場</th><th>R</th><th class="l">レース名</th><th>頭数</th><th>評価</th><th>H7軸</th><th>SPL1位</th><th>SIM1 1位</th>'
            '<th>軸勝率</th><th>軸3着内</th><th>Q2</th><th>ペース</th><th>波乱度</th><th>注意</th></tr>')
    # 注意 ⚠ = SIM1 の失敗・軸のデータ不足・人気馬が SIM1 で下位・重/不良馬場
    order = {"S": 0, "A": 1, "判定保留": 2, "B": 3, "対象外": 4}
    by_g = sorted(R, key=lambda r: (order.get(r["評価"], 9), r.get("発走") or "", r["race_id"]))
    by_t = sorted(R, key=lambda r: (r.get("発走") or "", r["race_id"]))
    m = D.get("meta", {})
    return st + ('<div class="s1"><h2>' + e(m.get("日付")) + ' の一覧</h2><div class="mut">作成 ' + e(m.get("作成時刻")) +
            '・評価 S = HS-A かつ軸が Q2 / A = HS-A で軸が Q2 でない / B = それ以外 / 判定保留 = 軸のデータ不足。軸の勝率・3着内率は SPL。</div>'
            + ('<div class="card warn">' + e(m.get("注")) + '</div>' if m.get("注") else "")
            + '<h3>評価の高い順</h3><div class="tw"><table>' + head + "".join(row(r) for r in by_g) + '</table></div>'
            '<details><summary>発走順</summary><div class="tw"><table>' + head + "".join(row(r) for r in by_t) + '</table></div></details></div>')


def page(D, title=None):
    m = D.get("meta", {})
    t = title or f"SIM1 展開予想 {m.get('日付', '')}"
    body = render_day(D, False) + "".join(render_race(r, False) for r in sorted(D["races"], key=lambda r: (r.get("発走") or "", r["race_id"])))
    rec = "".join(f"<li>{e(x)}</li>" for x in m.get("記録", []))
    return (f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(t)}</title><style>body{{margin:0;padding:12px 16px;background:#fff}}@media (prefers-color-scheme:dark){{body{{background:#161618}}}}{CSS}{DARK_CSS}</style></head>'
            f'<body>{body}<div class="s1"><h3>記録</h3><ul class="mut">{rec}<li>モデル版 {e(m.get("モデル版"))}</li></ul></div></body></html>')
