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
    """初条件として断定できる項目だけ（履歴不足で不明なものは入れない）"""
    return [t for k, t in first_items(h) if k not in UNKNOWN]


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
        uk = [t for k, t in first_items(h) if k in UNKNOWN]
        if uk: why.append("履歴不足で不明: " + "・".join(uk))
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



# ── 初条件の分類（attention116 の文言から。地方・海外の記録が欠けることがあるので「通算成績上で初」） ──
import re as _re
FIRST_KINDS = ["初芝・初ダート", "初距離", "初競馬場", "初回り", "初馬場状態", "初騎乗", "馬具の変更", "履歴不足で不明"]
UNKNOWN = ("履歴不足で不明",)
_VEN = "札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉"


def first_kind(t):
    t = str(t)
    if t.startswith(("初芝", "初ダート")): return "初芝・初ダート"
    if _re.match(r"^(芝|ダ)\d+mは通算成績上で初", t): return "初距離"
    if "回りは通算成績上で初" in t: return "初回り"
    if _re.match(rf"^({_VEN})は通算成績上で初", t): return "初競馬場"
    if "重/不良は通算成績上で初" in t: return "初馬場状態"
    if "初騎乗" in t: return "初騎乗"
    if t.startswith(("ブリンカー着用開始", "ブリンカーを外す")): return "馬具の変更"
    if "記録開始前のため不明" in t or "通算成績が手元に無い" in t: return "履歴不足で不明"
    return None


def first_items(h):
    """[(分類, 文言)]（主の注意＋詳細の両方から）"""
    txt = "／".join(x for x in (h.get("条件の注意"), h.get("条件の注意詳細")) if x)
    out = []
    for w in txt.split("／"):
        k = first_kind(w.strip())
        if k: out.append((k, w.strip()))
    return out


def first_summary(H):
    """{分類: [馬番]}・断定できる初条件の頭数（重複なし）・項目数"""
    by = {k: [] for k in FIRST_KINDS}
    for h in H:
        for k, _ in first_items(h):
            if int(h["馬番"]) not in by[k]: by[k].append(int(h["馬番"]))
    sure = {n for k, v in by.items() if k not in UNKNOWN for n in v}
    items = sum(len(v) for k, v in by.items() if k not in UNKNOWN)
    return by, len(sure), items


# ── 馬場の表示 ──
def track_label(v, made=None, race_date=None):
    """NaN・None・null・空・'nan' を表示用の文字に。発表前（前日以前の作成）は未発表、当日作成で無ければ取得不可、それ以外は不明"""
    s = "" if v is None else str(v).strip()
    if s.lower() not in ("", "nan", "none", "null", "不明"):
        return s
    if made and race_date:
        if str(made)[:10] < str(race_date)[:10]: return "未発表"
        if str(made)[:10] == str(race_date)[:10]: return "取得不可"
    return "不明"


# ── SPL の順位（丸める前の確率の降順・同率は馬番の小さい方が上） ──
def spl_ranks(H, key):
    vals = [(-(_num(h.get(key)) if _num(h.get(key)) is not None else -1), int(h["馬番"])) for h in H]
    order = sorted(vals)
    return {n: i + 1 for i, (_, n) in enumerate(order)}


def normalize(r, hsr=None, meta=None):
    """表示用に整える（固定ファイルは書き換えない・コピーを返す）。
    ・SPL順位 = 勝率順位（従来の SIM1 記録は3着内率順だった）。勝率・連対率・3着内率の3つの順位を付ける
    ・HS の記録があれば確率を丸める前の値に置き換える
    ・馬場の表示を整える"""
    import copy
    r = copy.deepcopy(r)
    H = r.get("horses") or []
    hp = {int(h["馬番"]): h for h in (hsr or {}).get("horses", [])}
    for h in H:
        x = hp.get(int(h["馬番"]))
        h["SPL順位_記録"] = h.get("SPL順位")
        if x:
            h["勝率"], h["連対率"], h["三着内率"] = x.get("SPL勝率"), x.get("SPL連対率"), x.get("SPL3着内率")
    stored = (not hp) and all(h.get("SPL勝率順位") for h in H)   # 修正後の SIM1 記録（丸める前の確率で付けた順位）はそのまま使う
    rk = {k: spl_ranks(H, k) for k in ("勝率", "連対率", "三着内率")}
    for h in H:
        n = int(h["馬番"])
        if not stored:
            h["SPL勝率順位"], h["SPL連対率順位"], h["SPL3着内率順位"] = rk["勝率"][n], rk["連対率"][n], rk["三着内率"][n]
        h["SPL順位"] = h["SPL勝率順位"]
        g = [x for x in (h.get("注目") or []) if x != "H7・SPL ともに3位以内"]
        if h.get("H7順位", 99) <= 3 and h["SPL順位"] <= 3: g.append("H7・SPL ともに3位以内")
        h["注目"] = g
    hm = {int(h["馬番"]): h for h in H}
    for f in r.get("最終予想") or []:
        h = hm.get(int(f["馬番"]))
        if not h: continue
        f["SPL順位"] = h["SPL順位"]
        f["理由"] = _re.sub(r"・SPL 勝率\d+位", f"・SPL 勝率{h['SPL順位']}位", f.get("理由", ""))
    m = meta or {}
    r["馬場"] = track_label(r.get("馬場"), m.get("作成時刻") or m.get("HS作成時刻"), m.get("日付"))
    by, nsure, nitem = first_summary(H)
    r["初条件の分類"] = {k: v for k, v in by.items() if v}; r["初条件の頭数"] = nsure; r["初条件の項目数"] = nitem
    r["SPL順位の修正"] = any(h.get("SPL順位_記録") not in (None, h["SPL順位"]) for h in H)
    return r


