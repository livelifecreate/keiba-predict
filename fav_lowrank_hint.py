"""
1番人気を案Gが低く見たときの参考買い目（2026-12-05・表示のみ。FAV_HINT=0 で無効）

1番人気が案G 6位以下のとき、馬連「1・2位から流し」（1-2 ＋ 1・2位から 3〜5位と1番人気へ・9点）を
参考として評価コメントに出す。本番の買い目（馬連5頭BOX・三連複1軸6点）は変えない。

根拠（analyze/favorite_lowrank_test.py / favorite_swap_patterns.py・2勝以上・学習〜2025/06 / テスト2025/07〜）:
  買い条件（10〜13頭・重賞以外）で1番人気が案G6位以下 n=46:
    現行 馬連5頭BOX 的中26%・ROI83%（75/106） → 1・2位から流し 44%・96%（93/102）・最長連敗 9→7
  2勝以上全体で同じ形 n=250: 21%・83% → 29%・81%（連敗 39→13）
  全レースに使うと悪化（買い条件 112%→79%）。5頭BOXの払戻の46%は予想3〜5位どうしの組（予想1・2位が飛んだ高配当）で、
  この買い方はそこを捨てるため。1番人気が6位以下のときだけ、1番人気との組を拾える分が上回る。
  ゲート未達（n=46・上位3除外49%・14通り×4範囲の比較）。RACE_LOG で実戦を記録して再判定する。
"""
import csv, os, re
from pathlib import Path

MIN_RANK = 6
HEAD = "【1番人気の参考】"
BET = "1・2位から流すなら:"
NOTE = ("過去の同じ形（買い条件 n=46）では 馬連5頭BOX 的中26%・回収率83% に対し、"
        "1・2位から流し 的中44%・回収率96%（全レースに使うと悪化するので、この形のときだけの参考）")


def enabled() -> bool:
    return os.environ.get("FAV_HINT", "1") != "0"


def combos(ranked_nums: list, fav_num: int) -> list:
    """予想順の馬番と1番人気の馬番から「1・2位から流し」の組（重複なし・順序つき）"""
    a, b = ranked_nums[:2]
    out = [tuple(sorted((a, b)))]
    for x in ranked_nums[2:5] + [fav_num]:
        for y in (a, b):
            p = tuple(sorted((y, x)))
            if x != y and p not in out:
                out.append(p)
    return out


def lines(ranked: list) -> list:
    """ranked = 予想順の [(馬番, 馬名, 単勝オッズ), ...]"""
    odds = [(i, o) for i, (_, _, o) in enumerate(ranked) if o and o > 0]
    if len(odds) < 6:
        return []
    fi = min(odds, key=lambda x: x[1])[0]
    if fi + 1 < MIN_RANK:
        return []
    num, name, o = ranked[fi]
    nums = [n for n, _, _ in ranked]
    cs = combos(nums, num)
    txt = "・".join(f"{x}-{y}" for x, y in cs)
    return [f"{HEAD}1番人気 {num}番{name}（{o:.1f}倍）は予想{fi + 1}位。{NOTE}",
            f"{BET} 馬連 {txt}（{len(cs)}点）※参考。本番は5頭BOXのまま"]


def comment_lines(sorted_results, odds_map: dict) -> list:
    """weekend_predict 用。sorted_results は案G順の [(entry, score), ...]"""
    return lines([(e.horse_number, e.horse_name, odds_map.get(e.horse_name) or 0) for e, _ in sorted_results])


def parse_bet(text: str) -> list:
    """「1・2位から流すなら:」行から馬連の組を取り出す（bet_odds 用）"""
    body = text.split("馬連", 1)[-1].split("（", 1)[0]
    return [(int(a), int(b)) for a, b in re.findall(r"(\d+)-(\d+)", body)]


def backfill(csv_path: str) -> bool:
    """作成済みの予想CSVに参考行を書き足す（すでにあれば何もしない）"""
    p = Path(csv_path)
    rows = list(csv.reader(open(p, encoding="utf-8-sig", newline="")))
    if not rows or any(len(r) > 1 and r[1].startswith(HEAD) for r in rows):
        return False
    ix = {c: i for i, c in enumerate(rows[0])}
    ranked = []
    for r in rows[1:]:
        if r and r[0].isdigit():
            try:
                ranked.append((int(r[ix["馬番"]]), r[ix["馬名"]], float(r[ix["単勝オッズ"]] or 0)))
            except ValueError:
                ranked.append((int(r[ix["馬番"]]), r[ix["馬名"]], 0.0))
    add = lines(ranked)
    if not add:
        return False
    try:
        start = next(i for i, r in enumerate(rows) if r and r[0] == "■評価コメント")
    except StopIteration:
        return False
    end = start + 1
    while end < len(rows) and rows[end] and rows[end][0] == "":
        end += 1
    rows[end:end] = [["", l] for l in add]
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)
    return True


if __name__ == "__main__":
    import argparse, glob
    from datetime import datetime
    ap = argparse.ArgumentParser(description="作成済みの予想CSVに「1番人気の参考」を書き足す")
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    a = ap.parse_args()
    for f in sorted(glob.glob(str(Path(__file__).resolve().parent / "results" / a.date / "*" / "score_*.csv"))):
        if backfill(f):
            print("追記:", Path(f).name)
