"""SIM2 の記録の区分と、研究用の実戦集計に入れるかの判定（第18.5次・2026-12-27〜）。
区分:
  正式な事前予測       自動実行（土日 10:00 のジョブ）で、予想確定時刻がそのレースの発走より前  → 集計に入れる
  手動の研究参考予測   手動で実行し、予想確定時刻が発走より前                                   → 入れない（参考記録として残す）
  テスト予測           テストの印がある（--out で別の場所に作った・テスト用の入力など）         → 入れない
  発走後の再現予測     予想確定時刻（または実行開始時刻）がそのレースの発走以降                 → 入れない
  判定不能             発走時刻・予想確定時刻・実行方法のどれかが分からない                     → 入れない
  （結果判明後の検証は sim2_score.py の照合ファイルで、予想の記録とは別）
加えて hs_ops/sim2_集計管理.json の「除外」に載った日・レースは入れない（固定記録とハッシュは書き換えない）。
"""
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REG = HERE / "sim2_集計管理.json"


def _dt(s):
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try: return datetime.strptime(str(s), f)
        except (TypeError, ValueError): pass
    return None


def registry():
    try: return json.loads(REG.read_text(encoding="utf-8")).get("除外", [])
    except FileNotFoundError: return []


def excluded(d, rid):
    for x in registry():
        if x.get("日付") == d and (x.get("race_id") in ("全レース", None, "") or str(x.get("race_id")) == str(rid)):
            return f"管理ファイルで除外（{x.get('区分', '')}: {x.get('理由', '')}）"
    return None


def classify(meta, race, d):
    """戻り値 dict(区分, 集計対象, 除外理由)。meta は races.json の meta、race は1レース"""
    kind = meta.get("実行方法")                       # 自動 / 手動（第18.5次より前の記録には無い）
    start, fixed = _dt(meta.get("実行開始時刻")), _dt(meta.get("予想確定時刻") or meta.get("作成時刻"))
    post = _dt(f"{d} {race.get('発走')}") if race.get("発走") else None
    if meta.get("テスト"): c, why = "テスト予測", "テストの印あり"
    elif post is None or fixed is None: c, why = "判定不能", "発走時刻または予想確定時刻が分からない"
    elif fixed >= post or (start is not None and start >= post): c, why = "発走後の再現予測", f"予想確定 {fixed:%H:%M:%S} ≧ 発走 {post:%H:%M}"
    elif kind == "自動": c, why = "正式な事前予測", ""
    elif kind == "手動": c, why = "手動の研究参考予測", "手動で作成（研究参考として残し、実戦集計には入れない）"
    else: c, why = "判定不能", "実行方法（自動/手動）の記録がない"
    reg = excluded(d, race.get("race_id"))
    ok = c == "正式な事前予測" and reg is None
    return dict(区分=c, 集計対象=ok, 除外理由="・".join(x for x in (why, reg) if x))