# ── 着順確率テンソル（SPL）からの集計。各馬の確率を掛け合わせない ──
def load_tensor(hs_dir, rid):
    """→ (T, nums) または None。hs_dir/spl_tensor.npz（本番: T_{rid}・nums_{rid}／有馬記念の特別版: T・nums）"""
    import numpy as np
    from pathlib import Path
    p = Path(hs_dir) / "spl_tensor.npz"
    if not p.exists(): return None
    z = np.load(p)
    if f"T_{rid}" in z.files: return z[f"T_{rid}"], z[f"nums_{rid}"].astype(int)
    if "T" in z.files and len(z.files) == 2: return z["T"], z["nums"].astype(int)
    return None


class Tens:
    def __init__(self, T, nums):
        import numpy as np
        self.np = np; self.T = np.asarray(T, float); self.nums = [int(x) for x in nums]; self.ix = {n: i for i, n in enumerate(self.nums)}
        n = len(self.nums); I = np.arange(n)
        self.ii = I[:, None, None]; self.jj = I[None, :, None]; self.kk = I[None, None, :]

    def mask(self, S):
        return self.np.array([n in S for n in self.nums])

    def total(self): return float(self.T.sum())

    def p(self, cond):
        """cond(a, b, c) は 1着・2着・3着の位置の配列でのブール（ブロードキャスト）"""
        return float(self.T[self.np.broadcast_to(cond(self.ii, self.jj, self.kk), self.T.shape)].sum())

    def remain(self, S):
        m = self.mask(S); a, b, c = m[:, None, None], m[None, :, None], m[None, None, :]
        T = self.T
        P1 = float((T * a).sum()); P2 = float((T * (a & b)).sum()); P3 = float((T * (a & b & c)).sum())
        k = (~a).astype(int) + (~b).astype(int) + (~c).astype(int)
        dist = [float(T[self.np.broadcast_to(k == x, T.shape)].sum()) for x in range(4)]
        return dict(P1=P1, P2=P2, P3=P3, 取りこぼし=1 - P3, 除外馬の3着内頭数=dist)

    def bets(self, S, ax=None, ax2=None):
        """残った馬 S・軸 ax・2軸目 ax2 の買い方別（相手 = S から軸を除いた馬）。各方式の「1点以上的中」の確率は着順の和集合で計算"""
        np = self.np; T = self.T; m = self.mask(S); N = int(m.sum())
        a, b, c = m[:, None, None], m[None, :, None], m[None, None, :]
        C2 = lambda x: x * (x - 1) // 2 if x >= 2 else 0
        C3 = lambda x: x * (x - 1) * (x - 2) // 6 if x >= 3 else 0
        P = lambda msk: float(T[np.broadcast_to(msk, T.shape)].sum())
        out = [dict(方式="馬連BOX", 軸="", 相手=sorted(S), 点数=C2(N), 確率=P(a & b)),
               dict(方式="馬単BOX", 軸="", 相手=sorted(S), 点数=C2(N) * 2, 確率=P(a & b)),
               dict(方式="ワイドBOX", 軸="", 相手=sorted(S), 点数=C2(N), 確率=P((a.astype(int) + b + c) >= 2)),
               dict(方式="三連複BOX", 軸="", 相手=sorted(S), 点数=C3(N), 確率=P(a & b & c)),
               dict(方式="三連単BOX", 軸="", 相手=sorted(S), 点数=C3(N) * 6, 確率=P(a & b & c))]
        def axrow(name, need2, cnt, fn):
            if ax is None or (need2 and ax2 is None):
                return dict(方式=name, 軸="", 相手=[], 点数=0, 確率=None, 警告="軸を選んでいない" + ("（2頭目も必要）" if need2 else ""))
            axs = [ax] + ([ax2] if need2 else [])
            if any(x not in S for x in axs):
                return dict(方式=name, 軸="・".join(map(str, axs)), 相手=[], 点数=0, 確率=None, 警告="軸が除外されているため計算しない")
            if need2 and ax == ax2:
                return dict(方式=name, 軸=str(ax), 相手=[], 点数=0, 確率=None, 警告="1頭目と2頭目が同じ")
            pt = [x for x in sorted(S) if x not in axs]; pm = self.mask(set(pt)); k = len(pt)
            A_ = self.np.array([n == ax for n in self.nums]); B_ = self.np.array([n == ax2 for n in self.nums]) if need2 else None
            msk = fn(A_, B_, pm)
            return dict(方式=name, 軸="・".join(map(str, axs)), 相手=pt, 点数=cnt(k), 確率=P(msk) if cnt(k) else 0.0)
        v = lambda x: (x[:, None, None], x[None, :, None], x[None, None, :])
        def tri1(A_, B_, pm):   # 軸が3着内・残り2頭が相手
            a1, b1, c1 = v(A_); pa, pb, pc = v(pm)
            return (a1 & pb & pc) | (b1 & pa & pc) | (c1 & pa & pb)
        def tri2(A_, B_, pm):
            a1, b1, c1 = v(A_); a2, b2, c2 = v(B_); pa, pb, pc = v(pm)
            inA = a1 | b1 | c1; inB = a2 | b2 | c2; third = pa | pb | pc   # 3頭は別の馬なので、軸2頭以外の1頭が相手かどうか
            return inA & inB & third
        def tan1(A_, B_, pm):
            a1, _, _ = v(A_); _, pb, pc = v(pm); return a1 & pb & pc
        def tan12(A_, B_, pm):
            a1, _, _ = v(A_); _, b2, _ = v(B_); _, _, pc = v(pm); return a1 & b2 & pc
        def ren1(A_, B_, pm):
            a1, b1, _ = v(A_); pa, pb, _ = v(pm); return (a1 & pb) | (b1 & pa)
        def utan1(A_, B_, pm):
            a1, _, _ = v(A_); _, pb, _ = v(pm); return a1 & pb
        def wide1(A_, B_, pm):
            a1, b1, c1 = v(A_); pa, pb, pc = v(pm); return (a1 | b1 | c1) & (pa | pb | pc)
        out += [axrow("三連複1軸流し", False, C2, tri1), axrow("三連複2軸流し", True, lambda k: k, tri2),
                axrow("三連単1着固定", False, lambda k: k * (k - 1), tan1), axrow("三連単1着2着固定", True, lambda k: k, tan12),
                axrow("馬連1軸流し", False, lambda k: k, ren1), axrow("馬単1着固定", False, lambda k: k, utan1),
                axrow("ワイド1軸流し", False, lambda k: k, wide1)]
        for o in out: o["総額"] = o["点数"] * 100
        return out

    def trio(self, c):
        import itertools
        ix = [self.ix[h] for h in c]
        return float(sum(self.T[x, y, z] for x, y, z in itertools.permutations(ix)))

    def impact(self, S):
        """今の残り S から1頭外した／1頭戻したときの 1〜3着全頭残存確率の変化（ポイント）"""
        base = self.remain(S)["P3"]; out = {}
        for n in self.nums:
            if n in S: out[n] = ("除外時の低下", base - self.remain(S - {n})["P3"])
            else: out[n] = ("復活時の上昇", self.remain(S | {n})["P3"] - base)
        return base, out


