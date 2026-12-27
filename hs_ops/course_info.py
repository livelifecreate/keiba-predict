"""コース情報（第18次）。hs_ops/course_master.csv（JRA公式 コース紹介・2026-12-27 取得。作り方は research/next_gen/v18/course_master18.py）。
  info(場, 芝ダ, 距離, 表記) → 内外・最終直線・高低差・一周・幅員・最初のコーナーまで（公式に記述がある場合のみ）・出典
  表記: JRA 出馬表の「（芝・右 外）」の部分（例 "右 外" / "右" / "左 外"）。内外のある場で「外」が無いときは内回り（JRA の表記規則・中山/阪神で公式設定と照合済み）。
  表記が無く、同じ距離に内外の両方がある場合は「不明」と返す（距離だけで決めない）。数値の無い項目は None（0 にしない）。
"""
import csv
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
MASTER = HERE / "course_master.csv"
HAS_IO = {("京都", "芝"), ("阪神", "芝"), ("新潟", "芝"), ("中山", "芝")}


@lru_cache(maxsize=1)
def _rows():
    with open(MASTER, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _num(x):
    try: return float(x)
    except (TypeError, ValueError): return None


def info(venue, surf, dist, note=None, cname="A"):
    """cname: 使用コース区分（分からなければ A。一周・幅員だけが区分で変わる。直線は京都・阪神・札幌・函館・福島で区分により少し違う）"""
    s = (surf or "")[:1]; d = int(float(dist)) if dist else None
    R = [r for r in _rows() if r["競馬場"] == venue and r["芝ダ"] == s and d and int(r["距離"]) == d]
    out = dict(場=venue, 芝ダ=s, 距離=d, 内外="不明", 内外の根拠="", 使用コース=cname if s == "芝" else "—", 最終直線m=None, 高低差m=None, 一周m=None, 幅員m=None,
               最初のコーナーまで=None, 最初のコーナーまでの種類="不明（公式の表に記載なし）", 経路="", 坂の記述="", 出典="", 状態="")
    if not R:
        out["状態"] = "コースマスタに登録なし（障害・地方・未登録の距離）"; return out
    paths = sorted({r["内外"] for r in R})
    io = None
    if (venue, s) in HAS_IO and note is not None:
        io = "外回り" if "外" in str(note) else "内回り"
        if "直線" in str(note): io = "直線"
        out["内外の根拠"] = f"出馬表の表記「{note}」（『外』が無ければ内回り）"
        if io not in paths and not (io == "内回り" and "外回り→内回り" in paths):
            out["状態"] = f"表記（{io}）がコースマスタの設定（{'/'.join(paths)}）と合わない"; io = None
        elif io == "内回り" and "外回り→内回り" in paths and "内回り" not in paths:
            io = "外回り→内回り"
    if io is None:
        if len(paths) == 1:
            io = paths[0]; out["内外の根拠"] = out["内外の根拠"] or ("公式設定（この距離は1通り）" if io != "区別なし" else "この競馬場・芝ダは内外の区別なし")
        else:
            out["内外"] = "不明"; out["内外の根拠"] = f"同じ距離に {'・'.join(paths)} があり、出馬表の表記を取得できなかった"
            out["出典"] = R[0]["出典"]; return out
    rr = [r for r in R if r["内外"] == io]
    pick = next((r for r in rr if r["使用コース区分"] in (cname, "—")), rr[0])
    out.update(内外=io, 使用コース=pick["使用コース区分"], 最終直線m=_num(pick["最終直線m"]), 高低差m=_num(pick["高低差m"]), 一周m=_num(pick["一周距離m"]),
               幅員m=pick["幅員m"] or None, 経路=pick["特殊経路"], 坂の記述=pick["坂の記述"], 出典=pick["出典"] + (f" ／ {pick['出典_補足']}" if pick["出典_補足"] else ""))
    if pick["最初のコーナーまで_記述"]:
        out["最初のコーナーまで"] = pick["最初のコーナーまで_記述"]; out["最初のコーナーまでの種類"] = pick["最初のコーナーまで_種類"]
    if pick["最終直線m"].startswith("該当なし"): out["最終直線m"] = "該当なし（直線コース）"
    out["状態"] = "ok"
    return out


def race_note(rid, save_dir=None, timeout=15):
    """netkeiba 出馬表の RaceData01 から「(右 外)」などのコース表記を読む（発走前の情報）。保存があれば読まない。失敗は None"""
    import re
    p = Path(save_dir) / f"{rid}.txt" if save_dir else None
    if p and p.exists(): txt = p.read_text(encoding="utf-8")
    else:
        try:
            import requests
            from netkeiba_race_scraper import HEADERS
            r = requests.get(f"https://race.netkeiba.com/race/shutuba.html?race_id={rid}", headers=HEADERS, timeout=timeout)
            if r.status_code != 200: return None
            r.encoding = r.apparent_encoding
            m = re.search(r'class="RaceData01"[^>]*>(.*?)</div>', r.text, re.S)
            if not m: return None
            txt = re.sub(r"<[^>]+>", " ", m[1]); txt = re.sub(r"\s+", " ", txt).strip()
            if p: p.parent.mkdir(parents=True, exist_ok=True); p.write_text(txt, encoding="utf-8")
        except Exception:
            return None
    import html as _h
    t = _h.unescape(txt).replace("　", " ").replace("\xa0", " ")
    m = re.search(r"(?:芝|ダ|障)\s*\d+m\s*[（(]?\s*((?:右|左|直線)[^/)）]*)", t)     # 例「芝2500m 右 A」「芝1600m 右 外 B」「(左 C)」
    return dict(表記=re.sub(r"\s+", " ", m[1]).strip() if m else None, 原文=t, 取得元="netkeiba 出馬表 RaceData01")


def letter(note):
    import re
    m = re.search(r"\b([A-D])\b", (note or "").replace("　", " ")); return m[1] if m else None
