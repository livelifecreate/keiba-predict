"""消去候補の判定（表示・絞り込み・記録用・2026-12-27〜）。新しいモデルは使わず、保存済みの値だけで判定する。

  判定は SIM1 の分類「⑥複数の展開で厳しい」と SPL の3着内確率（丸める前の値）だけを使う。
    ⑥ かつ SPL 3着内 ≦ 5%        → 消去候補A（過去の着外率 97.2%・1,107頭）
    ⑥ かつ 5% < SPL ≦ 10%        → 消去候補B（93.7%・1,966頭）
    ⑥ かつ 10% < SPL ≦ 20%       → 展開注意（86.8%・1,917頭）
    ⑥ かつ SPL > 20%             → 展開不利・能力評価あり（判断保留・76.7%・606頭）
    ⑥ でない かつ SPL ≦ 5%        → SPL低確率（参考。消去候補Aには入れない）
    SPL または SIM1 の値が無い / SIM1 の位置データ不足（欠け）で候補になる馬 → 判定不能（消去候補にしない）
  H7・SPL・SIM1 の順位・確率・Q2・評価 S/A/B・買い目は変えない。候補を買い目から自動で外すこともしない。
"""
import math
from math import comb

TYPE6 = "⑥複数の展開で厳しい"
CATS = ["消去候補A", "消去候補B", "展開注意", "判断保留", "SPL低確率", "判定不能", ""]
LABEL = {"消去候補A": "消去候補A", "消去候補B": "消去候補B", "展開注意": "展開注意", "判断保留": "展開不利・能力評価あり",
         "SPL低確率": "SPL低確率（参考）", "判定不能": "判定不能", "": "—"}
ICON = {"消去候補A": "🔴", "消去候補B": "🟠", "展開注意": "🟡", "判断保留": "⚪", "SPL低確率": "▫️", "判定不能": "？", "": ""}
PAST = {"消去候補A": "過去の着外率 97.2%（1,107頭）", "消去候補B": "過去の着外率 93.7%（1,966頭）",
        "展開注意": "過去の着外率 86.8%（1,917頭）", "判断保留": "過去の着外率 76.7%（606頭）"}
CANDIDATE = ("消去候補A", "消去候補B", "展開注意")      # 絞り込みの対象（判断保留は外さない）
HIDE_KEYS = ["消去候補A", "消去候補B", "展開注意", "SPL低確率"]   # 画面のチェックボックス（初期値はすべて未選択）
FIRST_WORDS = ("初ダート", "初芝", "ブリンカー", "去勢", "転厩", "初騎乗", "初の", "芝ダ替わり", "通算成績上で初")


