"""
全出走馬の調教師（厩舎）を取得する（2026-12-05）

目的: 案Gに入っていない情報「調教師の成績・騎手×厩舎」の検証（web調査で予想AIの定番特徴量だったが、手元データに無い）。
cache/race_result には調教師が無いため、結果ページ（race.netkeiba.com/race/result.html）の「調教師」列から取り直す。

保存先: cache/race_trainer/{race_id}.json
  {"race_id", "entries": [{horse_id, horse_num, rank, trainer, trainer_id, belong(美浦/栗東/地方/海外), jockey_id, body_weight}]}
  ※結果ページの列名は「厩舎」（例: 美浦上原佑）

  python3 tools/fetch_race_trainer.py --test          # 2レースだけ取得して表示
  python3 tools/fetch_race_trainer.py --run --limit 8000

netkeibaの一括取得は平日のみ（CLAUDE.md 運用ルール）。取得済みは飛ばす。空応答は保存しない。
5レース連続で取得できなければ通信制限とみなして中断する。
"""
import argparse, json, re, sys, time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
OUT = BASE / "cache" / "race_trainer"


def fetch(rid: str):
    import requests
    from bs4 import BeautifulSoup
    from netkeiba_race_scraper import HEADERS
    r = requests.get(f"https://race.netkeiba.com/race/result.html?race_id={rid}", headers=HEADERS, timeout=20)
    if r.status_code != 200 or not r.content:
        return None
    soup = BeautifulSoup(r.content, "lxml")
    tbl = soup.find("table", class_="RaceTable01")
    if not tbl:
        return None
    rows = tbl.find_all("tr")
    head = [c.get_text(strip=True) for c in rows[0].find_all(["th", "td"])]
    if not all(h in head for h in ("着順", "馬番")) or not any(h in ("厩舎", "調教師") for h in head):
        return None
    ti = next(i for i, h in enumerate(head) if h in ("厩舎", "調教師"))
    ji = head.index("騎手") if "騎手" in head else None
    wi = next((i for i, h in enumerate(head) if "馬体重" in h), None)
    ents = []
    for tr in rows[1:]:
        cells = tr.find_all(["th", "td"])
        c = [x.get_text(strip=True) for x in cells]
        if len(c) < len(head):
            continue
        hid = next((m.group(1) for a in tr.find_all("a", href=True) for m in [re.search(r"/horse/(\d+)", a["href"])] if m), "")
        tid = next((m.group(1) for a in cells[ti].find_all("a", href=True) for m in [re.search(r"/trainer/(?:result/recent/)?(\w+)", a["href"])] if m), "")
        jid = next((m.group(1) for a in cells[ji].find_all("a", href=True) for m in [re.search(r"/jockey/(?:result/recent/)?(\w+)", a["href"])] if m), "") if ji is not None else ""
        bm = re.match(r"^(美浦|栗東|地方|海外)", c[ti])
        belong = bm.group(1) if bm else ""
        name = c[ti][len(belong):]
        ents.append({"horse_id": hid, "horse_num": c[head.index("馬番")],
                     "rank": int(c[head.index("着順")]) if c[head.index("着順")].isdigit() else None,
                     "trainer": name, "trainer_id": tid, "belong": belong, "jockey_id": jid,
                     "body_weight": c[wi] if wi is not None else ""})
    if not ents or not any(e["trainer"] for e in ents):
        return None
    return {"race_id": rid, "entries": ents}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--limit", type=int, default=8000)
    a = ap.parse_args()
    rids = sorted(p.stem for p in (BASE / "cache" / "race_result").glob("*.json"))
    todo = [r for r in rids if not (OUT / f"{r}.json").exists()]
    print(f"対象 {len(rids)}R / 取得済み {len(rids) - len(todo)}R / 残り {len(todo)}R", flush=True)
    if a.test:
        todo = todo[:2]
    elif not a.run:
        return
    else:
        todo = todo[:a.limit]
    OUT.mkdir(parents=True, exist_ok=True)
    fails = ok = 0
    for i, rid in enumerate(todo, 1):
        time.sleep(1.5)
        try:
            d = fetch(rid)
        except Exception:
            d = None
        if d is None:
            fails += 1
            print(f"  {rid}: 取得できず（連続{fails}回）", flush=True)
            if fails >= 5:
                print("5レース連続で取得できないため中断（通信制限の可能性）", flush=True)
                break
            continue
        fails = 0; ok += 1
        (OUT / f"{rid}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        if a.test:
            print(rid, d["entries"][:3])
        elif i % 200 == 0:
            print(f"  {i}/{len(todo)} 取得 {ok}", flush=True)
    print(f"完了: 取得 {ok}R", flush=True)


if __name__ == "__main__":
    main()
