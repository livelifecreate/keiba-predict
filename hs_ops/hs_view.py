"""HS 運用レイヤーの表示（HTML 文字列を返すだけ。Streamlit の app.py と表示テストのページが共通で使う）。
外部ライブラリなし（json・html だけ）。色は明るい背景に濃い文字で固定（画面のテーマに左右されない）。"""
import html as _h
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OK, NG_, WARN = "#1a7f37", "#b3261e", "#9a6700"
CSS = """
<style>
.hs{font-family:-apple-system,BlinkMacSystemFont,"Hiragino Sans","Noto Sans JP",sans-serif;color:#1f2328;background:#ffffff;line-height:1.5;font-size:14px}
.hs .card{border:1px solid #d0d7de;border-radius:8px;padding:10px 12px;margin:8px 0;background:#ffffff}
.hs .top{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:baseline}
.hs .k{color:#59636e;font-size:12px}
.hs .v{font-weight:700;font-size:16px}
.hs .badge{display:inline-block;padding:2px 10px;border-radius:12px;font-weight:700;font-size:13px;margin-right:6px}
.hs .on{background:#dafbe1;color:#116329;border:1px solid #4ac26b}
.hs .off{background:#f6f8fa;color:#59636e;border:1px solid #d0d7de}
.hs .bon{background:#fff1d6;color:#7d4e00;border:1px solid #d4a72c}
.hs table{border-collapse:collapse;width:100%;font-size:13px}
.hs th{background:#f6f8fa;text-align:left;padding:5px 4px;border-bottom:2px solid #d0d7de;font-weight:600;font-size:12px}
.hs td{padding:5px 4px;border-bottom:1px solid #eaeef2;vertical-align:top;overflow-wrap:anywhere}
.hs table.fix{table-layout:fixed}
.hs .sub{color:#59636e;font-size:11px;font-weight:normal}
.hs .good{color:#1a7f37;font-size:12px}
.hs .bad{color:#b3261e;font-size:12px}
.hs .info{background:#eef6ff;border:1px solid #b6d7ff}
.hs details summary{cursor:pointer;color:#0b5cad;font-size:13px}
.hs td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.hs tr.ax td{background:#eaf5ff}
.hs tr.pt td{background:#f5faff}
.hs tr.hsb td{background:#fff1d6}
.hs tr.hsb td:first-child{border-left:4px solid #d4a72c}
.hs .note{color:#59636e;font-size:12px}
.hs .warn{color:#9a6700;font-size:12px}
.hs .att{color:#b3261e;font-size:12px}
.hs .det{color:#59636e;font-size:11px}
.hs h4{margin:4px 0 6px;font-size:15px}
.hs .scroll{overflow-x:auto}
.hs .scroll{max-width:100%}
.hs .sp{display:none}
.hs .hc{border:1px solid #d0d7de;border-radius:8px;padding:8px 10px;margin:6px 0}
.hs .hc.ax{background:#eaf5ff;border-color:#8cc4ff}
.hs .hc.pt{background:#f5faff}
.hs .hc .l1{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.hs .hc .rk{font-weight:700;font-size:16px}
.hs .hc .nm2{font-weight:700;font-size:15px}
.hs .hc .l2{display:flex;flex-wrap:wrap;gap:2px 12px;font-size:12px;color:#1f2328;margin:4px 0}
.hs .hc .l2 span b{font-weight:700}
@media (max-width:700px){
 .hs{font-size:13px}
 .hs .pc{display:none}
 .hs .sp{display:block}
 .hs .v{font-size:14px}
 .hs .card{padding:8px}
 .hs table.tk th:nth-child(2),.hs table.tk td:nth-child(2),.hs table.tk th:nth-child(5),.hs table.tk td:nth-child(5),
 .hs table.tk th:nth-child(7),.hs table.tk td:nth-child(7),.hs table.tk th:nth-child(9),.hs table.tk td:nth-child(9){display:none}
 .hs table.sm th:nth-child(6),.hs table.sm td:nth-child(6),.hs table.sm th:nth-child(7),.hs table.sm td:nth-child(7),
 .hs table.sm th:nth-child(9),.hs table.sm td:nth-child(9),.hs table.sm th:nth-child(10),.hs table.sm td:nth-child(10){display:none}
 .hs table.rc th:nth-child(3),.hs table.rc td:nth-child(3),.hs table.rc th:nth-child(6),.hs table.rc td:nth-child(6),
 .hs table.rc th:nth-child(7),.hs table.rc td:nth-child(7),.hs table.rc th:nth-child(n+10),.hs table.rc td:nth-child(n+10){display:none}
}
</style>"""


