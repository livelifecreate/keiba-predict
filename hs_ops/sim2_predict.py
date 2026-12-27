"""第18次: 展開モデル SIM1-V3・SIM2-M5・SIM2-M6（＋重賞で取得できたときだけ T1・U1）を本番の全レースで計算して固定する。
  python3 hs_ops/sim2_predict.py --date 2026-12-27
入力: results/{日付}/hs（H7・SPL の固定記録）・results/{日付}/sim1（SIM1-V0 の固定記録）・runs.pkl（予想日より前）・netkeiba 調教ページ（1R 1回・保存）
出力: results/{日付}/sim2/ races.json・horses.csv・調教/{race_id}.json・sha256.txt（上書きしない）
  ・H7・SPL・SIM1・正式な買い目・購入条件は読むだけで変えない。研究用の買い目 P0〜P3 は「研究用」として別に保存（正式な記録に入れない）。
  ・伏兵・危険な人気馬・見落とし注意は表示のための条件（第18次 指示書 13章）。加点・減点・消去はしない。
  ・失敗しても H7・SPL・SIM1 には影響しない（このファイルは最後に動き、レースごとに失敗を記録して続ける）。
  ・SIM2=0 で無効。SIM2_TRAIN_FETCH=0 で netkeiba の調教ページを読まない（評価 A〜D が欠け、短評は本番CSVの値を使う）。
"""
import argparse, hashlib, json, math, os, re, sys, time, traceback
from datetime import datetime
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent; NG = BASE / "research/next_gen"
sys.path[:0] = [str(HERE), str(BASE)]
import sim1_core as C          # noqa: E402
import sim2_core as S2         # noqa: E402
import sim1_predict as SP      # noqa: E402
import course_info as CI       # noqa: E402
import sim2_status as ST       # noqa: E402

VERSION = "SIM2-本番 v18.1（2026-12-27）"
PACE_JP = {1: "スロー", 2: "平均", 3: "ハイ"}
LEG = {"馬なり": 0.0, "G前仕掛け": 0.5, "仕掛け": 0.5, "末強め": 1.0, "直強め": 1.0, "強め": 1.0, "末一杯": 1.5, "直一杯": 1.5, "一杯": 2.0, "叩き一杯": 2.0}


def _f(v, nd=3):
    try:
        v = float(v); return None if not math.isfinite(v) else round(v, nd)
    except (TypeError, ValueError): return None


def _i(v):
    try:
        v = float(v); return None if not math.isfinite(v) else int(round(v))
    except (TypeError, ValueError): return None


def leg(x):
    if not isinstance(x, str) or not x: return np.nan
    for k in sorted(LEG, key=len, reverse=True):
        if k in x: return LEG[k]
    return np.nan


def awase(x):
    if not isinstance(x, str) or not x: return np.nan
    return 1.0 if "先着" in x else -1.0 if "遅れ" in x else 0.0 if "併入" in x else np.nan


# ---------------------------------------------------------------- 調教（netkeiba・A〜D と短評）
_FAIL = [0]


def training(rid, out_dir, log, fetch=True):
    f = out_dir / "調教" / f"{rid}.json"
    if f.exists(): return json.loads(f.read_text(encoding="utf-8")), "保存済み"
    if not fetch: return {}, "取得しない設定"
    if _FAIL[0] >= 3: return {}, "3回続けて失敗したため取得をやめた（通信制限の可能性）"
    try:
        from netkeiba_scraper import fetch_training_data
        t0 = time.time(); d = fetch_training_data(rid) or {}
        rec = {k: dict(rank=v.rank, comment=v.comment, horse_num=v.horse_num, status=v.status) for k, v in d.items()}
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(dict(取得時刻=f"{datetime.now():%Y-%m-%d %H:%M:%S}", 取得元=f"netkeiba oikiri race_id={rid}", 所要秒=round(time.time() - t0, 1), 馬=rec),
                                ensure_ascii=False, indent=1), encoding="utf-8")
        _FAIL[0] = 0 if rec else _FAIL[0] + 1
        return dict(馬=rec), f"取得 {len(rec)}頭"
    except Exception as e:
        _FAIL[0] += 1
        log.append(f"{rid} 調教の取得に失敗（{type(e).__name__}）・評価は欠けとして計算"); return {}, "取得失敗"


