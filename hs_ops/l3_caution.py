"""上がりの予想の注意（表示のみ・2026-12-26 第14次の検証から）。

SIM1 の上がりの予想は近5走の平均から作るため、次の馬では当てにならない（予測誤差が大きい・平均の取り方を変えても直らない）:
  ① 前走から400m以上の距離変更  ② 同じ芝ダで±200m以内の記録がない  ③ 同じ芝ダの記録がない（初芝・初ダート）
判定は通算成績 cache/horse_full_history/{馬ID}.json のうち予想日より前の走だけを使う。ファイルが無い馬は判定しない（空文字）。
順位・確率・買い目には使わない。"""
import json, re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
HIST = BASE / "cache" / "horse_full_history"


def _runs(hid, before):
    f = HIST / f"{hid}.json"
    if not f.exists(): return None
    try: H = json.loads(f.read_text(encoding="utf-8"))
    except Exception: return None
    out = []
    for r in H if isinstance(H, list) else []:
        d = str(r.get("date_raw", "")).replace("/", "-")
        dr = r.get("dist_raw") or ""
        m = re.sub(r"\D", "", dr)
        if d >= before or dr[:1] not in ("芝", "ダ") or not m: continue
        out.append((d, dr[:1], int(m)))
    return sorted(out, reverse=True)


def caution(hid, date, surf, dist):
    """注意の文（該当なしは空文字）。date は 'YYYY-MM-DD'、surf は '芝'/'ダ'。"""
    if not hid or surf not in ("芝", "ダ"): return ""
    R = _runs(str(hid), str(date)[:10])
    if not R: return ""
    dist = int(dist); why = []
    dc = dist - R[0][2]
    if abs(dc) >= 400: why.append(f"前走{R[0][1]}{R[0][2]}mから{dc:+d}m")
    same = [x for x in R if x[1] == surf]
    if not same: why.append(f"初{'芝' if surf == '芝' else 'ダート'}")
    else:
        near = min(same, key=lambda x: abs(x[2] - dist))
        if abs(near[2] - dist) > 200: why.append(f"{surf}{dist - 200}〜{dist + 200}mの記録なし（最も近いのは{near[2]}m）")
    return ("上がりの予想は参考程度: " + "・".join(why)) if why else ""