def resolve(J, hide, drop=(), keep=()):
    """残す馬の集合。優先順位: 個別除外 ＞ 個別復活 ＞ 区分の非表示"""
    S = set()
    for n, x in J.items():
        n = int(n)
        if n in set(drop): continue
        if n in set(keep) or x["判定"] not in set(hide): S.add(n)
    return S


def check_ranks(r, X=None):
    """SPL の3つの順位が確率の降順か・着順確率の合計と馬番の対応（不合格の一覧）"""
    bad = []
    H = r.get("horses") or []
    for key, col in (("SPL勝率順位", "勝率"), ("SPL連対率順位", "連対率"), ("SPL3着内率順位", "三着内率")):
        o = sorted(H, key=lambda h: h.get(key) or 99)
        v = [_num(h.get(col)) or 0 for h in o]
        if any(v[i] < v[i + 1] for i in range(len(v) - 1)): bad.append(f'{r.get("race_id")}: {key} が{col}の降順でない')
    if X is not None:
        if abs(X.total() - 1) > 1e-6: bad.append(f'{r.get("race_id")}: 着順確率の合計 {X.total():.6f}')
        if sorted(X.nums) != sorted(int(h["馬番"]) for h in H): bad.append(f'{r.get("race_id")}: 着順確率の馬番が出走馬と合わない')
        if abs(X.remain(set(X.nums))["P3"] - 1) > 1e-6: bad.append(f'{r.get("race_id")}: 全馬を残しても100%にならない')
    return bad
