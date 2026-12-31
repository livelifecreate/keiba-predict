"""各レースの上部に出す「買い目カード」と「H7・SPL の2つの順位表」（表示だけ・2026-12-31〜）。

  - 買い目カード: 購入判定・採用ロジック・券種・軸・相手4頭・点数・金額・6通りの組（馬番の昇順）。オッズは予想時点の記録があるときだけ。
  - H7 の順位表（H7 の順）と SPL の順位表（SPL 3着内確率の降順）を別々に並べる。PC は左右、スマートフォンは上下。上位6頭＋全頭は折りたたみ。
  - 色: 赤 = 正式な軸、緑 = 正式な相手、橙 = SIM 伏兵候補（SIM1 の注目穴馬）、灰 = 消去候補（SIM1 の消去候補A・B）。色だけでなく文字も出す。
  - SIM の情報は参考。正式な買い目には自動で入れない。
予想の値・順位・買い目の計算はしない（races.json と SIM1 の記録を読むだけ。重賞専用の選び方は graded.py）。"""
import html as _h
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path: sys.path.insert(0, str(HERE))
import graded as GR   # noqa: E402

CSS = """
<style>
.rt{font-family:-apple-system,BlinkMacSystemFont,"Hiragino Sans","Noto Sans JP",sans-serif;color:#1f2328;background:#ffffff;line-height:1.5;font-size:14px}
.rt .bc{border:2px solid #1f2328;border-radius:10px;padding:12px 14px;margin:8px 0;background:#ffffff}
.rt .bc.gr{border-color:#7d4e00;background:#fffaf0}
.rt .bc.off{border-color:#8c959f;background:#f6f8fa}
.rt .jd{display:inline-block;font-weight:700;font-size:15px;padding:3px 12px;border-radius:14px;margin:0 8px 6px 0}
.rt .jd.buy{background:#dafbe1;color:#116329;border:1px solid #4ac26b}
.rt .jd.gr{background:#fff1d6;color:#7d4e00;border:1px solid #d4a72c}
.rt .jd.skip{background:#eaeef2;color:#424a53;border:1px solid #afb8c1}
.rt .lg{font-size:20px;font-weight:700;margin:2px 0}
.rt .ln{font-size:17px;margin:2px 0}
.rt .ln b{font-size:19px}
.rt .k{color:#59636e;font-size:12px}
.rt .mut{color:#59636e;font-size:12px}
.rt .warn{color:#9a6700;font-size:12px}
.rt .cmb{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:4px 12px;margin:8px 0 2px}
.rt .cmb div{font-size:17px;font-weight:700;font-variant-numeric:tabular-nums;border-bottom:1px solid #eaeef2;padding:2px 0}
.rt .cmb span{font-size:12px;font-weight:normal;color:#59636e;margin-left:6px}
.rt .rk2{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:8px 0}
.rt .box{border:1px solid #d0d7de;border-radius:8px;padding:8px 10px;background:#ffffff;min-width:0}
.rt h4{margin:2px 0 6px;font-size:15px}
.rt table{border-collapse:collapse;width:100%;font-size:13px;table-layout:fixed}
.rt th{background:#f6f8fa;text-align:left;padding:4px 3px;border-bottom:2px solid #d0d7de;font-weight:600;font-size:11px}
.rt td{padding:4px 3px;border-bottom:1px solid #eaeef2;vertical-align:middle;overflow-wrap:anywhere}
.rt td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.rt td.nm{font-weight:700}
.rt tr.ax td{background:#fde2e1}
.rt tr.ax td:first-child{border-left:5px solid #b3261e}
.rt tr.pt td{background:#dcf5e3}
.rt tr.pt td:first-child{border-left:5px solid #1a7f37}
.rt tr.dk td{background:#ffe8cc}
.rt tr.dk td:first-child{border-left:5px solid #b35900}
.rt tr.el td{background:#eceff1;color:#57606a}
.rt tr.el td:first-child{border-left:5px solid #8c959f}
.rt .tg{display:inline-block;font-size:11px;font-weight:700;padding:0 6px;border-radius:9px;margin:1px 3px 1px 0;white-space:nowrap}
.rt .tg.ax{background:#b3261e;color:#ffffff}
.rt .tg.pt{background:#1a7f37;color:#ffffff}
.rt .tg.dk{background:#b35900;color:#ffffff}
.rt .tg.el{background:#6e7781;color:#ffffff}
.rt details summary{cursor:pointer;color:#0b5cad;font-size:13px;margin:4px 0}
.rt .cp{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.rt .cp div{border:1px solid #d0d7de;border-radius:6px;padding:6px 8px}
.rt .d20{border:2px dashed #8250df;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fbf8ff}
.rt .d20 .jd{background:#f0e6ff;color:#5a32a3;border:1px solid #a371f7}
.rt .d20 .big{font-size:19px;font-weight:700;margin:2px 0}
.rt .d20 .gd{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:4px 10px;margin:6px 0}
.rt .d20 .gd div{border-bottom:1px solid #eaeef2;padding:2px 0;font-variant-numeric:tabular-nums}
.rt .d20 ul{margin:2px 0 4px 18px;padding:0}
.rt .d20 li{margin:1px 0}
@media (max-width:760px){
 .rt .rk2{grid-template-columns:1fr}
 .rt .cp{grid-template-columns:1fr}
 .rt .d20 .gd{grid-template-columns:repeat(2,minmax(0,1fr))}
 .rt .lg{font-size:18px}
 .rt .cmb{grid-template-columns:1fr}
 .rt .cmb div{font-size:15px}
 .rt table{font-size:12px}
}
</style>"""