def e(x): return _h.escape("" if x is None else str(x))


def pct(x, d=1): return "—" if x is None else f"{x * 100:.{d}f}%"


def yen(x): return "—" if x is None else f"{int(round(x)):,}円"


def odds(x): return "—" if x is None else f"{x:.1f}倍"


def verified():
    try: return json.loads((HERE / "verified.json").read_text(encoding="utf-8"))
    except Exception: return None


def badge(on, txt_on, txt_off, cls_on="on"):
    return f"<span class='badge {cls_on if on else 'off'}'>{e(txt_on if on else txt_off)}</span>"


def render_info(x):
    """当日の情報（本番CSVの馬場・ペース想定・馬場傾向・案G の注記）。表示だけで点数・順位・買い目には使わない"""
    if not x: return ""
    o = ["<div class='card info'><h4>当日の情報（表示のみ）</h4>"]
    if x.get("馬場"): o.append(f"<div><b>馬場</b>: {e(x['馬場'])}（JRA 出馬表・予想時点）</div>")
    else: o.append("<div><b>馬場</b>: 予想時点で取得できず</div>")
    for l in x.get("ペース") or []: o.append(f"<div>{e(l.strip())}</div>")
    if x.get("馬場傾向"): o.append(f"<div><b>本日の馬場傾向</b>: {e(x['馬場傾向'])}</div>")
    if x.get("案G注記"):
        o.append("<details style='margin-top:4px'><summary>案G の注記（軸の参考など・案G の順位が基準）</summary><ul style='margin:4px 0;padding-left:18px'>"
                 + "".join(f"<li class='note'>{e(c)}</li>" for c in x["案G注記"]) + "</ul></details>")
    o.append("</div>")
    return "".join(o)


