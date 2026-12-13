"""三連複フォーメーション設定（1軸-相手）を一元管理するモジュール。

買い目を「1軸（予想1位固定）+ 相手（予想 N〜M 位）」の型に一本化する。
相手の順位幅だけをここで調整すれば weekend_predict.py / scorer_turf.py /
scorer_dart.py すべてに反映される（＝柔軟に対応するための唯一のパラメータ）。

相手幅の決定根拠（2026-09-22 総当たり検証・案Dの順位・テスト2025/07〜 n=886R・払戻ベース）:
  1軸-相手2〜5位(6点)   的中20.1% / ROI85%  ← 採用（上位3件除外73%・2025後半90%・2026年81%）
  1軸-相手2〜6位(10点)  的中25.2% / ROI72%  ← 旧設定。的中率は上がるがROIは落ちる
  1軸-相手2〜7位(15点)  的中30.2% / ROI65%
  軸を予想2位にすると的中率が半減（2〜6位で8.9%）→ 軸は予想1位で確定。
  ※ROIは85%でも100%未満。買いサインは引き続き記録のみ（実際の購入判断はユーザー）。

（参考・旧）決定根拠（全期間 n=688 バックテスト・払戻ベース）:
  1軸-相手2〜6位(10点)  的中18.5% / ROI115.4%  ← 5頭BOX(17.9%/108.8%)を両面で上回る
  1軸-相手2〜5位(6点)   的中14.1% / ROI138.5%  ← 攻めるならこちら
  予想順位別の複勝率は 1位49% > 2位42% > 3位35%… と単調で、1位が最も信頼できる軸。
  2軸型は不安定な予想2位を必須にするため夏に弱く、1軸型に統一した（2026-08-02）。
"""
import os
from itertools import combinations

# 1番人気の入れ替え（2026-12-12・ユーザー承認）: 1番人気が予想上位（軸＋相手）にいなければ、
# 相手の最下位（予想5位）を1番人気に入れ替える。点数は変わらない。
# 検証 analyze/favorite_include_test.py（買い条件446R）: 三連複1軸6点 的中22.9→23.8%・ROI130→130%・上位3除外88→88%、
# 該当46Rでは 的中15→24%・除3 55→67%、2勝以上全体 ROI110→115%。馬連5頭BOXは悪化（114→112%）するので入れ替えない。
# TRIO_FAV_SWAP=0 で無効（従来どおり予想2〜5位）。
FAV_SWAP = os.environ.get("TRIO_FAV_SWAP", "1") != "0"

# 相手 = 予想 start〜end 位（1始まり・両端含む）。クラス別に上書き可能。
#   race_class: 0=未勝利 1=1勝 2=2勝 3=3勝 4=OP 5=GIII 6=GII 7=GI
# 例: 攻めたいクラスだけ (2, 5) にする等、ここを編集するだけで全体に反映される。
TRIO_RELAY = {
    "default": (2, 5),   # 1軸-相手4頭 = 6点
}


def _sort_key(x):
    return int(x) if str(x).isdigit() else 99


def relay_range(race_class):
    """そのクラスの相手順位範囲 (start, end) を返す。"""
    return TRIO_RELAY.get(race_class, TRIO_RELAY["default"])


def point_count(race_class):
    """買い点数（相手からの2頭組み合わせ数）を返す。"""
    start, end = relay_range(race_class)
    w = end - start + 1
    return w * (w - 1) // 2


def favorite_number(pairs):
    """[(馬番, 単勝オッズ)] から1番人気の馬番を返す（オッズ0・未取得は除く。取れなければ None）"""
    vals = []
    for num, o in pairs:
        try:
            o = float(o)
        except (TypeError, ValueError):
            continue
        if o > 0:
            vals.append((o, num))
    if not vals:
        return None
    vals.sort(key=lambda x: x[0])
    if len(vals) > 1 and vals[0][0] == vals[1][0]:
        return None          # 1番人気が同率で決まらないときは入れ替えない
    return vals[0][1]


def relay_with_favorite(nums, race_class, favorite=None):
    """相手リストと、入れ替えで外れた馬番（入れ替えなしなら None）を返す。"""
    start, end = relay_range(race_class)
    relay = list(nums[start - 1:end])
    if (FAV_SWAP and favorite is not None and relay
            and str(favorite) in [str(x) for x in nums] and str(favorite) not in [str(x) for x in nums[:end]]):
        out = relay[-1]
        relay[-1] = next(x for x in nums if str(x) == str(favorite))
        return relay, out
    return relay, None


def formation(nums, race_class, favorite=None):
    """予想順位順の馬番リスト nums から 1軸-相手 の三連複を組む。
    favorite: 1番人気の馬番。予想上位にいなければ相手の最下位と入れ替える（FAV_SWAP）。

    Returns: (axis, relay_list, combos, points)
      axis    : 軸馬番（予想1位）
      relay   : 相手馬番リスト（予想 start〜end 位）
      combos  : 三連複組み合わせ tuple のリスト（各要素は馬番3つ・昇順）
      points  : 点数
    """
    axis = nums[0]
    relay, _ = relay_with_favorite(nums, race_class, favorite)
    combos = sorted(
        {tuple(sorted((axis, a, b), key=_sort_key)) for a, b in combinations(relay, 2)},
        key=lambda c: tuple(_sort_key(x) for x in c),
    )
    return axis, relay, combos, len(combos)


def label(race_class):
    """CSV/表示用のラベル（例: '1軸-相手5頭 (10点)'）。"""
    start, end = relay_range(race_class)
    return f"1軸-相手{end - start + 1}頭 ({point_count(race_class)}点)"