def e(x): return _h.escape("" if x is None else str(x))


def c(n):
    """馬番を丸数字に（1〜20）"""
    n = int(n)
    return chr(0x2460 + n - 1) if 1 <= n <= 20 else f"({n})"


def pct(x): return "—" if x is None else f"{x * 100:.1f}%"


def _fs(k): return frozenset(int(v) for v in str(k).split("-"))


def odds_from_race(r):
    """races.json に記録された予想時点のオッズ（H7 の6点・馬連4点）だけを使う。推測はしない"""
    tri = {_fs(t["組"]): t["オッズ"] for t in r.get("買い目") or [] if t.get("オッズ")}
    um = {_fs(x["組"]): x["オッズ"] for x in (r.get("参考") or {}).get("馬連4点") or [] if x.get("オッズ")}
    return dict(三連複=tri, 馬連=um, 取得時刻=r.get("オッズ取得時刻") or "")


def plan(r):
    """→ dict(判定, 種類 buy/gr/skip, 論理, 軸, 相手, 組 [(frozenset, オッズ)], 理由, 記録)"""
    names = {h["馬番"]: h["馬名"] for h in r["horses"]}
    if GR.is_target(r):
        g = r.get("重賞専用") or GR.build(r, odds_from_race(r))
        b = g["方式"]["B"]["買い目"]
        out = dict(判定="重賞専用・検証運用（標準予想）", 種類="gr", 論理=g["論理"], 軸=g["軸"], 相手=g["SPL相手"],
                   組=[(_fs(t["組"]), t["オッズ"]) for t in b], 記録="予想時点で固定済み" if r.get("重賞専用") else "この日は記録前（表示のみ・並行記録なし）",
                   理由="G1・G2・G3 で出走予定14頭以上。収益の再現性は未確認のため、通常の購入対象とは別扱い。", 取得時刻=g.get("オッズ取得時刻", ""),
                   取消除外=g.get("取消除外とみなした馬") or [])
    else:
        od = odds_from_race(r); ax = r["H7順"][0]; pt = r["H7順"][1:5]
        if r.get("発走後"): j, kind, why = "対象外（発走後に作成）", "skip", "記録時刻より前に発走したレース"
        elif r.get("HS_A"): j, kind, why = "購入対象（HS-A・的中率重視）", "buy", "購入条件（2勝以上・10〜13頭・重賞以外）を満たし、H7 の軸と SPL 勝率1位が一致"
        elif r.get("購入条件"): j, kind, why = "見送り候補", "skip", r.get("HS_A理由") or ""
        elif r.get("重賞"): j, kind, why = "見送り（購入条件外）", "skip", f"重賞・出走予定{GR.n_runners(r)}頭（重賞専用は14頭以上のみ）"
        else: j, kind, why = "見送り（購入条件外）", "skip", r.get("HS_A理由") or "購入条件外"
        out = dict(判定=j, 種類=kind, 論理="H7方式（H7 1位軸・H7 2〜5位）" + ("" if kind == "buy" else "・参考"), 軸=ax, 相手=pt,
                   組=[(cc, od["三連複"].get(cc)) for cc in GR.trio(ax, pt)], 記録="", 理由=why, 取得時刻=od["取得時刻"], 取消除外=[])
    out["組"] = sorted({cc: o for cc, o in out["組"]}.items(), key=lambda x: sorted(x[0]))   # 重複なし・馬番の昇順
    out["名前"] = names
    return out