def render_race(r, meta=None, extra=None):
    """1レース分（最上部の要約・当日の情報・買い目・HS-A/HS-B の集計・全頭ランキング・参考）。
    extra = 本番CSVから読んだ表示専用の情報（馬場・ペース・強み弱み）。無ければ出さない"""
    o = []
    extra = extra or {}
    notes = extra.get("強み弱み") or {}
    if meta and meta.get("テスト"):
        o.append(f"<div class='card' style='border-color:#d4a72c;background:#fff8e6'>{e(meta.get('注'))}</div>")
    st = f"{r['場']}{r['R']}R {r['レース名']}（{r['芝ダ']}{r['距離']}m・{r['クラス']}・予想時点{r['予想時点頭数']}頭）"
    o.append("<div class='card'>")
    o.append(f"<div class='top'><div><span class='k'>レース</span><br><span class='v'>{e(st)}</span></div>"
             f"<div><span class='k'>発走</span><br><span class='v'>{e(r['発走'])}</span></div>"
             f"<div><span class='k'>H7 の軸</span><br><span class='v'>{r['H7軸']}番</span></div>"
             f"<div><span class='k'>SPL 勝率1位</span><br><span class='v'>{r['SPL勝率1位']}番</span></div></div>")
    o.append("<div style='margin:8px 0 4px'>"
             + badge(r["一致"], "両モデル一致", "両モデル不一致")
             + badge(r["HS_A"], "HS-A 対象", "HS-A 見送り")
             + badge(r["HS_B"], f"HS-B 対象（{len(r['記録']['HS_B'])}点）", "HS-B 見送り", "bon") + "</div>")
    if r["HS_A理由"] or r["HS_B理由"]:
        o.append(f"<div class='note'>見送りの理由: {e(r['HS_B理由'] or r['HS_A理由'])}</div>")
    o.append(f"<div class='top' style='margin-top:6px'>"
             f"<div><span class='k'>軸の勝率</span><br><span class='v'>{pct(r['軸勝率'])}</span></div>"
             f"<div><span class='k'>軸の連対率</span><br><span class='v'>{pct(r['軸連対率'])}</span></div>"
             f"<div><span class='k'>軸の3着内率</span><br><span class='v'>{pct(r['軸3着内率'])}</span></div>"
             f"<div><span class='k'>相手4頭の捕捉率（軸が3着内のとき）</span><br><span class='v'>{pct(r['相手捕捉率'])}</span></div>"
             f"<div><span class='k'>三連複6点の推定的中率</span><br><span class='v'>{pct(r['六点推定的中率'])}</span></div></div>")
    o.append("<div class='warn' style='margin-top:4px'>※確率はすべて当日のモデル（SPL）の推定値。検証済みの実績ではありません。</div></div>")
    o.append(render_info(extra))

    # 買い目
    o.append("<div class='card'><h4>三連複1軸6点（H7 1位軸 - 2〜5位）各100円</h4><div class='scroll'><table class='tk'><tr>"
             "<th>組（馬番）</th><th>H7順位</th><th>オッズ</th><th>100円の払戻</th><th>HS-A</th><th>HS-B</th><th>P1と共通</th><th>トリガミ</th><th>推定的中確率</th></tr>")
    for t in r["買い目"]:
        tg = []
        if t["トリガミ_HS_A"]: tg.append("HS-A")
        if t["トリガミ_HS_B"]: tg.append("HS-B")
        o.append(f"<tr class='{'hsb' if t['HS_B'] else ''}'><td><b>{e(t['組'])}</b></td><td>{e(t['H7順位'])}</td>"
                 f"<td class='n'>{odds(t['オッズ'])}</td><td class='n'>{yen(t['払戻100円'])}</td>"
                 f"<td>{'○' if t['HS_A'] else '—'}</td><td>{'◎' if t['HS_B'] else '—'}</td><td>{'共通' if t['P1共通'] else '独自'}</td>"
                 f"<td style='color:{NG_ if tg else '#59636e'}'>{e('あり（' + '・'.join(tg) + '）') if tg else 'なし'}</td>"
                 f"<td class='n'>{pct(t['SPL的中確率'])}</td></tr>")
    o.append("</table></div><div class='note'>色付きの行 = HS-B（H7独自＝P1の6点と共通でない組）。HS-B は HS-A の一部なので、"
             "<b>購入するのは HS-A か HS-B のどちらか一方</b>（両方を足して買わない）。トリガミ = 当たっても払戻が投資額（HS-A 600円・HS-B は点数×100円）未満。</div></div>")

    # 集計
    def row(name, s, on):
        if not s: return f"<tr><td><b>{name}</b></td><td colspan='9' class='note'>買い目なし</td></tr>"
        ev = s["推定期待ROI"]
        return (f"<tr><td><b>{name}</b>{'' if on else '<br><span class=note>（見送り）</span>'}</td><td class='n'>{s['点数']}点</td><td class='n'>{yen(s['投資'])}</td>"
                f"<td class='n'>{yen(s['最低払戻'])}</td><td class='n'>{yen(s['最高払戻'])}</td><td class='n'>{pct(s['最低ROI'], 0)}</td><td class='n'>{pct(s['最高ROI'], 0)}</td>"
                f"<td class='n'>{pct(s['推定的中率'])}</td><td class='n'>{pct(ev, 0) if ev is not None else '算出不可'}</td><td>{e(s['オッズ取得時刻'][5:16]) if s['オッズ取得時刻'] else '—'}</td></tr>")
    o.append("<div class='card'><h4>HS-A・HS-B の買い目の集計（オッズは記録時点の発売中オッズ）</h4><div class='scroll'><table class='sm'><tr><th>方式</th><th>点数</th><th>投資額</th>"
             "<th>最低払戻</th><th>最高払戻</th><th>的中時の最低ROI</th><th>的中時の最高ROI</th><th>推定的中率</th><th>推定期待ROI</th><th>オッズ取得</th></tr>"
             + row("HS-A（的中率重視）", r["集計_HS_A"], r["HS_A"]) + row("HS-B（回収率重視）", r["集計_HS_B"], r["HS_B"]) + "</table></div>"
             "<div class='warn'>推定的中率・推定期待ROI は当日のモデル推定。過去の検証では「確率×オッズ」の期待ROIは実績より高く出ており（第3次: 推定186%・実績109%）、"
             "購入判断の根拠にはしません。オッズは発走までに変わります。</div>")
    v = verified()
    if v:
        A, B = v["方式"].get("HS-A"), v["方式"].get("HS-B")
        def vt(x): return (f"{x['R']}R・的中{x['的中率']}%・ROI {x['ROI']}%（選定{x['ROI_選定']}%／評価{x['ROI_評価']}%／実戦{x['ROI_実戦']}%）・高配当上位3R除外 {x['高配当上位3R除外ROI']}%")
        o.append(f"<div class='note' style='margin-top:6px'><b>検証済みの過去実績</b>（{e(v['出典'])}）<br>HS-A: {e(vt(A))}<br>HS-B: {e(vt(B))}<br>"
                 f"<span class='warn'>{e(v['注意'])}</span></div>")
    o.append("</div>")

    # 全頭ランキング（列をまとめて画面幅に収める）
    cols = [("順位", "4%"), ("馬番", "4%"), ("馬名", "12%"), ("能力", "5%"), ("H7 軸/相手", "7%"), ("SPL 勝/連/3内", "9%"),
            ("P1/G0", "5%"), ("人気", "6%"), ("調教", "7%"), ("強み", "21%"), ("弱み・注目", "20%")]
    o.append("<div class='card'><h4>全頭ランキング（H7 の最終順位）</h4><div class='scroll pc'><table class='fix'><tr>"
             + "".join(f"<th style='width:{w}'>{c}</th>" for c, w in cols) + "</tr>")
    cards = []
    for h in r["horses"]:
        cl = "ax" if h["H7順位"] == 1 else ("pt" if h["H7順位"] <= 5 else "")
        nt = notes.get(str(h["馬番"])) or {}
        def bl(t, c): return "".join(f"<div class='{c}'>・{e(z.strip())}</div>" for z in str(t or "").split("／") if z.strip() and z.strip() != "—")
        att = f"<div class='att'>{e(h['注目'])}</div>" if h["注目"] else ""
        det = f"<div class='det'>{e(h['注目詳細'])}</div>" if h["注目詳細"] else ""
        ab = "—" if h["能力指数v3"] is None else f"{h['能力指数v3']:.1f}"
        ninki = "—" if h["単勝人気"] is None else f"{h['単勝人気']}人気"
        o.append(f"<tr class='{cl}'><td class='n'><b>{h['H7順位']}</b></td><td class='n'>{h['馬番']}</td>"
                 f"<td><b>{e(h['馬名'])}</b>" + (f"<div class='sub'>{e(nt.get('脚質'))}</div>" if nt.get("脚質") else "") + "</td>"
                 f"<td class='n'>{ab}</td><td class='n'>{h['H7軸点']:+.2f}<div class='sub'>{h['H7相手点']:+.2f}</div></td>"
                 f"<td class='n'>{pct(h['SPL勝率'])}<div class='sub'>{pct(h['SPL連対率'])}・{pct(h['SPL3着内率'], 0)}</div></td>"
                 f"<td class='n'>{h['P1順位']}<div class='sub'>G0 {h['G0順位']}</div></td>"
                 f"<td class='n'>{odds(h['単勝オッズ'])}<div class='sub'>{ninki}</div></td><td>{e(h['調教'])}</td>"
                 f"<td>{bl(nt.get('強み'), 'good')}</td><td>{att}{bl(nt.get('弱み'), 'bad')}{det}</td></tr>")
        cards.append(f"<div class='hc {cl}'><div class='l1'><span class='rk'>{h['H7順位']}位</span><span class='nm2'>{h['馬番']} {e(h['馬名'])}</span>"
                     f"<span class='sub'>{odds(h['単勝オッズ'])}・{ninki}</span>" + (f"<span class='sub'>{e(nt.get('脚質'))}</span>" if nt.get("脚質") else "") + "</div>"
                     f"<div class='l2'><span>勝率 <b>{pct(h['SPL勝率'])}</b></span><span>連対 {pct(h['SPL連対率'])}</span><span>3着内 {pct(h['SPL3着内率'])}</span>"
                     f"<span>能力 {ab}</span><span>P1 {h['P1順位']}位</span><span>G0 {h['G0順位']}位</span><span>調教 {e(h['調教'])}</span></div>"
                     f"{bl(nt.get('強み'), 'good')}{att}{bl(nt.get('弱み'), 'bad')}{det}</div>")
    o.append("</table></div><div class='sp'>" + "".join(cards) + "</div><div class='note'>青 = 軸（H7 1位）、薄い青 = 相手（2〜5位）。H7 は上が軸点・下が相手点（レース内の偏差・0が平均）。"
             "SPL は上が勝率・下が連対率・3着内率。P1/G0 = 予測人気の順位／本番の案G の順位。人気・オッズは記録時点の発売中オッズ。"
             "強み・弱み（本番の案G の CSV）と注目の条件変更（赤字）は表示だけで、点数・順位・買い目には使っていません。</div></div>")

    # 参考
    ref = r["参考"]
    um = "　".join(f"{e(x['組'])}（{odds(x['オッズ'])}）" for x in ref["馬連4点"])
    o.append(f"<div class='card'><h4>参考（購入指示ではありません）</h4>"
             f"<div>馬連4点（H7 1位軸 - 2〜5位）: {um}</div><div>馬単4点（1位→2〜5位・オッズ未記録）: {e('　'.join(ref['馬単4点']))}</div>"
             f"<div>三連複6点（H7）: {e('　'.join(x['組'] for x in r['買い目']))}</div>"
             f"<div class='note'>P1（予測人気）の6点: {e('　'.join(ref['P1の6点']))}<br>比較用 G0（本番の案G）の6点: {e('　'.join(ref['G0の6点']) or '—')}</div>"
             + (("<div class='warn'>重賞（出走予定14頭以上）は上の「重賞専用・検証運用」の買い目カードが標準予想（H7＋SPL方式）。この欄の H7 の6点は並行記録の A。</div>"
                 if r.get("重賞専用") or (r["重賞"] and r["予想時点頭数"] >= 14) else "<div class='warn'>重賞（14頭未満）は購入対象外（参考表示のみ）。</div>") if r["重賞"] else "") + "</div>")
    return CSS + "<div class='hs'>" + "".join(o) + "</div>"


