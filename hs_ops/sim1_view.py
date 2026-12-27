"""SIM1 の表示（HTML）。app.py と report.html の両方で使う。データは results/{日付}/sim1/races.json。
役割: H7 = 最終順位・軸・相手 / SPL = 勝率・連対率・3着内率 / SIM1 = 展開。3つを混ぜた点は作らない。"""
import html as _h
import json
from pathlib import Path

import elim as EL

BASE = Path(__file__).resolve().parent.parent

CSS = """
.s1{--eA:#b42318;--eAbg:#fde8e6;--eB:#b54708;--eBbg:#fef0e1;--eC:#8a6d00;--eCbg:#fdf6d3;--bg:#fff;--fg:#1d1d1f;--mut:#6b6b70;--ln:#e3e3e6;--card:#f7f7f8;--s:#0b6e4f;--sbg:#e3f4ec;--a:#1f5fa8;--abg:#e6eefa;--b:#6b6b70;--bbg:#eeeeef;
 --hold:#8a5a00;--holdbg:#fbf0da;--warn:#a33a1a;--good:#0b6e4f;font:14px/1.55 -apple-system,"Hiragino Sans","Noto Sans JP",sans-serif;color:var(--fg);background:var(--bg)}
.s1 h2{font-size:18px;margin:18px 0 6px}.s1 h3{font-size:15px;margin:14px 0 4px}.s1 .mut{color:var(--mut);font-size:12px}
.s1 .card{background:var(--card);border:1px solid var(--ln);border-radius:8px;padding:10px 12px;margin:8px 0}
.s1 .g{display:inline-block;font-weight:700;border-radius:6px;padding:1px 9px;margin-right:6px}
.s1 .gS{background:var(--sbg);color:var(--s)}.s1 .gA{background:var(--abg);color:var(--a)}.s1 .gB{background:var(--bbg);color:var(--b)}
.s1 .g判定保留,.s1 .g対象外{background:var(--holdbg);color:var(--hold)}
.s1{max-width:100%;overflow-wrap:anywhere}.s1 .kv{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(210px,100%),1fr));gap:2px 14px}.s1 .kv div b{font-weight:600}
.s1 .tw{overflow-x:auto;max-width:100%}.s1 table.fm td{white-space:normal}.s1 table{border-collapse:collapse;font-size:12.5px;white-space:nowrap}
.s1 th,.s1 td{border-bottom:1px solid var(--ln);padding:3px 6px;text-align:right}.s1 th{color:var(--mut);font-weight:600;position:sticky;top:0;background:var(--bg)}
.s1 td.l,.s1 th.l{text-align:left}.s1 .warn{color:var(--warn)}.s1 .good{color:var(--good)}
.s1 ul{margin:4px 0 4px 18px;padding:0}.s1 .seq{font-family:ui-monospace,Menlo,monospace;letter-spacing:.5px}
.s1 details>summary{cursor:pointer;color:var(--a)}
.s1 .eb{display:inline-block;border-radius:10px;padding:0 7px;font-size:12px;font-weight:600;border:1px solid var(--ln);white-space:nowrap}
.s1 .eA{background:var(--eAbg);color:var(--eA);border-color:var(--eA)}.s1 .eB{background:var(--eBbg);color:var(--eB);border-color:var(--eB)}
.s1 .eC{background:var(--eCbg);color:var(--eC);border-color:var(--eC)}.s1 .eD,.s1 .eL,.s1 .eU{background:var(--bbg);color:var(--b)}
.s1 .el{border:1px solid var(--ln);border-radius:8px;padding:8px 12px;margin:10px 0}.s1 .el label{margin-right:14px;white-space:nowrap}
.s1 tr.hid{display:none}.s1 tr.out td{opacity:.42}.s1 tr.out td:nth-child(2){text-decoration:line-through}
.s1 button{font:inherit;padding:2px 10px;border:1px solid var(--ln);border-radius:6px;background:var(--card);color:var(--fg);cursor:pointer}
.s1 select{font:inherit;max-width:100%}.s1 .small{font-size:11.5px;white-space:normal;min-width:min(220px,60vw)}
@media (max-width:600px){.s1{font-size:13px}.s1 .kv{grid-template-columns:1fr 1fr}}
"""
DARK_CSS = """
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .s1{--bg:#161618;--fg:#ececef;--mut:#a0a0a8;--ln:#34343a;--card:#1f1f23;--sbg:#12392c;--s:#7fd8b0;
 --abg:#182a44;--a:#8db8ef;--bbg:#2a2a2e;--b:#b0b0b8;--holdbg:#3a2c10;--hold:#f0c46a;--warn:#ff9b7a;--good:#7fd8b0;--eA:#ff8a7a;--eAbg:#3d1714;--eB:#ffb46b;--eBbg:#3a2410;--eC:#f2d35b;--eCbg:#332b0c}}
:root[data-theme="dark"] .s1{--bg:#161618;--fg:#ececef;--mut:#a0a0a8;--ln:#34343a;--card:#1f1f23;--sbg:#12392c;--s:#7fd8b0;--abg:#182a44;--a:#8db8ef;--bbg:#2a2a2e;
 --b:#b0b0b8;--holdbg:#3a2c10;--hold:#f0c46a;--warn:#ff9b7a;--good:#7fd8b0;--eA:#ff8a7a;--eAbg:#3d1714;--eB:#ffb46b;--eBbg:#3a2410;--eC:#f2d35b;--eCbg:#332b0c}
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
         f'<div>初めての条件の馬: {first_head(r)}</div></div>{first_detail(r)}</div>',
         f'<div class="card mut">過去の成績（この評価のレース全体の実績。このレースの確率や回収率ではない）: {e(r.get("評価の過去実績"))}</div>']
    if r.get("SPL順位の修正"): s.append('<div class="mut">※ この記録の SPL 順位は保存時に3着内率順になっていたため、表示では勝率順（丸める前の確率・同率は馬番順）に直している。評価・HS-A・買い目は従来から勝率で計算しており影響なし。</div>')
    return "".join(s)


def table(r, J=None):
    rows = ['<div class="tw"><table><tr><th>馬番</th><th class="l">馬名</th><th>枠</th><th class="l">騎手</th><th>人気</th><th>オッズ</th>'
            '<th>H7</th><th>軸点</th><th>相手点</th><th>SPL<br>勝率順</th><th>勝率</th><th>連対率</th><th>3着内率</th><th>連対率順<br>/3着内率順</th>'
            '<th>SIM1</th><th>4角</th><th>上がり</th><th>Q2</th>' + ('<th class="l">消去判定</th>' if J else '') + '<th class="l">注意事項</th></tr>']
    for h in r["horses"]:
        warn = "・".join(x for x in [h.get("条件の注意")] + h.get("注意", []) if x)
        rows.append(f'<tr><td>{h["馬番"]}</td><td class="l">{e(h["馬名"])}</td><td>{e(h["枠"] and int(h["枠"]))}</td><td class="l">{e(h["騎手"])}</td>'
                    f'<td>{e(h["人気"] and int(h["人気"]))}</td><td>{num(h["オッズ"], 1)}</td><td><b>{h["H7順位"]}</b></td><td>{num(h["H7軸点"])}</td>'
                    f'<td>{num(h["H7相手点"])}</td><td>{e(h["SPL順位"])}</td><td>{pct(h["勝率"])}</td><td>{pct(h["連対率"])}</td><td>{pct(h["三着内率"])}</td>'
                    f'<td>{e(h.get("SPL連対率順位"))}/{e(h.get("SPL3着内率順位"))}</td><td>{h["SIM1順位"]}</td><td>{h["予想4角"]}</td><td>{h["予想上がり順位"]}</td><td>{e(h["Q2"])}</td>' + (f'<td class="l">{ebadge(J[int(h["馬番"])]["判定"])}</td>' if J else '') + f'<td class="l">{e(warn)}</td></tr>')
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
         "<div><b>SPL</b>（勝率順・丸める前の確率で並べ、同率は馬番の小さい方が上）<br>" + "<br>".join(
             f'{h["SPL順位"]}. {h["馬番"]} {e(h["馬名"])} 勝率{pct(h["勝率"])}・連対{pct(h["連対率"])}（{e(h.get("SPL連対率順位"))}位）・3着内{pct(h["三着内率"])}（{e(h.get("SPL3着内率順位"))}位）'
             for h in spl) + "</div></div>",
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
         f'<div>回り: {e(c["回り"])}</div><div>最後の直線: {e(c["直線m"])}{"m" if isinstance(c["直線m"], (int, float)) else ""}</div><div>高低差: {e(c["高低差m"])}{"m" if isinstance(c["高低差m"], (int, float)) else ""}</div><div>ゴール前の上り坂: {e(c["ゴール前の上り坂"])}</div>',
         f'<div>内回り/外回り: {e(c["内回り外回り"])}</div><div>最初のコーナーまで: {e(c["最初のコーナーまでの距離"])}</div></div><div class="mut">{e(c["出典"])}</div></div>',
         f'<div>ペース: スロー <b>{pc["スロー"]}%</b>・平均 <b>{pc["平均"]}%</b>・ハイ <b>{pc["ハイ"]}%</b>（基準ラップからのずれの予測 {num(pc["基準からのずれ秒"], 2, True)}秒・プラスがスロー）</div>',
         f'<div>逃げ候補: {seq(pc["逃げ候補"])}・単騎逃げ候補: {seq(pc["単騎逃げ候補"]) if pc["単騎逃げ候補"] else "なし"}・先行馬 {pc["先行馬の数"]}頭（逃げた経験の多い馬 {pc["逃げ馬の数"]}頭）</div>',
         f'<div>見込み: {e(pc["見込み"])}</div>',
         '<h3>予想の隊列（馬番・前から）</h3><div class="tw"><table class="fm">']
    for k, v in f.items(): s.append(f'<tr><th class="l">{e(k)}</th><td class="l">{seq(v)}</td></tr>')
    s.append(f'</table></div><div class="mut">{e(r["隊列の注"])} 馬場の内外・馬身差は予測しない。</div>')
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
    s = ['<h3>最終予想（H7 の順位）</h3><div class="tw"><table><tr><th>印</th><th>馬番</th><th class="l">馬名</th><th>H7</th><th>SPL<br>勝率順</th><th>SIM1</th>'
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


def render_race(r, style=True, J=None, hide=(), js=False, hsr=None, meta=None, tens=None, drop=(), keep=(), ax=None, ax2=None):
    """hsr = HS の同じレースの記録（丸める前の確率）・meta = SIM1 の meta・tens = EL.Tens（着順確率）・drop/keep = 個別の除外/復活・ax/ax2 = 個人検討の軸"""
    st = f"<style>{CSS}</style>" if style else ""   # 画面（Streamlit）では明るい配色だけ（HS の表示と同じ）
    if r.get("状態") == "ok": r = EL.normalize(r, hsr, meta)   # SPL 順位（勝率順）・馬場・初条件の表示を整える（固定ファイルは変えない）
    if r.get("状態") != "ok":
        return st + (f'<div class="s1"><h2>{e(r.get("場"))}{e(r.get("R"))}R {e(r.get("レース名"))} {grade(r["評価"])}</h2>'
                f'<div class="card warn">SIM1 の計算に失敗: {e(r.get("状態"))}。H7・SPL の予想はそのまま使える。評価: {e(r["評価理由"])}</div></div>')
    chk = r.get("確認") or []
    return st + ('<div class="s1">' + header(r) + final(r) + official(r, hsr, tens) + (elim_section(r, J, hide, js, tens, drop, keep, ax, ax2) if J else "") + table(r, J) + rankings(r) + development(r) + scenarios(r) + upset(r) + comments(r)
            + "".join(f'<div class="warn">⚠ 確認: {e(x)}</div>' for x in chk) + "</div>")


def ecount(D, r):
    """一覧用: 消去候補A/B/展開注意の頭数"""
    if r.get("状態") != "ok": return "—"
    try:
        J = load_elim((D.get("meta") or {}).get("日付", ""), r)
    except Exception:
        return "—"
    c = [sum(1 for x in J.values() if x["判定"] == k) for k in ("消去候補A", "消去候補B", "展開注意")]
    return f"{c[0]}/{c[1]}/{c[2]}"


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
                f'<td>{e(up.get("段階"))}</td><td>{ecount(D, r)}</td><td class="warn">{warn}</td></tr>')
    head = ('<tr><th>発走</th><th>場</th><th>R</th><th class="l">レース名</th><th>頭数</th><th>評価</th><th>H7軸</th><th>SPL1位</th><th>SIM1 1位</th>'
            '<th>軸勝率</th><th>軸3着内</th><th>Q2</th><th>ペース</th><th>波乱度</th><th>消去候補<br>A/B/注意</th><th>注意</th></tr>')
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


# ── 消去候補（表示・絞り込みのみ。順位・確率・買い目は変えない） ──
ECLS = {"消去候補A": "eA", "消去候補B": "eB", "展開注意": "eC", "判断保留": "eD", "SPL低確率": "eL", "判定不能": "eU"}
DISCLAIMER = ("確率はすべて SPL の着順確率（1〜3着の同時確率）から集計した推定値で、的中を保証するものではない。"
              "各馬の勝率・3着内率を掛け合わせず、着順の組み合わせ（1着・2着・3着）ごとの確率を足している。")


def ebadge(c):
    if not c: return '<span class="mut">—</span>'
    return f'<span class="eb {ECLS[c]}">{EL.ICON[c]} {e(EL.LABEL[c])}</span>'


def first_head(r):
    """冒頭の「初めての条件の馬」: 断定できる馬の頭数（重複なし）と項目数"""
    if "初条件の頭数" not in r: return f'{len(r.get("初条件の馬", []))}頭'
    unk = len((r.get("初条件の分類") or {}).get("履歴不足で不明", []))
    return (f'{r["初条件の頭数"]}頭（該当 {r["初条件の項目数"]}項目）' + (f'・履歴不足で不明 {unk}頭' if unk else ""))


def first_detail(r):
    by = r.get("初条件の分類") or {}
    if not by: return ""
    hm = {int(h["馬番"]): h for h in r.get("horses", [])}
    li = "".join(f'<li>{e(k)}{"（初条件と断定しない）" if k in EL.UNKNOWN else ""}: {len(v)}頭 — ' +
                 "、".join(f'{n} {e(hm[n]["馬名"])}' for n in v if n in hm) + "</li>" for k, v in by.items())
    return ('<details style="margin-top:6px"><summary>初条件の内訳（「通算成績上で初」＝手元の記録で確認できる範囲で初。地方・海外の記録が欠ける場合がある）</summary>'
            f'<ul>{li}</ul></details>')


def load_hs_race(d, rid):
    p = BASE / "results" / d / "hs" / "races.json"
    if not p.exists(): return None
    try:
        return next((x for x in json.loads(p.read_text(encoding="utf-8"))["races"] if x["race_id"] == rid), None)
    except Exception:
        return None


def load_tens(d, rid, hs_dir=None):
    try:
        x = EL.load_tensor(hs_dir or BASE / "results" / d / "hs", rid)
        return EL.Tens(*x) if x else None
    except Exception:
        return None


def load_elim(d, r):
    """固定済みの判定（results/{日付}/sim1/消去判定/消去判定.json）があればそれを、無ければ SIM1 の記録から計算"""
    p = BASE / "results" / d / "sim1" / "消去判定" / "消去判定.json"
    if p.exists():
        try:
            js = json.loads(p.read_text(encoding="utf-8"))
            x = js["races"].get(r["race_id"])
            if x: return {int(k): v for k, v in x["horses"].items()}
        except Exception:
            pass
    hsr = load_hs_race(d, r["race_id"])
    return EL.judge_race(EL.normalize(r, hsr), {int(h["馬番"]): h.get("SPL3着内率") for h in (hsr or {}).get("horses", [])})


def _relink(r, J):
    """判定は固定済みのものを使い、食い違う情報・理由は勝率順に直した SPL 順位で作り直す"""
    K = EL.judge_race(r, {int(h["馬番"]): (J.get(int(h["馬番"])) or {}).get("SPL3着内確率") for h in r.get("horses", [])})
    for n, x in K.items():
        if n in J: x["判定"] = J[n]["判定"]; x["表示"] = EL.LABEL[x["判定"]]; x["印"] = EL.ICON[x["判定"]]; x["過去"] = EL.PAST.get(x["判定"], "")
    return K


def official(r, hsr, X):
    """正式な買い目（H7 三連複1軸6点）の推定的中確率。利用者の検討用とは別"""
    if r.get("状態") != "ok": return ""
    tk = (hsr or {}).get("買い目") or []
    if not tk: return ""
    rows, tot = [], 0.0
    for t in tk:
        c = [int(x) for x in t["組"].split("-")]
        p = X.trio(c) if X else t.get("SPL的中確率")
        tot += p or 0
        rows.append(f'<tr><td class="l seq">{e(t["組"])}</td><td>{e(t.get("H7順位"))}</td><td>{pct(p, 2)}</td><td>{num(t.get("オッズ"), 1)}</td></tr>')
    src = "着順確率から集計" if X else "HS の記録（予想時に着順確率から集計した値）"
    return ('<h3>正式な買い目の推定的中確率（H7 三連複1軸6点・本番の記録）</h3><div class="tw"><table><tr><th class="l">組</th><th>H7順位</th>'
            '<th>SPL 推定確率</th><th>オッズ</th></tr>' + "".join(rows) +
            f'<tr><th class="l">6点全体</th><td></td><td><b>{pct(tot, 2)}</b></td><td></td></tr></table></div>'
            f'<div class="mut">オッズ取得 {e((hsr or {}).get("オッズ取得時刻"))}・確率は{src}。6点は同時に当たらないので合計できる。'
            '期待値（確率×オッズ）で組を選ぶと確率を高く見すぎる傾向が過去の検証で出ているため、ここでは選別しない。買い目は自動では変えない。</div>')


def counts_html(r, J, S, X, ax=None, ax2=None):
    """残った馬 S の集計（Streamlit 用。report.html は同じ内容を JS で計算）"""
    H = sorted(r.get("horses") or [], key=lambda h: h["H7順位"])
    keep = [h for h in H if int(h["馬番"]) in S]; gone = [h for h in H if int(h["馬番"]) not in S]
    o = [f'<div>出走 {len(H)}頭・除外 {len(gone)}頭・残り <b>{len(keep)}頭</b>' + (f'（除外: {e(" ".join(str(h["馬番"]) for h in gone))}）' if gone else "") + '</div>']
    o.append('<div class="small">残り: ' + ("、".join(f'{h["馬番"]} {e(h["馬名"])}（H7 {h["H7順位"]}・SPL {e(h["SPL順位"])}・SIM1 {h["SIM1順位"]}）' for h in keep) or "なし") + '</div>')
    if r.get("H7軸") not in S: o.append('<div class="warn">⚠ 軸が除外候補に含まれています（H7 の軸・正式な買い目は変えない）</div>')
    if X is None:
        o.append('<div class="warn">着順確率の記録が無いため、残存確率・推定的中確率は算出不可（2026-12-27 より前の本番の記録には着順確率が保存されていない）。</div>')
        k = EL.combos(len(keep))
        o.append('<div class="small mut">組み合わせ数（参考）: ' + "・".join(f"{e(a)} {b}点" for a, b in k.items()) + '</div>')
        return "".join(o)
    R = X.remain(S); d = R["除外馬の3着内頭数"]
    o.append(f'<div class="kv" style="margin-top:6px"><div>勝ち馬残存確率: <b>{pct(R["P1"])}</b></div><div>1〜2着全頭残存確率: <b>{pct(R["P2"])}</b></div>'
             f'<div>1〜3着全頭残存確率: <b>{pct(R["P3"])}</b></div><div>取りこぼし確率: <b>{pct(R["取りこぼし"])}</b></div></div>'
             f'<div>除外した馬が3着以内に入る頭数: 0頭 {pct(d[0])}・1頭 {pct(d[1])}・2頭 {pct(d[2])}・3頭 {pct(d[3])}（合計 {pct(sum(d))}）</div>')
    o.append(bets_html(X.bets(S, ax, ax2)))
    base, imp = X.impact(S)
    rows = "".join(f'<tr><td>{h["馬番"]}</td><td class="l">{e(h["馬名"])}</td><td class="l">{ebadge(J[int(h["馬番"])]["判定"])}</td>'
                   f'<td>{"残り" if int(h["馬番"]) in S else "除外中"}</td><td>{e(imp[int(h["馬番"])][0])} {imp[int(h["馬番"])][1] * 100:.1f}pt</td></tr>' for h in H)
    o.append('<details><summary>1頭だけ外す／戻すと 1〜3着全頭残存確率はどう変わるか</summary><div class="tw"><table><tr><th>馬番</th><th class="l">馬名</th>'
             f'<th class="l">判定</th><th>今</th><th>変化</th></tr>{rows}</table></div><div class="mut">今の残り（{pct(base)}）が基準。各馬の3着内確率ではなく、着順確率から計算。</div></details>')
    o.append(f'<div class="mut">{DISCLAIMER}</div>')
    return "".join(o)


def bets_html(B):
    rows = []
    for b in B:
        pr = "—" if b.get("確率") is None else pct(b["確率"])
        rows.append(f'<tr><td class="l">{e(b["方式"])}</td><td>{e(b["軸"]) if b["軸"] else "—"}</td><td class="l small">{e(" ".join(map(str, b["相手"]))) or "—"}</td>'
                    f'<td>{b["点数"]}</td><td>{b["総額"]:,}円</td><td><b>{pr}</b>{(" <span class=warn>" + e(b["警告"]) + "</span>") if b.get("警告") else ""}</td></tr>')
    return ('<h4>個人検討用の買い方（残った馬だけ・本番の記録には入れない）</h4><div class="tw"><table><tr><th class="l">買い方</th><th>軸</th><th class="l">相手・対象</th>'
            '<th>点数</th><th>総額(1点100円)</th><th>1点以上当たる推定確率</th></tr>' + "".join(rows) + '</table></div>'
            '<div class="mut">相手 = 残った馬から軸を除いた全頭。BOX と流しは、当たる着順の組み合わせを重複なく足している（買い目ごとの確率を単純に合計していない）。</div>')


def elim_section(r, J, hide=(), js=False, X=None, drop=(), keep=(), ax=None, ax2=None):
    """【消去候補】・絞り込み・残存確率・全頭表。js=True なら report.html 用（ブラウザ内で計算・外部通信なし）"""
    hide = set(hide); H = sorted(r.get("horses") or [], key=lambda h: h["H7順位"])
    J = _relink(r, J)
    s = ['<h3>【消去候補】（馬ごとの判定・表示のみ）</h3><div class="mut">SIM1 の分類「⑥複数の展開で厳しい」と SPL の3着内確率だけで判定。'
         '馬の判定（🔴消去候補A など）はレースの評価 S/A/B とは別物。順位・確率・買い目は変えず、候補を買い目から自動で外すこともしない。</div><div class="card">']
    any_ = False
    for c in ("消去候補A", "消去候補B", "展開注意", "判断保留"):
        xs = [J[int(h["馬番"])] for h in H if J[int(h["馬番"])]["判定"] == c]
        if not xs: continue
        any_ = True
        s.append(f'<div>{ebadge(c)} <span class="mut">{e(EL.PAST[c])}</span><br>' + "、".join(
            f'{x["馬番"]} {e(x["馬名"])}（{pct(x["SPL3着内確率"])}）' for x in sorted(xs, key=lambda x: x["SPL3着内確率"] or 0)) + '</div>')
    lo = [J[int(h["馬番"])] for h in H if J[int(h["馬番"])]["判定"] == "SPL低確率"]
    if lo: s.append('<div>' + ebadge("SPL低確率") + ' <span class="mut">⑥ではないが SPL 3着内 5%以下（参考・消去候補Aには入れない）</span><br>'
                    + "、".join(f'{x["馬番"]} {e(x["馬名"])}（{pct(x["SPL3着内確率"])}）' for x in lo) + '</div>'); any_ = True
    un = [J[int(h["馬番"])] for h in H if J[int(h["馬番"])]["判定"] == "判定不能"]
    if un: s.append('<div>' + ebadge("判定不能") + ' <span class="mut">データ不足のため判定しない（消去候補にはしない）</span><br>'
                    + "、".join(f'{x["馬番"]} {e(x["馬名"])}' for x in un) + '</div>')
    if not any_ and not un: s.append('<div>該当なし</div>')
    s.append('</div>')
    con = [J[int(h["馬番"])] for h in H if J[int(h["馬番"])]["矛盾"]]
    if con:
        s.append('<details><summary>判定と食い違う情報（' + str(len(con)) + '頭・順位は自動では変えない）</summary><ul>' + "".join(
            f'<li>{x["馬番"]} {e(x["馬名"])} {ebadge(x["判定"])}: {e("・".join(x["矛盾"]))}</li>' for x in con) + '</ul></details>')
    rid = e(r.get("race_id"))
    S = EL.resolve(J, hide, drop, keep)
    if js:
        opts = "".join(f'<option value="{h["馬番"]}">{h["馬番"]} {e(h["馬名"])}</option>' for h in H)
        s.append(f'<div class="el" data-rid="{rid}"><b>絞り込み（表示だけ・再計算しない・ブラウザ内で計算）</b><br>'
                 + "".join(f'<label><input type="checkbox" class="elh" value="{c}"> {e(EL.LABEL[c])}を非表示</label>' for c in EL.HIDE_KEYS)
                 + '<button type="button" class="elreset">すべての絞り込みを解除</button>'
                 + f'<div style="margin-top:4px">個人検討の軸: <select class="elax"><option value="">（なし）</option>{opts}</select> '
                 f'2頭目: <select class="elax2"><option value="">（なし）</option>{opts}</select> <span class="mut">初期値は H7 の軸と H7 2位</span></div>'
                 '<div class="mut">馬ごとの指定は下の表の「個別」欄（自動＝区分に従う／残す＝区分で外れても戻す／外す）。優先順位: 個別に外す ＞ 個別に残す ＞ 区分の非表示。</div>'
                 '<div class="elout"></div></div>')
    else:
        s.append(f'<div class="el"><b>絞り込み（表示だけ・再計算しない）</b>: 非表示 = {e("・".join(EL.LABEL[c] for c in EL.HIDE_KEYS if c in hide) or "なし")}'
                 + (f'・個別に外す {e(" ".join(map(str, sorted(drop))))}' if drop else "") + (f'・個別に残す {e(" ".join(map(str, sorted(keep))))}' if keep else "")
                 + counts_html(r, J, S, X, ax, ax2) + '</div>')
    rows = ['<div class="tw"><table class="elt" data-rid="' + rid + '"><tr><th>馬番</th><th class="l">馬名</th>' + ('<th>個別</th>' if js else '<th>今</th>') +
            '<th>人気</th><th>単勝</th><th>H7</th><th>SPL<br>勝率順</th><th>SPL<br>3着内</th><th>SIM1</th><th>スロー</th><th>平均</th><th>ハイ</th><th>Q2</th>'
            '<th class="l">消去判定</th><th class="l">判定理由</th><th class="l">注意事項</th></tr>']
    for h in H:
        x = J[int(h["馬番"])]; n = int(h["馬番"])
        cls = '' if js else (' class="out"' if n not in S else "")
        ctl = ('<td><select class="elind"><option value="auto">自動</option><option value="keep">残す</option><option value="drop">外す</option></select></td>' if js
               else f'<td>{"残り" if n in S else "除外中"}</td>')
        rows.append(f'<tr{cls} data-cat="{e(x["判定"]) if x["判定"] else ""}" data-num="{n}" data-name="{e(h["馬名"])}" data-h7="{h["H7順位"]}" '
                    f'data-spl="{e(h["SPL順位"])}" data-sim="{h["SIM1順位"]}"><td>{n}</td><td class="l">{e(h["馬名"])}</td>{ctl}'
                    f'<td>{e(h["人気"] and int(h["人気"]))}</td><td>{num(h["オッズ"], 1)}</td><td><b>{h["H7順位"]}</b></td><td>{e(h["SPL順位"])}</td>'
                    f'<td>{pct(x["SPL3着内確率"])}</td><td>{h["SIM1順位"]}</td><td>{e(h.get("スロー順位"))}</td><td>{e(h.get("平均順位"))}</td>'
                    f'<td>{e(h.get("ハイ順位"))}</td><td>{e(h["Q2"])}</td><td class="l">{ebadge(x["判定"])}</td>'
                    f'<td class="l small mut">{e(x["判定理由"])}</td><td class="l small">{e(x["注意事項"])}</td></tr>')
    rows.append('</table></div>')
    out = "".join(s) + '<h4>全馬の消去判定（並びは H7 の順位・除外中の馬は薄く表示）</h4>' + "".join(rows)
    if js: out += js_data(r, J, X)
    return out


def js_data(r, J, X):
    """report.html の計算用データ（着順確率は 1着×2着×3着 の順に平らにしたもの）"""
    H = sorted(r.get("horses") or [], key=lambda h: h["H7順位"])
    d = dict(rid=r["race_id"], ax=r.get("H7軸"), ax2=(r.get("H7順") or [h["馬番"] for h in H])[1] if len(H) > 1 else None,
             h7=[int(h["馬番"]) for h in H],
             horses={str(int(h["馬番"])): dict(name=h["馬名"], cat=J[int(h["馬番"])]["判定"], h7=h["H7順位"], spl=h["SPL順位"], sim=h["SIM1順位"]) for h in H})
    if X is not None:
        d["nums"] = X.nums; d["T"] = [float(f"{v:.7g}") for v in X.T.reshape(-1)]
    return f'<script type="application/json" class="eldata" data-rid="{e(r["race_id"])}">' + json.dumps(d, ensure_ascii=False).replace("</", "<\\/") + '</script>'


ELIM_JS = r"""<script>
(function(){
 const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const pc=x=>x==null?'—':(x*100).toFixed(1)+'%';
 const C2=x=>x>=2?x*(x-1)/2:0, C3=x=>x>=3?x*(x-1)*(x-2)/6:0;
 document.querySelectorAll('.el[data-rid]').forEach(box=>{
  const rid=box.dataset.rid, D=JSON.parse(document.querySelector('script.eldata[data-rid="'+rid+'"]').textContent);
  const tb=document.querySelector('table.elt[data-rid="'+rid+'"]'), out=box.querySelector('.elout');
  const sa=box.querySelector('.elax'), sb=box.querySelector('.elax2');
  const init=()=>{ box.querySelectorAll('.elh').forEach(c=>c.checked=false); tb.querySelectorAll('.elind').forEach(s=>s.value='auto');
    sa.value=D.ax==null?'':String(D.ax); sb.value=D.ax2==null?'':String(D.ax2); };
  const nums=D.nums, n=nums?nums.length:0, T=D.T;
  const P=(f)=>{let s=0;for(let i=0;i<n;i++)for(let j=0;j<n;j++)for(let k=0;k<n;k++){const v=T[(i*n+j)*n+k];if(v&&f(i,j,k))s+=v}return s};
  const upd=()=>{
   const hide=new Set([...box.querySelectorAll('.elh:checked')].map(x=>x.value));
   const rows=[...tb.querySelectorAll('tr[data-num]')], S=new Set();
   rows.forEach(r=>{const m=r.querySelector('.elind').value, num=+r.dataset.num;
     const inS = m==='drop'?false:(m==='keep'?true:!hide.has(r.dataset.cat)); if(inS)S.add(num); r.classList.toggle('out',!inS)});
   const H=D.h7, keep=H.filter(x=>S.has(x)), gone=H.filter(x=>!S.has(x)), N=keep.length, hs=D.horses;
   let o='<div>出走 '+H.length+'頭・除外 '+gone.length+'頭・残り <b>'+N+'頭</b>'+(gone.length?'（除外: '+gone.join(' ')+'）':'')+'</div>';
   o+='<div class="small">残り: '+(keep.map(x=>esc(x+' '+hs[x].name)+'（H7 '+hs[x].h7+'・SPL '+hs[x].spl+'・SIM1 '+hs[x].sim+'）').join('、')||'なし')+'</div>';
   if(!S.has(D.ax)) o+='<div class="warn">⚠ 軸が除外候補に含まれています（H7 の軸・正式な買い目は変えない）</div>';
   if(!T){ o+='<div class="warn">着順確率の記録が無いため、残存確率・推定的中確率は算出不可。</div>'; out.innerHTML=o; return; }
   const inS=nums.map(x=>S.has(x));
   const P1=P((i,j,k)=>inS[i]), P2=P((i,j,k)=>inS[i]&&inS[j]), P3=P((i,j,k)=>inS[i]&&inS[j]&&inS[k]);
   const dist=[0,1,2,3].map(c=>P((i,j,k)=>(!inS[i])+(!inS[j])+(!inS[k])===c));
   o+='<div class="kv" style="margin-top:6px"><div>勝ち馬残存確率: <b>'+pc(P1)+'</b></div><div>1〜2着全頭残存確率: <b>'+pc(P2)+'</b></div><div>1〜3着全頭残存確率: <b>'+pc(P3)+'</b></div><div>取りこぼし確率: <b>'+pc(1-P3)+'</b></div></div>';
   o+='<div>除外した馬が3着以内に入る頭数: 0頭 '+pc(dist[0])+'・1頭 '+pc(dist[1])+'・2頭 '+pc(dist[2])+'・3頭 '+pc(dist[3])+'（合計 '+pc(dist.reduce((a,b)=>a+b,0))+'）</div>';
   const ax=sa.value===''?null:+sa.value, ax2=sb.value===''?null:+sb.value;
   const rowsB=[['馬連BOX','',keep,C2(N),P2],['馬単BOX','',keep,C2(N)*2,P2],['ワイドBOX','',keep,C2(N),P((i,j,k)=>inS[i]+inS[j]+inS[k]>=2)],
                ['三連複BOX','',keep,C3(N),P3],['三連単BOX','',keep,C3(N)*6,P3]];
   const axrow=(name,need2,cnt,f)=>{
     if(ax==null||(need2&&ax2==null)) return [name,'',[],0,null,'軸を選んでいない'+(need2?'（2頭目も必要）':'')];
     const axs=need2?[ax,ax2]:[ax];
     if(axs.some(x=>!S.has(x))) return [name,axs.join('・'),[],0,null,'軸が除外されているため計算しない'];
     if(need2&&ax===ax2) return [name,String(ax),[],0,null,'1頭目と2頭目が同じ'];
     const pt=keep.filter(x=>!axs.includes(x)).sort((a,b)=>a-b), pm=nums.map(x=>pt.includes(x)), A=nums.map(x=>x===ax), B=nums.map(x=>x===ax2), k=pt.length;
     return [name,axs.join('・'),pt,cnt(k),cnt(k)?P((i,j,l)=>f(A,B,pm,i,j,l)):0,''];
   };
   rowsB.push(axrow('三連複1軸流し',false,C2,(A,B,m,i,j,k)=>(A[i]&&m[j]&&m[k])||(A[j]&&m[i]&&m[k])||(A[k]&&m[i]&&m[j])));
   rowsB.push(axrow('三連複2軸流し',true,k=>k,(A,B,m,i,j,k)=>(A[i]||A[j]||A[k])&&(B[i]||B[j]||B[k])&&(m[i]||m[j]||m[k])));
   rowsB.push(axrow('三連単1着固定',false,k=>k*(k-1),(A,B,m,i,j,k)=>A[i]&&m[j]&&m[k]));
   rowsB.push(axrow('三連単1着2着固定',true,k=>k,(A,B,m,i,j,k)=>A[i]&&B[j]&&m[k]));
   rowsB.push(axrow('馬連1軸流し',false,k=>k,(A,B,m,i,j,k)=>(A[i]&&m[j])||(A[j]&&m[i])));
   rowsB.push(axrow('馬単1着固定',false,k=>k,(A,B,m,i,j,k)=>A[i]&&m[j]));
   rowsB.push(axrow('ワイド1軸流し',false,k=>k,(A,B,m,i,j,k)=>(A[i]||A[j]||A[k])&&(m[i]||m[j]||m[k])));
   o+='<h4>個人検討用の買い方（残った馬だけ・本番の記録には入れない）</h4><div class="tw"><table><tr><th class="l">買い方</th><th>軸</th><th class="l">相手・対象</th><th>点数</th><th>総額(1点100円)</th><th>1点以上当たる推定確率</th></tr>'
     +rowsB.map(b=>'<tr><td class="l">'+b[0]+'</td><td>'+(b[1]||'—')+'</td><td class="l small">'+(b[2].join(' ')||'—')+'</td><td>'+b[3]+'</td><td>'+(b[3]*100).toLocaleString()+'円</td><td><b>'+pc(b[4])+'</b>'+(b[5]?' <span class="warn">'+b[5]+'</span>':'')+'</td></tr>').join('')
     +'</table></div><div class="mut">相手 = 残った馬から軸を除いた全頭。当たる着順の組み合わせを重複なく足している（買い目ごとの確率を単純に合計していない）。</div>';
   const p3of=set=>{const m=nums.map(x=>set.has(x));return P((i,j,k)=>m[i]&&m[j]&&m[k])};
   o+='<details><summary>1頭だけ外す／戻すと 1〜3着全頭残存確率はどう変わるか</summary><div class="tw"><table><tr><th>馬番</th><th class="l">馬名</th><th>今</th><th>変化</th></tr>'
     +H.map(x=>{const s2=new Set(S); let lab,v; if(S.has(x)){s2.delete(x);lab='除外時の低下';v=P3-p3of(s2)}else{s2.add(x);lab='復活時の上昇';v=p3of(s2)-P3}
        return '<tr><td>'+x+'</td><td class="l">'+esc(hs[x].name)+'</td><td>'+(S.has(x)?'残り':'除外中')+'</td><td>'+lab+' '+(v*100).toFixed(1)+'pt</td></tr>'}).join('')
     +'</table></div><div class="mut">今の残り（'+pc(P3)+'）が基準。各馬の3着内確率ではなく、着順確率から計算。</div></details>';
   o+='<div class="mut">確率はすべて SPL の着順確率（1〜3着の同時確率）から集計した推定値で、的中を保証するものではない。</div>';
   out.innerHTML=o;
  };
  box.querySelectorAll('.elh').forEach(c=>c.addEventListener('change',upd));
  tb.querySelectorAll('.elind').forEach(c=>c.addEventListener('change',upd));
  [sa,sb].forEach(c=>c.addEventListener('change',upd));
  box.querySelector('.elreset').addEventListener('click',()=>{init();upd()});
  init(); upd();
 });
})();
</script>"""


def elim_page(D, EJ, HS=None, TS=None, title=None):
    """report.html（消去判定・残存確率つき・ブラウザ内で計算）。EJ = {race_id: {馬番: 判定}}・HS = HS の races.json・TS = {race_id: EL.Tens}"""
    m = D.get("meta", {}); hsr = {x["race_id"]: x for x in (HS or {}).get("races", [])}; TS = TS or {}
    t = title or f"SIM1 展開予想と消去候補 {m.get('日付', '')}"
    body = render_day(D, False)
    for r in sorted(D["races"], key=lambda r: (r.get("発走") or "", r["race_id"])):
        body += render_race(r, False, J=EJ.get(r["race_id"]), js=True, hsr=hsr.get(r["race_id"]), meta=m, tens=TS.get(r["race_id"]))
    rec = "".join(f"<li>{e(x)}</li>" for x in m.get("記録", []))
    return (f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(t)}</title><style>body{{margin:0;padding:12px 16px;background:#fff}}@media (prefers-color-scheme:dark){{body{{background:#161618}}}}{CSS}{DARK_CSS}</style></head>'
            f'<body>{body}<div class="s1"><h3>記録</h3><ul class="mut">{rec}<li>モデル版 {e(m.get("モデル版"))}</li></ul></div>{ELIM_JS}</body></html>')