def card(r, p):
    nm = p["名前"]
    hd = f"【{p['論理']}】" if p["種類"] == "gr" else f"【{p['論理']}】"
    o = [f"<div class='bc {'gr' if p['種類'] == 'gr' else ('off' if p['種類'] == 'skip' else '')}'>"
         f"<span class='jd {p['種類']}'>{e(p['判定'])}</span><span class='mut'>{e(p['理由'])}</span>"
         f"<div class='lg'>{e(hd)}</div><div class='ln'>三連複1軸4頭流し</div>"
         f"<div class='ln'>軸　<b>{c(p['軸'])}{e(nm.get(p['軸']))}</b></div>"
         f"<div class='ln'>相手　<b>{'・'.join(c(x) for x in p['相手'])}</b>　<span class='mut'>{e('　'.join(c(x) + nm.get(x, '') for x in p['相手']))}</span></div>"
         f"<div class='ln'>{len(p['組'])}点×100円＝<b>{len(p['組']) * 100:,}円</b>"
         + ("" if p["種類"] != "skip" else "　<span class='mut'>（購入しない・参考）</span>") + "</div><div class='cmb'>"]
    for cc, od in p["組"]:
        s = "−".join(c(x) for x in sorted(cc))
        o.append(f"<div>{s}<span>{'%.1f倍・想定払戻 %s円' % (od, f'{int(round(od * 100)):,}') if od else 'オッズ未取得'}</span></div>")
    o.append("</div>")
    if any(od for _, od in p["組"]):
        o.append(f"<div class='mut'>オッズは予想時点の発売中オッズ（{e(p['取得時刻'][5:16])}）。発走までに変わります。想定払戻は100円あたり。</div>")
    else:
        o.append("<div class='mut'>オッズは予想時点の記録が無いため表示しません（推測値は出さない）。</div>")
    if p["種類"] == "buy" and r.get("HS_B"):
        hb = "　".join("−".join(c(x) for x in sorted(_fs(k))) for k in r["記録"]["HS_B"])
        o.append(f"<div class='mut' style='margin-top:4px'>回収率重視（HS-B）を選ぶ場合は {len(r['記録']['HS_B'])}点: {hb}（HS-A と HS-B はどちらか一方）</div>")
    if p["種類"] == "gr":
        o.append(f"<div class='warn' style='margin-top:4px'>重賞専用・検証運用: 第19次で見つけた方式で、将来の回収率は未確認です。自動購入はしません。{e(p['記録'])}。</div>")
        if p["取消除外"]: o.append(f"<div class='warn'>予想時点でオッズが無く取消・除外とみなした馬: {'・'.join(c(x) for x in p['取消除外'])}（頭数と相手の選出から除外）</div>")
    o.append("</div>")
    return "".join(o)


def roles(p, dark, elim):
    """→ {馬番: [(class, 文字)]}"""
    R = {}
    R.setdefault(p["軸"], []).append(("ax", "軸"))
    for x in p["相手"]: R.setdefault(x, []).append(("pt", "相手"))
    for x in dark: R.setdefault(x, []).append(("dk", "伏兵・採用済み" if x in p["相手"] or x == p["軸"] else "伏兵・追加検討"))
    for x, t in elim.items(): R.setdefault(x, []).append(("el", t))
    return R


def _rowcls(rl):
    for k in ("ax", "pt", "dk", "el"):
        if any(a == k for a, _ in rl): return k
    return ""


def _tags(rl): return "".join(f"<span class='tg {a}'>{e(t)}</span>" for a, t in rl)


def _ninki(h):
    return ("—" if h.get("単勝人気") is None else f"{h['単勝人気']}人気") + "<br>" + ("—" if h.get("単勝オッズ") is None else f"{h['単勝オッズ']:.1f}倍")