def _num(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def judge(h, p3=None):
    """1頭の判定。p3 = SPL の3着内確率（丸める前）。無ければ SIM1 の記録の値（4桁）を使う。"""
    p = _num(p3) if p3 is not None else _num(h.get("三着内率"))
    t = h.get("型")
    if p is None or not t or h.get("SIM1順位") in (None, ""):
        return "判定不能"
    if t == TYPE6:
        c = "消去候補A" if p <= 0.05 else "消去候補B" if p <= 0.10 else "展開注意" if p <= 0.20 else "判断保留"
        if c in CANDIDATE and h.get("欠け"):
            return "判定不能"   # 位置データ不足の馬を候補にしない
        return c
    return "SPL低確率" if p <= 0.05 else ""


def _first(h):
    txt = "／".join(x for x in (h.get("条件の注意"), h.get("条件の注意詳細")) if x)
    return [w for w in txt.split("／") if any(k in w for k in FIRST_WORDS)]


def judge_race(r, p3map=None):
    """レース1つ分。p3map = {馬番: SPL3着内率（丸める前）}（HS の記録）。戻り値 {馬番: dict}"""
    p3map = p3map or {}
    H = r.get("horses") or []
    n = len(H)
    lone = set((r.get("ペース") or {}).get("単騎逃げ候補", []) or [])
    out = {}
    for h in H:
        num = int(h["馬番"]); p = p3map.get(num, h.get("三着内率"))
        c = judge(h, p)
        pv = _num(p)
        ranks = [h.get("スロー順位"), h.get("平均順位"), h.get("ハイ順位")]
        why = [f"SPL 3着内確率 {pv * 100:.1f}%" if pv is not None else "SPL 3着内確率なし",
               f"スロー{h.get('スロー順位')}位・平均{h.get('平均順位')}位・ハイ{h.get('ハイ順位')}位（最良{h.get('最高')}位・最悪{h.get('最低')}位）",
               f"SIM1 分類: {h.get('型') or '—'}"]
        if h.get("欠け"): why.append(f"データ不足: {h['欠け']}")
        fw = _first(h)
        if fw: why.append("初条件など: " + "・".join(fw))
        pop = _num(h.get("人気"))
        con = []
        if c in CANDIDATE or c == "判断保留":
            if (h.get("H7順位") or 99) <= 5: con.append(f"① H7 上位5頭（{h['H7順位']}位）")
            if (h.get("SPL順位") or 99) <= 5: con.append(f"② SPL 勝率上位5（{h['SPL順位']}位）")
            if pop is not None and pop <= 5: con.append(f"③ 人気上位5（{int(pop)}番人気）")
            if h.get("Q2") == "○": con.append("④ Q2 該当")
            if num in lone: con.append("⑤ 単騎逃げ候補")
            if fw: con.append("⑥ 初条件など（" + "・".join(fw) + "）")
        else:
            if pv is not None and pv <= 0.10 and (h.get("SIM1順位") or 99) <= 3:
                con.append(f"⑦ SPL 低評価（{pv * 100:.1f}%）だが SIM1 {h['SIM1順位']}位（伏兵）")
            if pop is not None and pop > n / 2 and all(isinstance(x, int) and x <= 5 for x in ranks):
                con.append(f"⑧ 人気薄（{int(pop)}番人気）だがどのペースでも SIM1 5位以内（伏兵）")
        out[num] = dict(馬番=num, 馬名=h.get("馬名"), 判定=c, 表示=LABEL[c], 印=ICON[c], 過去=PAST.get(c, ""), SPL3着内確率=pv,
                        H7順位=h.get("H7順位"), SPL順位=h.get("SPL順位"), SIM1順位=h.get("SIM1順位"), 人気=h.get("人気"), オッズ=h.get("オッズ"),
                        スロー順位=ranks[0], 平均順位=ranks[1], ハイ順位=ranks[2], 最高=h.get("最高"), 最低=h.get("最低"), 型=h.get("型"),
                        Q2=h.get("Q2"), 予想4角=h.get("予想4角"), 予想上がり順位=h.get("予想上がり順位"), 単騎逃げ候補=num in lone,
                        注意事項="・".join(x for x in [h.get("条件の注意")] + list(h.get("注意") or []) if x), 判定理由=" ／ ".join(why), 矛盾=con)
    return out


def combos(N):
    """残った N 頭の組み合わせ数（参考）"""
    f = lambda k: comb(N, k) if N >= k else 0
    return {"馬連BOX": f(2), "ワイドBOX": f(2), "馬単BOX": f(2) * 2, "三連複BOX": f(3), "三連単BOX": f(3) * 6,
            "H7軸 三連複流し": comb(N - 1, 2) if N >= 3 else 0, "H7軸 1着固定 三連単流し": comb(N - 1, 2) * 2 if N >= 3 else 0}


def filtered(r, J, hide):
    """表示用の絞り込み（再計算しない）。hide = 隠す区分の集合"""
    H = sorted(r.get("horses") or [], key=lambda h: h["H7順位"])
    gone = [h for h in H if J[int(h["馬番"])]["判定"] in hide]
    keep = [h for h in H if h not in gone]
    ax = r.get("H7軸")
    return dict(頭数=len(H), 除外=len(gone), 残存=len(keep), 残存馬=keep, 除外馬番=[h["馬番"] for h in gone],
                軸が除外=any(h["馬番"] == ax for h in gone), 組み合わせ=combos(len(keep)))


def check(D, EJ):
    """判定の自己確認（不合格の内容の一覧を返す）"""
    bad = []
    for r in D.get("races", []):
        J = EJ.get(r["race_id"])
        if J is None: continue
        for h in r.get("horses", []):
            x = J.get(int(h["馬番"]))
            if x is None: bad.append(f'{r["race_id"]} {h["馬番"]}: 判定なし'); continue
            c, p = x["判定"], x["SPL3着内確率"]
            if c in ("消去候補A", "消去候補B", "展開注意", "判断保留") and h.get("型") != TYPE6: bad.append(f'{r["race_id"]} {h["馬番"]}: ⑥でないのに {c}')
            if c == "消去候補A" and not (p <= 0.05): bad.append(f'{r["race_id"]} {h["馬番"]}: A の確率が範囲外')
            if c == "消去候補B" and not (0.05 < p <= 0.10): bad.append(f'{r["race_id"]} {h["馬番"]}: B の確率が範囲外')
            if c == "展開注意" and not (0.10 < p <= 0.20): bad.append(f'{r["race_id"]} {h["馬番"]}: 展開注意の確率が範囲外')
            if c == "SPL低確率" and (h.get("型") == TYPE6 or not p <= 0.05): bad.append(f'{r["race_id"]} {h["馬番"]}: SPL低確率の条件外')
    return bad
