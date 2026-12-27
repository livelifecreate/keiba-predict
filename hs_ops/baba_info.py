"""第18次: 当日の馬場情報（JRA 公式 馬場情報ページのデータ・無料）。クッション値・含水率（芝ダ×ゴール前/4角）を競馬場ごとに取得して保存する。
  get(日付, 保存先) → {競馬場: {...}}。取得できなくても空で返す（予想は止めない）。2リクエスト・タイムアウト15秒。
ページは Shift_JIS（HTTP ヘッダーに文字コードの指定なし）→ cp932 で読む（従来の文字化けの原因）。
注意: JRA の data-condition（hard/firm/soft/wet/heavy）はページの色分けで、公式の馬場状態（良・稍重…）ではない。馬場状態は出馬表の値を使う。
"""
import json, re
from datetime import datetime
from pathlib import Path

URL = "https://www.jra.go.jp/keiba/baba/{}"
UA = {"User-Agent": "Mozilla/5.0"}


def _blocks(t):
    return re.findall(r'<div id="rc[A-Z]" title="([^"]+)">(.*?)</div><!-- /\[#rc', t, re.S)


def _md(s, year):
    m = re.search(r"(\d+)月(\d+)日.*?(\d+)時(\d+)分", s)
    return f"{year}-{int(m[1]):02d}-{int(m[2]):02d} {int(m[3]):02d}:{int(m[4]):02d}" if m else s.strip()


def parse(cushion_html, moist_html, year):
    out = {}
    for v, b in _blocks(cushion_html):
        us = re.findall(r'<div class="time">(.*?)</div>\s*<div class="cushion">([\d.]+)</div>', b, re.S)
        out.setdefault(v, {})["クッション値"] = [dict(測定=_md(t, year), 値=float(x)) for t, x in us]
    for v, b in _blocks(moist_html):
        rows = []
        for u in re.findall(r'<div class="unit">(.*?)</ul>', b, re.S):
            t = re.search(r'<div class="time">(.*?)</div>', u)
            o = dict(測定=_md(t[1], year) if t else "")
            for s in ("turf", "dirt"):
                m = re.search(rf'<div class="{s}">(.*?)</div>', u, re.S)
                if m:
                    for k, nm in (("mg", "ゴール前"), ("m4c", "4角")):
                        x = re.search(rf'class="{k}" data-condition="(\w*)">([\d.]+)<', m[1])
                        if x: o[f"{'芝' if s == 'turf' else 'ダ'}_{nm}"] = float(x[2]); o[f"{'芝' if s == 'turf' else 'ダ'}_{nm}_色分け"] = x[1]
            n = re.search(r"<li>(注記：.*?)</li>", u); o["注記"] = n[1] if n else ""
            rows.append(o)
        out.setdefault(v, {})["含水率"] = rows
    return out


def get(d, save_dir=None, timeout=15):
    import requests
    got, raw, err = datetime.now(), {}, []
    for fn in ("_data_cushion.html", "_data_moist.html"):
        try:
            r = requests.get(URL.format(fn), headers=UA, timeout=timeout)
            raw[fn] = r.content.decode("cp932", "replace") if r.status_code == 200 else ""
            if r.status_code != 200: err.append(f"{fn} HTTP {r.status_code}")
        except Exception as e:
            raw[fn] = ""; err.append(f"{fn} {type(e).__name__}")
    data = parse(raw.get("_data_cushion.html", ""), raw.get("_data_moist.html", ""), int(d[:4]))
    day = {}
    for v, x in data.items():   # 予想日以前の最新値と、その前の値（前日比）
        c = [u for u in x.get("クッション値", []) if u["測定"][:10] <= d]
        m = [u for u in x.get("含水率", []) if u["測定"][:10] <= d]
        day[v] = dict(クッション値=c[0] if c else None, クッション値_前回=c[1] if len(c) > 1 else None,
                      含水率=m[0] if m else None, 含水率_前回=m[1] if len(m) > 1 else None)
    rec = dict(取得時刻=f"{got:%Y-%m-%d %H:%M:%S}", 取得元=URL.format(""), 失敗=err, 競馬場=day,
               注="色分け（hard/firm/soft/wet/heavy）は JRA ページの表示区分で、公式の馬場状態ではない。")
    if save_dir:
        p = Path(save_dir); p.mkdir(parents=True, exist_ok=True)
        (p / "馬場情報.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        for fn, t in raw.items():
            if t: (p / f"馬場_{fn}").write_text(t, encoding="utf-8")
    return rec


if __name__ == "__main__":
    import sys
    base = Path("special/arima2026/最終/馬場")
    c = (base / "_data_cushion.html").read_bytes().decode("cp932"); m = (base / "_data_moist.html").read_bytes().decode("cp932")
    print(json.dumps(parse(c, m, 2026)["中山"]["含水率"][:2], ensure_ascii=False)); print(parse(c, m, 2026)["中山"]["クッション値"][:2])