def rank_tables(r, p, R, top=6):
    hs = sorted(r["horses"], key=lambda h: h["H7順位"])
    spl = {n: i + 1 for i, n in enumerate(GR.spl_order(r))}
    by = {h["馬番"]: h for h in r["horses"]}

    def h7row(h):
        rl = R.get(h["馬番"], []); sc = h["H7軸点"] if h["H7順位"] == 1 else h["H7相手点"]
        return (f"<tr class='{_rowcls(rl)}'><td class='n'><b>{h['H7順位']}</b></td><td class='n'><b>{c(h['馬番'])}</b></td>"
                f"<td class='nm'>{e(h['馬名'])}<br>{_tags(rl)}</td><td class='n'>{sc:+.2f}</td><td class='n'>{_ninki(h)}</td></tr>")

    def splrow(n):
        h = by[n]; rl = R.get(n, [])
        return (f"<tr class='{_rowcls(rl)}'><td class='n'><b>{spl[n]}</b></td><td class='n'><b>{c(n)}</b></td><td class='nm'>{e(h['馬名'])}<br>{_tags(rl)}</td>"
                f"<td class='n'><b>{pct(h['SPL3着内率'])}</b></td><td class='n'>{pct(h['SPL勝率'])}</td><td class='n'>{pct(h['SPL連対率'])}</td>"
                f"<td class='n'>{'—' if h.get('単勝人気') is None else str(h['単勝人気']) + '人気'}</td></tr>")

    def tb(head, cols, rows):
        cg = "".join(f"<col style='width:{w}'>" for w in cols)
        th = "".join(f"<th>{x}</th>" for x in head)
        main = f"<table><colgroup>{cg}</colgroup><tr>{th}</tr>{''.join(rows[:top])}</table>"
        rest = (f"<details><summary>全頭を表示（残り{len(rows) - top}頭）</summary><table><colgroup>{cg}</colgroup><tr>{th}</tr>{''.join(rows[top:])}</table></details>"
                if len(rows) > top else "")
        return main + rest
    h7 = tb(["H7<br>順位", "馬番", "馬名", "H7<br>評価点", "人気<br>オッズ"], ["11%", "10%", "43%", "15%", "21%"], [h7row(h) for h in hs])
    sp = tb(["SPL<br>複勝順位", "馬番", "馬名", "3着内率", "勝率", "連対率", "人気"], ["11%", "9%", "30%", "14%", "12%", "12%", "12%"],
            [splrow(n) for n in GR.spl_order(r)])
    return (f"<div class='rk2'><div class='box'><h4>H7 の順位（最終順位）</h4>{h7}"
            "<div class='mut'>評価点: 1位は軸点、2位以下は相手点（どちらもレース内の偏差・0が平均）。人気・オッズは予想時点の発売中オッズ。</div></div>"
            f"<div class='box'><h4>SPL の順位（3着内確率の高い順）</h4>{sp}"
            "<div class='mut'>確率は当日のモデル（SPL）の推定値。SPL の順位は3着内確率の順（勝率の順ではない）。</div></div></div>")


def compare(r, p):
    nm = p["名前"]; s = GR.select(r); a, b = set(s["H7相手"]), set(s["SPL相手"])
    def ls(xs): return "・".join(f"{c(x)}{e(nm.get(x))}" for x in sorted(xs)) or "なし"
    same = "（H7 と SPL の相手4頭は同じ）" if a == b else "（H7 と SPL で相手が違う）"
    return (f"<div class='box'><h4>H7 と SPL の比較（軸 {c(s['軸'])} を除く上位4頭）{same}</h4><div class='cp'>"
            f"<div><span class='k'>両モデル共通</span><br>{ls(a & b)}</div><div><span class='k'>H7 のみ</span><br>{ls(a - b)}</div>"
            f"<div><span class='k'>SPL のみ（3着内確率）</span><br>{ls(b - a)}</div></div></div>")


def sim_box(p, dark, elim):
    nm = p["名前"]
    if dark is None: return "<div class='box'><h4>SIM の参考情報</h4><div class='mut'>この日は SIM1 の記録が無い。</div></div>"
    o = ["<div class='box'><h4>SIM の参考情報（正式な買い目には自動で入れない）</h4>"]
    if dark:
        for x in dark:
            st = "正式買い目に採用済み" if (x in p["相手"] or x == p["軸"]) else "追加検討候補（ユーザー判断・正式な買い目ではない）"
            o.append(f"<div><span class='tg dk'>伏兵</span>{c(x)}{e(nm.get(x))}: {st}</div>")
    else: o.append("<div class='mut'>SIM 伏兵候補なし</div>")
    if elim: o.append("<div>" + "　".join(f"<span class='tg el'>{e(t)}</span>{c(x)}{e(nm.get(x))}" for x, t in sorted(elim.items())) + "</div>")
    else: o.append("<div class='mut'>消去候補（A・B）なし</div>")
    o.append("<div class='mut'>伏兵 = H7 6〜10位で SIM1 の順位が3位以内の馬（SIM1 の注目穴馬）。消去候補 = SIM1 の消去候補A・B。詳しい展開は「展開・評価」のタブ。</div></div>")
    return "".join(o)