# ---------------------------------------------------------------- うましる（重賞・取得済みの記事があるときだけ）
def umasiru(d, horses):
    """research/next_gen/v17/train_store/{日付}/structured/*.json から、出走馬の8割以上と馬名が一致する記事を探す"""
    sd = NG / "v17/train_store" / d / "structured"
    if not sd.exists(): return None, "記事の取得なし"
    nm = lambda s: re.sub(r"\s", "", str(s or ""))
    want = {nm(h) for h in horses}
    best = None
    for fp in sorted(sd.glob("*.json")):
        try: a = json.loads(fp.read_text(encoding="utf-8"))
        except Exception: continue
        got = {nm(h.get("馬名")) for h in a.get("馬", [])}
        r = len(want & got) / max(len(want), 1)
        if r >= 0.8 and (best is None or r > best[0]): best = (r, a, fp.name)
    if not best: return None, "このレースの記事なし"
    return best[1], f"{best[2]}（馬名一致 {best[0]:.0%}・取得 {best[1].get('取得日時')}）"


def um_feats(T, art):
    nm = lambda s: re.sub(r"\s", "", str(s or ""))
    by = {nm(h["馬名"]): h for h in art["馬"]}; rows = []
    for r in T.itertuples(index=False):
        h = by.get(nm(r.horse), {}); f = h.get("最終") or {}; p = h.get("前走最終") or {}; w = h.get("一週前") or {}
        o = dict(num=int(r.num), 記事評価=h.get("記事評価"))
        for pre, b in (("f", f), ("w", w), ("p", p)):
            for k in ("t4F", "t3F", "t1F", "t5F", "t6F"): o[f"{pre}_{k}"] = b.get(k)
            o[f"{pre}_施設"] = b.get("施設"); o[f"{pre}_コース"] = b.get("コース"); o[f"{pre}_脚色"] = b.get("脚色")
        o["f_併せ"] = h.get("最終の併せ"); rows.append(o)
    X = pd.DataFrame(rows)
    for p in ("f", "w", "p"):
        t1, t3, t4, t5, t6 = (pd.to_numeric(X[f"{p}_t{k}F"], errors="coerce") for k in (1, 3, 4, 5, 6))
        bad = ((t1.notna() & ~t1.between(10, 16)) | (t3.notna() & t1.notna() & (t3 <= t1)) | (t4.notna() & t3.notna() & (t4 <= t3)) | (t5.notna() & t4.notna() & (t5 <= t4)) |
               (t6.notna() & t5.notna() & (t6 <= t5)) | (t4.notna() & ~t4.between(45, 70)))
        for k in ("t6F", "t5F", "t4F", "t3F", "t1F"): X[f"{p}_{k}"] = pd.to_numeric(X[f"{p}_{k}"], errors="coerce").where(~bad)
        X[f"コース群_{p}"] = X[f"{p}_コース"].replace({"CW": "W系", "W": "W系", "北C": "W系"})
    X["f_leg"] = X.f_脚色.map(leg); X["f_aw"] = X.f_併せ.map(awase)
    X["f_acc"] = (X.f_t3F - X.f_t1F) / 2 - X.f_t1F
    X["f_grp"] = X.f_施設.astype(str) + X.コース群_f.astype(str)
    for k in ("t4F", "t1F", "acc"):
        g = X.groupby("f_grp")[f"f_{k}"]; n = g.transform("count")
        X[f"z_{k}"] = ((X[f"f_{k}"] - g.transform("mean")) / g.transform("std").replace(0, np.nan)).where(n >= 3)
    X["um_rank"] = X.記事評価.map({"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}); X["has_f"] = X.f_t1F.notna().astype(float)
    return X


# ---------------------------------------------------------------- 表示用の条件（指示書 13章・事前に固定）
def rank_of(s, asc=True):
    o = s.sort_values(ascending=asc, kind="mergesort"); return pd.Series(np.arange(1, len(o) + 1), index=o.index).reindex(s.index)


def alerts(h, n, cond_note):
    """h: 1頭の dict。cond_note: SIM1 記録の条件の注意（初芝・休養など）。戻り値 (伏兵, 危険, 見落とし) それぞれ理由の文字列リスト"""
    hide, risk, miss = [], [], []
    H7, V3, M5, M6 = h["H7順位"], h.get("V3順位"), h.get("M5順位"), h.get("M6順位")
    pop = h.get("人気"); pace = [h.get(f"V3_{k}順位") for k in ("スロー", "平均", "ハイ")]
    if H7 >= 6 and V3 and V3 <= 3: hide.append(f"H7 {H7}位・V3 {V3}位")
    if H7 >= 6 and M6 and M6 <= 3: hide.append(f"H7 {H7}位・M6 {M6}位")
    if H7 >= 6 and all(x and x <= 5 for x in (V3, M5, M6)): hide.append(f"H7 {H7}位・V3/M5/M6 すべて5位以内（{V3}/{M5}/{M6}）")
    if pop and pop >= 6 and all(x and x <= 5 for x in pace): hide.append(f"{pop}番人気・V3 の全ペースで5位以内（{'/'.join(map(str, pace))}）")
    sims = {k: v for k, v in (("V3", V3), ("M5", M5), ("M6", M6)) if v}
    big = [f"{k} {v}位" for k, v in sims.items() if H7 - v >= 5]
    if big: hide.append(f"H7 {H7}位より SIM が5位以上高い（{'・'.join(big)}）")
    if pop and pop >= 6 and h.get("V3上がり順位") and h["V3上がり順位"] <= 3: hide.append(f"{pop}番人気・V3 の上がり予想 {h['V3上がり順位']}位")
    if pop and pop <= 3 and V3 and M5 and M5 - V3 >= 3: risk.append(f"{pop}番人気・消耗補正で V3 {V3}位→M5 {M5}位")
    if pop and pop <= 3 and h.get("短評分類") == "不安": risk.append(f"{pop}番人気・調教短評「{h.get('調教短評')}」（不安の分類）")
    if pop and pop <= 5 and all(x and x >= 8 for x in pace): risk.append(f"{pop}番人気・V3 の全ペースで8位以下（{'/'.join(map(str, pace))}）")
    if H7 <= 3 and M6 and M6 >= 8: risk.append(f"H7 {H7}位・M6 {M6}位")
    if pop == 1 and H7 >= 6: miss.append(f"1番人気・H7 {H7}位")
    if h.get("SPL3着内率順位") and h["SPL3着内率順位"] <= 3 and H7 >= 6: miss.append(f"SPL 3着内率 {h['SPL3着内率順位']}位・H7 {H7}位")
    vals = [x for x in (H7, h.get("SPL勝率順位"), V3, M6) if x]
    if len(vals) >= 3 and max(vals) - min(vals) >= max(6, math.ceil(n * 0.4)): miss.append(f"H7・SPL・SIM の順位が大きく違う（{min(vals)}〜{max(vals)}位）")
    for kw in ("距離", "初芝", "初ダ", "ブリンカー", "休養", "休み明け", "昇級", "連勝", "少戦績", "初コース", "初距離", "初の", "去勢", "転厩"):
        for t in cond_note:
            if kw in t and t not in miss: miss.append(t)
    return hide, risk, miss


# ---------------------------------------------------------------- 研究用の買い目（P0〜P3・指示書 15章の規則・事前に固定）
def research_tickets(H7, rk):
    """H7: H7 の正式順位の馬番リスト。rk: {モデル: {馬番: 順位}}"""
    ax, top5 = H7[0], H7[:5]
    def six(p): return [tuple(sorted((ax,) + c)) for c in combinations([x for x in p if x != ax], 2)]
    pos = {x: i + 1 for i, x in enumerate(H7)}
    out = {"P0": dict(相手=top5[1:], 入替=None, 組=six(top5))}
    for name, m in (("P1", "V3"), ("P2", "M6")):
        c = [x for x in H7 if pos[x] >= 6 and rk[m].get(x, 99) <= 3]
        if c:
            b = min(c, key=lambda x: (rk[m][x], x)); p = top5[:4] + [b]
            out[name] = dict(相手=p[1:], 入替=dict(外す=top5[4], 入れる=b, 理由=f"H7 {pos[b]}位・{m} {rk[m][b]}位"), 組=six(p))
        else:
            out[name] = dict(相手=top5[1:], 入替=None, 組=six(top5))
    c = [x for x in H7 if pos[x] >= 6 and rk["V3"].get(x, 99) <= 3 and rk["M6"].get(x, 99) <= 3]
    if c:   # 同順位のとき: V3＋M6 の順位の合計 → M6 の順位 → 馬番の小さい方
        b = min(c, key=lambda x: (rk["V3"][x] + rk["M6"][x], rk["M6"][x], x)); p = top5[:4] + [b]
        out["P3"] = dict(相手=p[1:], 入替=dict(外す=top5[4], 入れる=b, 理由=f"H7 {pos[b]}位・V3 {rk['V3'][b]}位・M6 {rk['M6'][b]}位"), 組=six(p))
    else:
        out["P3"] = dict(相手=top5[1:], 入替=None, 組=six(top5))
    for v in out.values(): v["組"] = ["-".join(map(str, c)) for c in v["組"]]
    return out


# ---------------------------------------------------------------- 1レース
def one_race(rid, g, R, rc, s1, tr, art, d, TH, log):
    t0 = time.time(); n = len(g)
    T, Rr, U, H = S2.build_v3(g, R)
    nm2num = dict(zip(T.horse, T.num.astype(int)))
    trd = {}
    for k, v in (tr.get("馬") or {}).items():
        num = _i(v.get("horse_num")) or nm2num.get(k)
        if num: trd[int(num)] = v
    T = S2.sim2_feats(T, H, R, trd, d, TH); T = S2.predict_m56(T)
    has_tu = False
    if art is not None:
        X = um_feats(T, art)
        if X.has_f.sum() >= max(3, 0.5 * n):
            T = S2.predict_tu(T, X[["num", "has_f", "z_t4F", "z_t1F", "z_acc", "f_leg", "f_aw", "um_rank", "記事評価", "f_t4F", "f_t1F", "w_t4F", "w_t1F", "p_t4F", "p_t1F", "f_脚色"]])
            has_tu = True
    T = T.sort_values("num").reset_index(drop=True)
    for k, gcol, lcol in (("V3", "goal_SC", "l3_SC"), ("M5", "g_M5", "l3_M5"), ("M6", "g_M6", "l3_M6"), ("T1", "g_T1", "l3_T1"), ("U1", "g_U1", "l3_U1")):
        if gcol in T:
            T[f"{k}順位"] = rank_of(T[gcol]).astype(int); T[f"{k}上がり順位"] = rank_of(T[lcol]).astype(int)
    for kk in (1, 2, 3): T[f"V3_{PACE_JP[kk]}順位"] = rank_of(T[f"sc_goal_{kk}"]).astype(int)
    # SIM1-V0 と H7・SPL（固定記録から読むだけ）
    v0 = {int(h["馬番"]): h for h in (s1 or {}).get("horses", [])}
    H7 = [int(x) for x in rc["H7順"]]; pos = {x: i + 1 for i, x in enumerate(H7)}
    hsr = {int(h["馬番"]): h for h in rc.get("horses", [])}
    # SPL の各順位は HS の丸める前の確率の降順（同率は馬番の小さい方）。SIM1 の古い記録の「SPL順位」（3着内率順）は使わない
    def _sr(key):
        xs = sorted(hsr, key=lambda k: (-(float(hsr[k].get(key)) if hsr[k].get(key) is not None else -1), k)); return {k: i + 1 for i, k in enumerate(xs)}
    sr = {k: _sr(c) for k, c in (("勝", "SPL勝率"), ("連", "SPL連対率"), ("3", "SPL3着内率"))}
    rows = []
    for r in T.itertuples(index=False):
        num = int(r.num); h0 = v0.get(num, {}); hh = hsr.get(num, {})
        rk = [getattr(r, f"V3_{PACE_JP[k]}順位") for k in (1, 2, 3)]
        o = dict(馬番=num, 馬名=r.horse, 騎手=r.jockey, 人気=_i(h0.get("人気")) or _i(hh.get("単勝人気")), オッズ=h0.get("オッズ") or _f(hh.get("単勝オッズ"), 1),
                 H7順位=pos.get(num), H7軸点=_f(hh.get("H7軸点")), H7相手点=_f(hh.get("H7相手点")),
                 SPL勝率=_f(hh.get("SPL勝率"), 4), SPL連対率=_f(hh.get("SPL連対率"), 4), SPL3着内率=_f(hh.get("SPL3着内率"), 4),
                 SPL勝率順位=sr["勝"].get(num), SPL連対率順位=sr["連"].get(num), SPL3着内率順位=sr["3"].get(num),
                 V0順位=h0.get("SIM1順位"), V3順位=int(r.V3順位), M5順位=int(r.M5順位), M6順位=int(r.M6順位),
                 T1順位=_i(getattr(r, "T1順位", None)) if has_tu else None, U1順位=_i(getattr(r, "U1順位", None)) if has_tu else None,
                 V3からM5=int(r.M5順位) - int(r.V3順位), M5からM6=int(r.M6順位) - int(r.M5順位),
                 V3上がり順位=int(r.V3上がり順位), M5上がり順位=int(r.M5上がり順位), M6上がり順位=int(r.M6上がり順位),
                 V3上がり秒=_f(r.l3_SC, 2), M5上がり秒=_f(r.l3_M5, 2), M6上がり秒=_f(r.l3_M6, 2), 消耗補正秒=_f(r.r_M5, 2), 調教補正秒=_f(r.r_M6 - r.r_M5, 2),
                 V3ゴール秒=_f(r.goal_SC, 2), M5ゴール秒=_f(r.g_M5, 2), M6ゴール秒=_f(r.g_M6, 2),
                 V3予想4角=int(rank_of(T.p_c4_C)[T.num == num].iloc[0]), V3予想600m=int(rank_of(T.gap_SC)[T.num == num].iloc[0]), V3_600m差秒=_f(r.gap_SC, 2),
                 V3_スロー順位=rk[0], V3_平均順位=rk[1], V3_ハイ順位=rk[2], V3最良=min(rk), V3最悪=max(rk),
                 netkeiba調教評価=(trd.get(num) or {}).get("rank"), 調教短評=(trd.get(num) or {}).get("comment") or hh.get("調教") or None,
                 短評分類=r.cat if isinstance(r.cat, str) and (trd.get(num) or {}).get("comment") else None,
                 前回の短評分類=r.prev_cat if isinstance(getattr(r, "prev_cat", None), str) else None,
                 うましる評価=getattr(r, "記事評価", None) if has_tu else None, 最終4F=_f(getattr(r, "f_t4F", None), 1) if has_tu else None,
                 最終1F=_f(getattr(r, "f_t1F", None), 1) if has_tu else None, 一週前4F=_f(getattr(r, "w_t4F", None), 1) if has_tu else None,
                 前走最終4F=_f(getattr(r, "p_t4F", None), 1) if has_tu else None, 脚色=getattr(r, "f_脚色", None) if has_tu else None,
                 過去走数=_i(r.n_hist), 消去=("／".join(x for x in (h0.get("消去"), "上がり注意：末脚予測の不確実性" if any("上がりの予想" in t for t in (h0.get("注意") or [])) else None) if x) or None), 条件の注意=[t for t in (h0.get("条件の注意") or "").split("／") if t] + [t for t in (h0.get("注意") or []) if "上がりの予想" in t])
        rows.append(o)
    for o in rows:
        o["伏兵"], o["危険な人気馬"], o["見落とし注意"] = alerts(o, n, o["条件の注意"])
    rows.sort(key=lambda o: o["H7順位"] or 99)
    rkm = {m: {o["馬番"]: o[f"{m}順位"] for o in rows} for m in ("V3", "M5", "M6")}
    tix = research_tickets(H7, rkm)
    pace = {PACE_JP[k]: round(float(T[f"pS3_{k}"].iloc[0]) * 100, 1) for k in (1, 2, 3)}
    lead = T.sort_values("p_cf_C").num.astype(int).tolist()
    lone = [int(x) for x in T[(T.lead1) & (T.n_lead <= 1)].num]
    try:
        course = CI.info(rc["場"], rc["芝ダ"], rc["距離"], note=rc.get("コース表記"), cname=rc.get("使用コース") or "A")
    except Exception as e:   # コースマスタが読めなくても予想は続ける
        course = dict(内外="不明", 内外の根拠="", 状態=f"コースマスタを読めない（{type(e).__name__}）", 最終直線m=None, 高低差m=None, 使用コース="不明", 芝ダ=rc.get("芝ダ"))
    course["表記の取得元"] = rc.get("コース表記の取得元") or "なし"
    if course.get("芝ダ") == "芝" and not rc.get("使用コース"): course["使用コース"] = f"{course['使用コース']}（使用コースの表記を取得できず A の値）"
    order = {m: [o["馬番"] for o in sorted(rows, key=lambda o: o[f"{m}順位"])] for m in ("V3", "M5", "M6")}
    if has_tu:
        for m in ("T1", "U1"): order[m] = [o["馬番"] for o in sorted(rows, key=lambda o: o[f"{m}順位"])]
    scen = {k: [o["馬番"] for o in sorted(rows, key=lambda o: o[f"V3_{k}順位"])] for k in ("スロー", "平均", "ハイ")}
    form = dict(逃げ候補=lead[:3], 単騎逃げ候補=lone,
                先行=[int(x) for x in T[T.front_ab <= 0.25].sort_values("p_cf_C").num],
                位置の並び_4角=[int(x) for x in T.sort_values("p_c4_C").num])
    att = dict(伏兵=[dict(馬番=o["馬番"], 馬名=o["馬名"], 理由=o["伏兵"]) for o in rows if o["伏兵"]],
               危険な人気馬=[dict(馬番=o["馬番"], 馬名=o["馬名"], 理由=o["危険な人気馬"]) for o in rows if o["危険な人気馬"]],
               見落とし注意=[dict(馬番=o["馬番"], 馬名=o["馬名"], 理由=o["見落とし注意"]) for o in rows if o["見落とし注意"]],
               消耗で評価が落ちた馬=[dict(馬番=o["馬番"], 馬名=o["馬名"], 理由=[f"V3 {o['V3順位']}位→M5 {o['M5順位']}位（消耗補正 {o['消耗補正秒']:+.2f}秒）"]) for o in rows if o["V3からM5"] >= 3],
               調教で順位が上がった馬=[dict(馬番=o["馬番"], 馬名=o["馬名"], 理由=[f"M5 {o['M5順位']}位→M6 {o['M6順位']}位（調教補正 {o['調教補正秒']:+.2f}秒・{o['netkeiba調教評価'] or '評価なし'}「{o['調教短評'] or ''}」）"]) for o in rows if o["M5からM6"] <= -3])
    recs = []
    if not has_tu: recs.append("T1・U1: " + ("重賞以外は対象外" if not rc.get("重賞") else "うましるの記事が無い／時計が半数未満のため計算しない（推測で補わない）"))
    nmiss = sum(1 for o in rows if not o["netkeiba調教評価"])
    if nmiss: recs.append(f"netkeiba 調教評価の欠け {nmiss}頭（M6 は欠けのまま計算・不調とはみなさない）")
    return dict(race_id=rid, 場=rc["場"], R=rc["R"], レース名=rc["レース名"], 発走=rc["発走"], 芝ダ=rc["芝ダ"], 距離=rc["距離"], クラス=(s1 or {}).get("クラス") or rc["クラス"], 重賞=rc["重賞"], 頭数=n,
                購入条件=rc.get("購入条件"), HS_A=rc.get("HS_A"), 評価=(s1 or {}).get("評価"), 馬場=(s1 or {}).get("馬場"), コース=course,
                ペース_V3=pace, 隊列_V3=form, ペース別の着順_V3=scen, モデル別の着順=order, 注目=att, 研究用の買い目=tix,
                研究用の買い目の注="P0＝H7 の正式6点。P1〜P3 は第18次の比較記録（研究用・購入しない・正式な収支に入れない）。入替の規則は事前に固定。",
                horses=rows, 記録=recs, 所要秒=round(time.time() - t0, 1), 状態="ok"), T


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date", required=True); ap.add_argument("--out"); ap.add_argument("--hs-dir"); ap.add_argument("--sim1-dir")
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--run-kind", choices=["自動", "手動"], default="手動", help="自動＝土日の自動実行（run_weekend_job.sh が付ける）。手で動かすときは付けない＝手動")
    a = ap.parse_args(); d = a.date
    if os.environ.get("SIM2", "1") == "0": print("SIM2=0 のため実行しない"); return 0
    t0 = datetime.now()
    out = Path(a.out) if a.out else BASE / "results" / d / "sim2"
    if (out / "races.json").exists(): print(f"作成済みのため上書きしない: {out}"); return 0
    out.mkdir(parents=True, exist_ok=True)
    log = [f"版 {VERSION}"]
    E, races, meta0, src = SP.inputs_from_hs(d, a.hs_dir)
    s1dir = Path(a.sim1_dir) if a.sim1_dir else BASE / "results" / d / "sim1"
    s1 = {}
    if (s1dir / "races.json").exists():
        s1 = {r["race_id"]: r for r in json.loads((s1dir / "races.json").read_text(encoding="utf-8"))["races"]}
    else: log.append("SIM1 の記録が無い（V0 と消去判定の列は空）")
    el = s1dir / "消去判定" / "消去判定.json"
    if el.exists():
        try:
            for rid_, r in (json.loads(el.read_text(encoding="utf-8")).get("races") or {}).items():
                LBL = {"消去候補A": "A：消去有力", "消去候補B": "B：消去検討", "展開注意": "展開注意：展開不利", "判断保留": "判断保留：個別確認", "判定不能": "判定不能：データ不足"}
                m = {int(h["馬番"]): LBL.get(h.get("判定"), h.get("判定") or None) for h in (r.get("horses") or {}).values()}
                for h in s1.get(rid_, {}).get("horses", []): h["消去"] = m.get(int(h["馬番"]))
        except Exception as e: log.append(f"消去判定を読めない（{type(e).__name__}）")
    R = pd.read_pickle(NG / "v6/ckpt/runs.pkl"); R["rid"] = R.rid.astype(str)        # 自作のレース結果表（週次で作り直し）
    R = R[pd.to_datetime(R.dt) < pd.Timestamp(d)].copy()
    log.append(f"入力: {src}・レース結果の最終日 {pd.to_datetime(R.dt).max().date()}（予想日より前だけ）")
    M, MV3, st, _ = S2.load()
    for fn in ("sim2_models.json", "sim1_models_V3.json", "sim2_static.json", "res_hist.csv.gz"):
        log.append(f"モデル {fn} sha256 {hashlib.sha256((S2.MD / fn).read_bytes()).hexdigest()[:12]}")
    TH = S2.train_history(); log.append(f"調教の履歴 {len(TH)}件（〜{TH.dt.max().date()}）")
    fetch = not a.no_fetch and os.environ.get("SIM2_TRAIN_FETCH", "1") != "0"
    baba = {}
    try:
        import baba_info as BI
        bf = out / "馬場情報.json"
        baba = json.loads(bf.read_text(encoding="utf-8")) if bf.exists() else (BI.get(d, out) if fetch else {})
        log.append(f"当日の馬場情報（JRA）: 取得 {baba.get('取得時刻', 'なし')}" + (f"・失敗 {baba['失敗']}" if baba.get("失敗") else ""))
    except Exception as e:
        log.append(f"当日の馬場情報を取得できない（{type(e).__name__}）・予想は続ける")
    bias = {}
    try:
        bj = json.loads((BASE / "results" / d / "track_bias.json").read_text(encoding="utf-8")); bias = dict(更新=bj.get("updated"), 行=dict(zip((bj.get("summary") or {}).keys(), bj.get("lines") or [])))
    except Exception:
        pass
    outs, allh = [], []
    for rid in sorted(races, key=lambda x: (races[x]["発走"], x)):
        rc = races[rid]; g = E[E.rid == rid].copy()
        try:
            if g.empty: raise RuntimeError("出走馬の入力なし")
            tr, tmsg = training(rid, out, log, fetch)
            if str(rc.get("芝ダ", ""))[:1] == "芝" and (fetch or (out / "コース表記" / f"{rid}.txt").exists()):
                nt = CI.race_note(rid, out / "コース表記")
                if nt and nt.get("表記"):
                    rc = dict(rc, コース表記=nt["表記"], 使用コース=CI.letter(nt["表記"]), コース表記の取得元=f"{nt['取得元']}「{nt['表記']}」")
            art, amsg = umasiru(d, g.horse.tolist()) if rc.get("重賞") else (None, "重賞以外")
            r, T = one_race(rid, g, R, rc, s1.get(rid), tr, art, d, TH, log)
            r["記録"] = [f"調教: {tmsg}", f"うましる: {amsg}"] + r["記録"]
            r["当日の馬場"] = dict((baba.get("競馬場") or {}).get(rc["場"]) or {}, 取得時刻=baba.get("取得時刻"))
            r["当日の馬場傾向"] = dict(内容=bias.get("行", {}).get(f"{rc['場']}{rc['芝ダ']}"), 更新=bias.get("更新"), 注="予想時刻までに確定したレースだけで集計（表示のみ）")
            r["確認"] = check(r)
            outs.append(r)
            keep = ["rid", "num", "horse", "goal_SC", "l3_SC", "gap_SC", "g_M5", "l3_M5", "r_M5", "g_M6", "l3_M6", "r_M6", "V3順位", "M5順位", "M6順位",
                    "V3_スロー順位", "V3_平均順位", "V3_ハイ順位", "pS3_1", "pS3_2", "pS3_3", "tr_now", "tcomment", "cat", "prev_cat", "res_m", "st_l3_w", "st_l3_front", "hp_prob"]
            keep += [c for c in ("g_T1", "l3_T1", "g_U1", "l3_U1", "T1順位", "U1順位") if c in T]
            allh.append(T[[c for c in keep if c in T]])
        except Exception as e:
            traceback.print_exc()
            outs.append(dict(race_id=rid, 場=rc.get("場"), R=rc.get("R"), レース名=rc.get("レース名"), 発走=rc.get("発走"), 状態="失敗", 失敗=f"{type(e).__name__}: {e}"))
    first_st = min((str(r.get("発走") or "23:59") for r in races.values()), default="23:59")
    late = f"{t0:%Y-%m-%d %H:%M}" > f"{d} {first_st}"
    meta = dict(日付=d, 作成時刻=f"{datetime.now():%Y-%m-%d %H:%M:%S}", 所要秒=round((datetime.now() - t0).total_seconds(), 1), 版=VERSION,
                テスト=bool(meta0.get("テスト")) or bool(a.out), 実行方法=a.run_kind, 実行開始時刻=f"{t0:%Y-%m-%d %H:%M:%S}",
                予想確定時刻=f"{datetime.now():%Y-%m-%d %H:%M:%S}", 記録=log,
                注=("最初のレースの発走後に作成（予想日より前のデータだけを使用）。" if late else "") + "集計に入れるかはレースごとの「集計の区分」（sim2_status.py）。" +
                   "V3・M5・M6 は展開の研究モデル（第17次 時系列修正版）。正式な順位・買い目は H7。M6 の上がり改善は第17次で未確認。")
    for r in outs: r["集計の区分"] = ST.classify(meta, r, d)       # 第18.5次: レースごとに 区分・集計対象・除外理由
    meta["集計の区分の件数"] = {k: sum(r["集計の区分"]["区分"] == k for r in outs) for k in sorted({r["集計の区分"]["区分"] for r in outs})}
    (out / "races.json").write_text(json.dumps(dict(meta=meta, races=outs), ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if allh: pd.concat(allh).to_csv(out / "horses.csv", index=False, encoding="utf-8-sig")
    with open(out / "sha256.txt", "w") as f:
        for fn in ("races.json", "horses.csv"):
            if (out / fn).exists(): f.write(f"{hashlib.sha256((out / fn).read_bytes()).hexdigest()}  {fn}\n")
    ok = sum(r["状態"] == "ok" for r in outs)
    print("\n".join(log)); print(f"固定 → {out}  {len(outs)}R（成功 {ok}）・所要 {meta['所要秒']}秒")
    for r in outs:
        if r.get("確認"): print(f"  ⚠ 確認で問題 {r['race_id']}: {r['確認']}")
    return 0


def check(r):
    """順位の重複・欠け、馬番の重複、研究用買い目の点数・軸を確かめる"""
    bad = []; n = r["頭数"]; nums = [h["馬番"] for h in r["horses"]]
    if len(set(nums)) != n: bad.append("馬番の重複")
    for k in ("H7順位", "V3順位", "M5順位", "M6順位", "V3_スロー順位", "V3_平均順位", "V3_ハイ順位"):
        v = sorted(h[k] for h in r["horses"] if h.get(k) is not None)
        if v != list(range(1, n + 1)): bad.append(f"{k} が1〜{n}の並びでない")
    ax = min(r["horses"], key=lambda h: h["H7順位"] or 99)["馬番"]
    for p, t in r["研究用の買い目"].items():
        if len(t["組"]) != 6 or not all(str(ax) in c.split("-") for c in t["組"]): bad.append(f"{p} の組が6点・軸入りでない")
    return bad


if __name__ == "__main__":
    sys.exit(main())
