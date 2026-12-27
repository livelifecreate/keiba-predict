"""横スクロールする HTML の表で、「馬名」の列（とそれより左の 順位・印・馬番 などの短い列）を左に固定する（表示のみ・2026-12-27）。
表の見出しに「馬名」が無い表はそのまま。失敗したら元の HTML を返す（画面を止めない）。
"""
import re

W = 2.9   # 馬名より左の列の幅（em）
CSS = ("<style>.pinc{position:sticky;z-index:2;background:var(--pinbg,var(--bg,#fff));background-clip:padding-box}"
       ".pinc.pinl{box-shadow:2px 0 0 rgba(128,128,128,.25)}"
       ".pinc.pinw{min-width:%.1fem;max-width:%.1fem;width:%.1fem;box-sizing:border-box;overflow:hidden}"
       "@media (prefers-color-scheme: dark){.pinc{background:var(--pinbg,var(--bg,#0e1117))}}</style>") % (W, W, W)
TAB = re.compile(r"<table\b.*?</table>", re.S)
ROW = re.compile(r"(<tr\b[^>]*>)(.*?)(</tr>)", re.S)
CELL = re.compile(r"<(t[hd])\b([^>]*)>")
TXT = lambda s: re.sub(r"<[^>]+>", "", s).strip()


def _cells(row):
    """[(開始位置, 終了位置, タグ, 属性)]（入れ子の表は無い前提）"""
    return [(m.start(), m.end(), m[1], m[2]) for m in CELL.finditer(row)]


def _one(tb):
    rows = list(ROW.finditer(tb))
    head = None
    for r in rows:
        parts = re.split(r"<t[hd]\b[^>]*>", r[2])[1:]
        names = [TXT(p.split("</t")[0]) for p in parts]
        if "馬名" in names: head = names.index("馬名"); break
    if head is None: return tb
    out, last = [], 0
    for r in rows:
        body = r[2]; cs = _cells(body)
        if any("colspan" in a for _, _, _, a in cs[:head + 1]): continue   # 列のずれる行は触らない
        new, p = [], 0
        for i, (s, e, tag, attr) in enumerate(cs[:head + 1]):
            cls = "pinc" + (" pinl" if i == head else " pinw")
            st = f"left:{i * W:.1f}em"
            if re.search(r"\bclass=['\"]", attr): attr = re.sub(r"\bclass=(['\"])", lambda m: f"class={m[1]}{cls} ", attr, count=1)
            else: attr = f"{attr} class='{cls}'"
            if re.search(r"\bstyle=['\"]", attr): attr = re.sub(r"\bstyle=(['\"])", lambda m: f"style={m[1]}{st};", attr, count=1)
            else: attr = f"{attr} style='{st}'"
            new.append(body[p:s] + f"<{tag}{attr}>"); p = e
        body2 = "".join(new) + body[p:]
        out.append(tb[last:r.start(2)] + body2); last = r.end(2)
    return "".join(out) + tb[last:]


def pin(html):
    try:
        h = TAB.sub(lambda m: _one(m[0]), html)
        return CSS + h if h != html else html
    except Exception:
        return html