def load_dark20(d, rid):
    """results/{日付}/dark20/dark20.json の1レースと meta（無ければ None）"""
    import json
    f = HERE.parent / "results" / d / "dark20" / "dark20.json"
    try:
        J = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return None
    x = next((y for y in J["races"] if y["race_id"] == rid), None)
    return None if x is None else dict(x, _meta=J["meta"])


def _d20_horse(h, big=True):
    fo = h.get("複勝オッズ"); fo = f"{fo[0]:.1f}〜{fo[1]:.1f}倍" if fo else "記録なし"
    q2 = h.get("Q2") or "—"
    nk = f"{h['人気']}番人気（単勝 {h.get('単勝オッズ')}倍）" if h.get("人気") else "記録なし"
    o = [f"<div class='{'big' if big else 'ln'}'>{c(h['馬番'])}{e(h.get('馬名'))}　<span class='k'>{e(h['区分'])}</span></div>",
         "<div class='gd'>",
         f"<div><span class='k'>H7</span> {e(h['H7順位'])}位</div><div><span class='k'>SPL 3着内</span> {e(h['SPL3着内順位'])}位・{pct(h['SPL3着内率'])}</div>",
         f"<div><span class='k'>V3/M5/M6</span> {e(h.get('V3順位') or '—')}/{e(h.get('M5順位') or '—')}/{e(h.get('M6順位') or '—')}位</div>",
         f"<div><span class='k'>予想4角</span> {e(h.get('予想4角') or '—')}番手</div><div><span class='k'>予想上がり</span> {e(h.get('予想上がり順位') or '—')}位</div>",
         f"<div><span class='k'>Q2</span> {e(q2)}</div><div><span class='k'>人気</span> {e(nk)}</div>",
         f"<div><span class='k'>複勝</span> {e(fo)}</div></div>",
         f"<div>三連複（重賞専用 B）に{'含まれる' if h.get('三連複Bに含まれる') else '含まれない'}</div>"]
    if big:
        o.append("<div class='k'>根拠・プラス材料</div><ul>" + "".join(f"<li>{e(t)}</li>" for t in h.get("プラス材料", [])) + "</ul>")
        o.append("<div class='k'>注意材料</div><ul>" + "".join(f"<li>{e(t)}</li>" for t in h.get("注意材料", [])) + "</ul>")
    return "".join(o)


def dark20_box(x):
    """穴馬特選 DARK20 の枠（研究用・正式な購入推奨ではない）"""
    if x is None: return ""
    m = x.get("_meta", {})
    o = ["<div class='d20'><span class='jd'>研究用・正式な購入推奨ではない</span><h4 style='display:inline'>穴馬特選 DARK20</h4>"]
    s = x.get("選出")
    if s:
        o.append(f"<div class='ln'>参考買い目: <b>複勝 {c(s['馬番'])}</b>（1点・100円）</div>" + _d20_horse(s))
    else:
        o.append(f"<div class='ln'><b>該当なし</b>　<span class='mut'>{e(x.get('見送り理由'))}</span></div>")
    if x.get("次点"):
        o.append("<details><summary>次点候補（第二候補）</summary>" + _d20_horse(x["次点"], big=False) + "</details>")
    if not x.get("SIM2あり"): o.append("<div class='warn'>SIM2 の記録が無いため、第二候補は判定できない（入力不足。該当なしとは区別）。</div>")
    o.append(f"<div class='mut'>予想時点の値（HS の記録 {e(m.get('HSの記録時刻'))}・複勝オッズ {e(x.get('複勝オッズ取得時刻') or '記録なし')}）。"
             f"{e(m.get('過去の成績', ''))}</div></div>")
    return "".join(o)


def render(r, s1r=None, J=None, d20=None):
    """r = HS の races.json の1レース、s1r = SIM1 の races.json の1レース（無ければ None）、J = 消去判定 {馬番: {判定}}、d20 = load_dark20 の結果"""
    p = plan(r)
    dark = None if s1r is None else [int(x) for x in (s1r.get("注目穴馬") or [])]
    elim = {int(n): ("消去A" if v.get("判定") == "消去候補A" else "消去B") for n, v in (J or {}).items() if v.get("判定") in ("消去候補A", "消去候補B")}
    R = roles(p, dark or [], elim)
    return CSS + "<div class='rt'>" + card(r, p) + rank_tables(r, p, R) + compare(r, p) + dark20_box(d20) + sim_box(p, dark, elim) + "</div>"