def render_summary(S):
    """これまでの記録（hs_score.py が results/hs_summary.json に書く）"""
    if not S or not S.get("方式"): return ""
    o = [f"<div class='card'><h4>これまでの記録（{e(S.get('期間', ''))}・各100円・予想時点で固定した買い目）</h4><div class='scroll'><table class='rc'><tr><th>方式</th><th>対象R</th><th>見送りR</th>"
         "<th>的中R</th><th>的中率</th><th>投資</th><th>払戻</th><th>収支</th><th>ROI</th><th>最大連敗</th><th>最大ドローダウン</th><th>上位1件除外ROI</th><th>上位3件除外ROI</th><th>トリガミ率</th></tr>"]
    for m in S["方式"]:
        x = S["方式"][m]
        o.append(f"<tr><td><b>{e(m)}</b></td>" + "".join(f"<td class='n'>{e(x.get(k))}</td>" for k in
                 ("対象R", "見送りR", "的中R", "的中率", "投資", "払戻", "収支", "ROI", "最大連敗", "最大ドローダウン", "上位1件除外ROI", "上位3件除外ROI", "トリガミ率")) + "</tr>")
    o.append(f"</table></div><div class='note'>{e(S.get('注', ''))}</div></div>")
    return CSS + "<div class='hs'>" + "".join(o) + "</div>"


def render_page(races_json, summary=None, title="HS 予想"):
    """表示テスト用の単独ページ（全レース）"""
    m = races_json["meta"]
    body = [f"<h2 style='font-family:sans-serif'>{e(title)}（{e(m['日付'])}・記録時刻 {e(m['記録時刻'])}）</h2>"]
    if summary: body.append(render_summary(summary))
    for r in races_json["races"]:
        body.append(f"<h3 style='font-family:sans-serif;margin-top:28px;border-top:3px solid #1f2328;padding-top:8px'>{e(r['場'])}{r['R']}R {e(r['レース名'])}</h3>")
        body.append(render_race(r, m))
    return ("<!doctype html><html lang='ja'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>HS予想 表示テスト</title></head><body style='background:#ffffff;margin:0 auto;max-width:1200px;padding:12px 16px'>{''.join(body)}</body></html>")
