"""コースの形の表示（第18.5次・表示専用）。hs_ops/course_display.csv（作り方 research/next_gen/v185/make_display185.py）を読む。
予想の計算（H7・SPL・SIM1・V3・M5・M6）からは呼ばない。読めなくても画面は止めない（空のリストを返す）。
確度: A JRA公式の明示値／B JRA公式の概算値／V JRA-VAN 公開解説／C その他外部サイト／D 推定値／E 未確認／X 該当なし／要確認 情報源の重大な不一致
"""
from pathlib import Path
import math

HERE = Path(__file__).resolve().parent; CSV = HERE / "course_display.csv"
GRADE = {"A": "A 公式の明示値", "B": "B 公式の概算値", "V": "V JRA-VAN の解説", "C": "C 外部サイト", "D": "D 推定値", "E": "E 未確認", "X": "X 該当なし", "要確認": "⚠ 要確認（情報源が大きく違う）"}
_T = None


def _table():
    global _T
    if _T is None:
        import pandas as pd
        try: _T = pd.read_csv(CSV)
        except Exception: _T = pd.DataFrame()
    return _T


def _blank(v): return v is None or (isinstance(v, float) and math.isnan(v)) or str(v).strip() in ("", "nan", "None")


def find(venue, surf, dist, io=None):
    T = _table()
    if T.empty: return None
    x = T[(T.競馬場 == venue) & (T.芝ダ == surf) & (T.距離 == int(dist))]
    if io and (x.内外 == io).any(): x = x[x.内外 == io]
    elif len(x) > 1: return None           # 内外が決まらないときは出さない（内と外を混ぜない）
    return x.iloc[0].to_dict() if len(x) else None


def rows(venue, surf, dist, io=None, skip=()):
    """[(項目, 内容（確度つき）)]。見つからなければ []。skip の項目は出さない（使用コースごとに違う直線・高低差は記録の値を使うため）"""
    try: r = find(venue, surf, dist, io)
    except Exception: return []
    if not r: return []
    g = lambda k: GRADE.get(str(r.get(k + "_確度")), str(r.get(k + "_確度")))
    val = lambda k, unit="": "—" if _blank(r.get(k)) else f"{r.get(k)}{unit}"
    fc = r.get("最初のコーナーまでm"); fcd = r.get("最初のコーナー_詳細")
    out = [("回り", f"{val('回り')}【{g('回り')}】"), ("内回り・外回り", f"{r.get('内外')}【{g('内外')}】"), ("使用コース（A〜D）", r.get("使用コースの種類") or "区別なし"),
           ("最終直線", f"{val('最終直線m', 'm')}【{g('最終直線')}】"), ("高低差", f"{val('高低差m', 'm')}【{g('高低差')}】"),
           ("最初のコーナーまで", ("—" if _blank(fc) else f"{fc:.0f}m") + f"【{g('最初のコーナー')}】" + ("" if _blank(fcd) else f"　{fcd}")),
           ("数値の対象のコーナー", f"{val('最初に通過するコーナー')}【{g('最初に通過するコーナー')}】"),
           ("スタート直後の物理的なカーブ", f"{val('スタート直後の物理的なカーブ')}【{g('スタート直後の物理的なカーブ')}】"),
           ("スタート地点", f"{val('スタート地点')}【{g('スタート地点')}】"), ("スタート直後の勾配", f"{val('スタート直後の勾配')}【{g('スタート直後の勾配')}】"),
           ("向正面の勾配", f"{val('向正面の勾配')}【{g('向正面の勾配')}】"), ("最終コーナーの特徴", f"{val('最終コーナーの特徴')}【{g('最終コーナーの特徴')}】"),
           ("最終直線の勾配", f"{val('最終直線の勾配')}【{g('最終直線の勾配')}】"), ("坂の位置", f"{val('急坂の位置')}【{g('急坂の位置')}】"),
           ("スパイラルカーブ", f"{val('スパイラルカーブ')}【{g('スパイラルカーブ')}】"), ("芝スタート", f"{val('芝スタート')}【{g('芝スタート')}】"),
           ("通過コーナー数", f"{val('通過コーナー数の記述')}【{g('通過コーナー数の記述')}】"),
           ("参考: netkeiba の通過順の記録数", f"{val('通過順の記録数_参考')}（実際のコーナー数と一致しないことがある）")]
    return [x for x in out if x[0] not in skip]
