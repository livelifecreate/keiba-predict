"""
出走馬ごとの「強み・弱み」コメント自動生成（2026-09-20）

予想の壁打ちで毎回確認していた観点をルール化して、予想CSV / Streamlit に出す。採点には使わない（表示のみ）。
  能力指数の位置づけ / 距離経験 / コース実績 / 道悪成績 / 重賞実績・格 / 前走 / 休み明け / 調教コメントの実績 /
  堅実さ / 人気と総合点のズレ / 斤量

データ: 通算成績は cache/horse_full_history/{馬ID}.json（fetch_full_career.py と同じ形式）。
  無い・古い（出馬表の直近走より前で止まっている）馬だけ netkeiba から1回取得して保存する。
  通信制限（空応答）が3頭続いたらその実行中は取得をやめ、手元にある情報だけでコメントを作る。
  環境変数 HORSE_NOTES=0 で無効化。
"""
import json, os, re, statistics

import numpy as np
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
FULL_DIR = BASE / "cache" / "horse_full_history"
WET = ("稍", "重", "不", "稍重", "不良")
NAR = {"門別", "帯広", "盛岡", "水沢", "浦和", "船橋", "大井", "川崎", "金沢", "笠松", "名古屋", "園田", "姫路", "高知", "佐賀"}
_fail_streak = 0
_fetch_disabled = False


def enabled() -> bool:
    return os.environ.get("HORSE_NOTES", "1") != "0"


# ------------------------------------------------------------------ 通算成績
def _d(s: str):
    m = re.search(r"(\d{4})[年/](\d{1,2})[月/](\d{1,2})", s or "")
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def career(horse_id: str, latest_run) -> list[dict]:
    """通算成績（新しい順）。キャッシュが出馬表の直近走より古ければ取り直す"""
    global _fail_streak, _fetch_disabled
    if not horse_id:
        return []
    p = FULL_DIR / f"{horse_id}.json"
    recs = []
    if p.exists():
        try:
            recs = json.loads(p.read_text())
        except Exception:
            recs = []
    newest = _d(recs[0]["date_raw"]) if recs else None
    if recs and (latest_run is None or (newest and newest >= latest_run)):
        return recs
    if _fetch_disabled:
        return recs
    try:
        from fetch_missing_history import fetch_full_history
        new = fetch_full_history(horse_id)
    except Exception:
        new = []
    if not new:
        _fail_streak += 1
        if _fail_streak >= 3:
            _fetch_disabled = True
            print("  [強み弱み] 通算成績が3頭連続で取得できず（通信制限の可能性）→ この実行では取得を中止")
        return recs
    _fail_streak = 0
    FULL_DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(new, ensure_ascii=False))
    return new


def _level(race_raw: str) -> int:
    s = race_raw or ""
    if re.search(r"\((GI|G1|JpnI)\)", s): return 7
    if re.search(r"\((GII|G2|JpnII)\)", s): return 6
    if re.search(r"\((GIII|G3|JpnIII)\)", s): return 5
    if re.search(r"\((L|OP)\)", s) or "オープン" in s: return 4
    if "3勝" in s or "1600万" in s: return 3
    if "2勝" in s or "1000万" in s: return 2
    if "1勝" in s or "500万" in s: return 1
    return 0


def comeback_reasons(flat: list[dict], surface: str, dist: int, race_class: int) -> list[str]:
    """前走（flat[0]・新しい順）の大敗に「理由」があるか。analyze/comeback_test.py と同じ6区分"""
    p, prior = flat[0], flat[1:]

    def c1r(r):
        c1 = str(r.get("corner", "")).split("-")[0]
        f = str(r.get("field", ""))
        return int(c1) / int(f) if c1.isdigit() and f.isdigit() and int(f) else None

    out = []
    usual = [x for x in (c1r(r) for r in prior[:5]) if x is not None]
    if c1r(p) is not None and usual and c1r(p) - sum(usual) / len(usual) >= 0.3:
        out.append("出遅れ・位置取り負け")
    if p.get("track") in ("重", "不"):
        out.append("道悪")
    m = re.match(r"^(芝|ダ)(\d+)", p.get("dist_raw", ""))
    if m and dist and abs(int(m.group(2)) - dist) >= 400:
        out.append(f"距離{m.group(2)}m")
    if m and m.group(1) != surface:
        out.append("芝ダ替わり")
    if min(_level(p.get("race_raw", "")), 5) > min(race_class, 5):
        out.append("格上挑戦")
    d0, d1 = _d(p.get("date_raw", "")), (_d(prior[0].get("date_raw", "")) if prior else None)
    if d0 and d1 and (d0 - d1).days >= 120:
        out.append("休み明け")
    return out


def _wdelta(r):
    m = re.search(r"\(([+-]?\d+)\)", str(r.get("weight", "")))
    return int(m.group(1)) if m else None


def excuse_reasons(flat: list[dict], surface: str, dist: int, race_class: int) -> list[str]:
    """comeback_reasons に「馬体重±15kg以上」「得意距離から外れた」を足した版（2026-10-24・表示の参考）"""
    out = comeback_reasons(flat, surface, dist, race_class)
    p, prior = flat[0], flat[1:]
    wd = _wdelta(p)
    if wd is not None and abs(wd) >= 15:
        out.append(f"馬体重{wd:+d}kg")
    m = re.match(r"^(芝|ダ)(\d+)", p.get("dist_raw", ""))
    if m and dist and 200 <= abs(int(m.group(2)) - dist) < 400 and m.group(1) == surface:
        near = [r for r in prior if r.get("dist_raw", "").startswith(surface)
                and (x := re.search(r"(\d+)", r["dist_raw"])) and abs(int(x.group(1)) - dist) <= 100]
        t3 = sum((_pos(r) or 99) <= 3 for r in near)
        if t3 >= 1:
            out.append(f"距離{m.group(2)}m（今回の{dist}m前後は3着内{t3}回）")
    return out


def _pos(r):
    return int(r["pos_raw"]) if str(r.get("pos_raw", "")).isdigit() else None


# ハイペースの基準（analyze/highpace_front_test.py・2026-12-05）: 前半3F−後半3F が芝ダ×距離帯の全走で最も前傾な25%の境目
HIGH_PACE = {("ダ", 0): -3.4, ("ダ", 1): -8.3, ("ダ", 2): -2.5, ("ダ", 3): -6.9,
             ("芝", 0): -1.5, ("芝", 1): -0.5, ("芝", 2): -0.2, ("芝", 3): -0.5}


def lead_pace(r):
    """その走で逃げていたら ("hp"=ハイペース / "slow"=そうでない, ペース表記)。逃げていない・不明なら None"""
    c1 = str(r.get("corner", "")).split("-")[0]
    m = re.match(r"^(芝|ダ)(\d+)", r.get("dist_raw", ""))
    pm = re.match(r"^(\d+\.\d)-(\d+\.\d)$", str(r.get("pace", "")))
    if c1 != "1" or not m or not pm:
        return None
    d = int(m.group(2))
    band = 0 if d <= 1400 else 1 if d <= 1700 else 2 if d <= 2000 else 3
    diff = float(pm.group(1)) - float(pm.group(2))
    return ("hp" if diff <= HIGH_PACE[(m.group(1), band)] else "slow"), r["pace"]


def _stat(rs):
    ps = [p for p in (_pos(r) for r in rs) if p]
    return len(ps), sum(p == 1 for p in ps), sum(p <= 3 for p in ps)


def _short(race_raw: str) -> str:
    return re.sub(r"^(関西TV|東海テレビ杯|日刊スポ賞|産経賞|農林水産省賞典|読売|KBS|HTB|TV|UHB|STV)", "", race_raw or "")


_RACE_INDEX = None


def race_index() -> dict:
    """{(日付, 競馬場, レース名の先頭): (芝ダ, [馬ID,...])} … 過去レースのレベル算出用"""
    global _RACE_INDEX
    if _RACE_INDEX is None:
        _RACE_INDEX = {}
        for p in (BASE / "cache" / "race_result").glob("*.json"):
            try:
                d = json.loads(p.read_text())
            except Exception:
                continue
            dt = _d(d.get("date", ""))
            if not dt:
                continue
            key = (dt, d.get("venue", ""), re.sub(r"[\s　]", "", d.get("race_name", ""))[:6])
            _RACE_INDEX[key] = (d.get("surface", ""), [e.get("horse_id") for e in d.get("entries", []) if e.get("horse_id")])
    return _RACE_INDEX


def past_race_level(rec: dict, theta: dict, mu: float, sd: float):
    """過去レースのレベル（出走メンバーの能力指数の平均・偏差値）。不明なら None"""
    dt = _d(rec.get("date_raw", ""))
    venue = next((v for v in ("札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉")
                  if v in rec.get("kaisan", "")), "")
    if not dt or not venue:
        return None
    name = re.sub(r"[\s　]", "", re.sub(r"\(.*?\)", "", rec.get("race_raw", "")))[:6]
    hit = race_index().get((dt, venue, name))
    if not hit:
        return None
    vals = [theta[h] for h in hit[1] if h in theta]
    if len(vals) < max(4, len(hit[1]) * 0.5):
        return None
    return 50 + 10 * (float(np.mean(vals)) - mu) / sd


def running_style(recs: list[dict], surface: str) -> str:
    """近5走（同じ芝ダ・平地）の通過順から脚質を判定。最初のコーナーの位置÷頭数の平均で分類"""
    ratios, firsts = [], []
    for r in recs:
        if not r.get("dist_raw", "").startswith(surface):
            continue
        c = re.findall(r"\d+", r.get("corner", "") or "")
        f = str(r.get("field", ""))
        if not c or not f.isdigit() or int(f) < 5:
            continue
        ratios.append((int(c[0]) - 1) / (int(f) - 1))
        firsts.append(int(c[0]))
        if len(ratios) == 5:
            break
    if len(ratios) < 2:
        return ""
    m = sum(ratios) / len(ratios)
    lead = sum(1 for x in firsts if x == 1)
    if lead >= 2 or m <= 0.08:
        name = "逃げ"
    elif m <= 0.33:
        name = "先行"
    elif m <= 0.66:
        name = "差し"
    else:
        name = "追込"
    return f"{name}（近{len(ratios)}走の序盤 平均{sum(firsts) / len(firsts):.1f}番手）"


# ------------------------------------------------------------------ コメント生成
def _cls_name(race_raw: str) -> str:
    s = race_raw or ""
    for k in ("重賞", "OP", "3勝クラス", "2勝クラス", "1勝クラス", "未勝利", "新馬"):
        pass
    if re.search(r"\((GI|G1|GII|G2|GIII|G3|Jpn)", s): return "重賞"
    if re.search(r"\((L|OP)\)", s) or "オープン" in s: return "OP"
    if "3勝" in s: return "3勝クラス"
    if "2勝" in s: return "2勝クラス"
    if "1勝" in s: return "1勝クラス"
    if "未勝利" in s: return "未勝利"
    if "新馬" in s: return "新馬"
    return "2勝クラス"


def build(sorted_results, race_info, race_class: int, track_condition: str, odds_map: dict,
          training_data: dict, plan_d_info: dict | None, race_date, theta_map=None) -> list[dict]:
    """[{num, name, strengths:[...], weaknesses:[...]}, ...] を予想順位順で返す"""
    surface = "芝" if race_info.surface == "芝" else "ダ"
    m = re.search(r"(\d+)", str(race_info.distance))
    dist = int(m.group(1)) if m else 0
    venue = race_info.venue
    wet_today = bool(track_condition) and track_condition != "良"
    pops = {}
    if odds_map:
        for k, (nm, _) in enumerate(sorted(odds_map.items(), key=lambda x: x[1]), 1):
            pops[nm] = k
    n = len(sorted_results)
    dev_order = []
    if plan_d_info:
        dev_order = sorted([nm for nm, r in plan_d_info.items() if r["dev"] is not None], key=lambda nm: -plan_d_info[nm]["dev"])
    weights = []
    for e, _ in sorted_results:
        try:
            weights.append(float(e.weight_carried))
        except (TypeError, ValueError):
            weights.append(None)
    wmax = max([w for w in weights if w is not None], default=None)

    out = []
    for rank, ((e, d), w) in enumerate(zip(sorted_results, weights), 1):
        S, W = [], []
        latest = _d(e.recent_races[0]) if e.recent_races else None
        recs = [r for r in career(getattr(e, "horse_id", ""), latest) if (_d(r["date_raw"]) or date.min) < race_date]
        turf = [r for r in recs if r.get("dist_raw", "").startswith(surface)]

        # 1. 能力指数
        if plan_d_info:
            r = plan_d_info[e.horse_name]
            if r["dev"] is None:
                W.append("能力指数なし（対戦データ不足）")
            else:
                k = dev_order.index(e.horse_name) + 1
                if k == 1 and len(dev_order) > 1:
                    gap = r["dev"] - plan_d_info[dev_order[1]]["dev"]
                    S.append(f"能力指数{r['dev']:.0f}はメンバー1位（2位に{gap:.0f}差）")
                elif k <= 3:
                    S.append(f"能力指数{r['dev']:.0f}（メンバー{k}位）")
                elif k > len(dev_order) * 2 / 3:
                    W.append(f"能力指数{r['dev']:.0f}はメンバー下位（{k}位/{len(dev_order)}頭）")

        if recs:
            # 2. 距離
            ds = [int(x.group(1)) for x in (re.search(r"(\d+)", r["dist_raw"]) for r in turf) if x]
            same = [r for r in turf if abs(int(re.search(r"(\d+)", r["dist_raw"]).group(1)) - dist) <= 100]
            c, wn, t3 = _stat(same)
            if c == 0 and ds:
                if max(ds) < dist - 100:
                    W.append(f"{dist}mは未経験（最長{max(ds)}m）")
                elif min(ds) > dist + 100:
                    W.append(f"{dist}mは未経験（最短{min(ds)}m）")
            elif c >= 2 and t3 / c >= 0.5:
                S.append(f"{dist}m前後は{c}走{wn}勝・3着内{t3}回")
            elif c >= 3 and t3 == 0:
                W.append(f"{dist}m前後は{c}走して3着内なし")

            # 3. コース
            here = [r for r in turf if venue and venue in r.get("kaisan", "")]
            c, wn, t3 = _stat(here)
            same_course = [r for r in here if re.search(r"(\d+)", r["dist_raw"]) and int(re.search(r"(\d+)", r["dist_raw"]).group(1)) == dist]
            sc_best = min([p for p in (_pos(r) for r in same_course) if p], default=None)
            if sc_best and sc_best <= 3:
                best = min(same_course, key=lambda r: (_pos(r) or 99, -_level(r["race_raw"])))
                S.append(f"同コース（{venue}{surface}{dist}）で{_short(best['race_raw'])}{_pos(best)}着")
            elif c >= 2 and t3 / c >= 0.5:
                S.append(f"{venue}{surface}は{c}走{wn}勝・3着内{t3}回")
            if c == 0:
                W.append(f"{venue}{surface}は初めて")
            elif c >= 3 and t3 == 0:
                W.append(f"{venue}{surface}は{c}走して3着内なし")

            # 4. 道悪（当日が道悪のときだけ）
            if wet_today:
                wets = [r for r in turf if r.get("track") in WET]
                c, wn, t3 = _stat(wets)
                # 重賞の道悪で「3着内」または「人気より上の着順で5着内」だけを強みとして拾う
                graded = [r for r in wets if _level(r["race_raw"]) >= 5 and (_pos(r) or 99) <= 5
                          and ((_pos(r) or 99) <= 3 or (str(r.get("pop", "")).isdigit() and _pos(r) < int(r["pop"])))]
                if c == 0:
                    W.append("道悪は未経験")
                else:
                    if t3 / c >= 0.4:
                        S.append(f"道悪{c}走{wn}勝・3着内{t3}回")
                    elif t3 == 0 and c >= 2:
                        worst = max(wets, key=lambda r: _pos(r) or 0)
                        W.append(f"道悪{c}走で3着内なし（{_short(worst['race_raw'])}{_pos(worst)}着など）")
                    elif c == 1 and t3 == 0:
                        W.append(f"道悪は1走のみで{_pos(wets[0])}着")
                    elif t3 / c < 0.25:
                        W.append(f"道悪は{c}走で3着内{t3}回")
                    if graded:
                        g = max(graded, key=lambda r: (_level(r["race_raw"]), -(_pos(r) or 99)))
                        S.append(f"{g['track']}の{_short(g['race_raw'])}で{_pos(g)}着（{g.get('pop', '?')}番人気）")

            # 5. 格（OP以上のレース）
            if race_class >= 4:
                gr = [r for r in recs if _level(r["race_raw"]) >= 5]
                gt3 = [r for r in gr if (_pos(r) or 99) <= 3]
                if gt3:
                    b = max(gt3, key=lambda r: (_level(r["race_raw"]), -(_pos(r) or 99)))
                    S.append(f"重賞3着内{len(gt3)}回（{_short(b['race_raw'])}{_pos(b)}着など）")
                elif not gr and race_class >= 5:
                    W.append(f"重賞初挑戦（前走 {_short(recs[0]['race_raw'])}）")
                elif len(gr) >= 3:
                    W.append(f"重賞は{len(gr)}走して3着内なし")

            # 6. 前走
            last, lp = recs[0], _pos(recs[0])
            jumps = sum(1 for r in recs[:3] if r.get("dist_raw", "").startswith("障"))
            if jumps:
                W.append(f"近3走のうち{jumps}走が障害戦（平地は{next((r['date_raw'][:7] for r in recs if not r.get('dist_raw', '').startswith('障')), '?')}以来）")
            elif lp == 1:
                S.append(f"前走{_short(last['race_raw'])}1着")
            elif lp and lp <= 5 and _level(last["race_raw"]) >= 5:
                S.append(f"前走{_short(last['race_raw'])}{lp}着")
            elif lp and lp >= 10:
                W.append(f"前走{_short(last['race_raw'])}{lp}着（{last.get('margin', '')}秒差）")

            # 6b. 前走のレースレベル（メンバーの平均能力）と着差
            if theta_map is not None and lp:
                lv = past_race_level(last, *theta_map)
                if lv is not None:
                    try:
                        mg = float(last.get("margin", ""))
                    except (TypeError, ValueError):
                        mg = None
                    base_lv = {"新馬": 42, "未勝利": 42, "1勝クラス": 48, "2勝クラス": 55,
                               "3勝クラス": 64, "OP": 68, "重賞": 71}.get(_cls_name(last["race_raw"]), 55)
                    if lv >= base_lv + 5 and lp <= 8:
                        s_txt = f"前走は相手が強い一戦（メンバーレベル{lv:.0f}）で{lp}着"
                        if mg is not None and 0 < mg <= 0.5:
                            s_txt += f"・{mg}秒差"
                        S.append(s_txt)
                    elif lv <= base_lv - 5 and lp <= 3:
                        W.append(f"前走{lp}着は相手が手薄な一戦（メンバーレベル{lv:.0f}）")
                    if mg is not None and 4 <= lp <= 8 and mg <= 0.3:
                        S.append(f"前走は{lp}着でも{mg}秒差（見た目より僅差）")
                    elif mg is not None and lp <= 3 and mg >= 1.0:
                        W.append(f"前走{lp}着だが勝ち馬から{mg}秒差")

            # 7. 休み明け（2勝クラス以上・芝14,736頭の集計: 4〜6か月は複勝率が人気比-1.6pt、半年以上は-3.9pt）
            ld = _d(last["date_raw"])
            if ld:
                days = (race_date - ld).days
                if days >= 180:
                    W.append(f"約{days // 30}か月ぶり（半年以上の休み明けは人気以下に走りやすい）")
                elif days >= 120:
                    W.append(f"約{days // 30}か月の休み明け")

            # 9. 堅実さ
            r8 = [p for p in (_pos(r) for r in recs[:8]) if p]
            if len(r8) >= 6 and 1 not in r8 and sum(p <= 5 for p in r8) >= 4:
                S.append(f"近{len(r8)}走で掲示板{sum(p <= 5 for p in r8)}回と堅実（ただし勝ち星なし）")

            # 12. 地方デビューで中央の出走が少ない（analyze/nar_history_test.py・2勝以上n=213:
            #     3着内率8.0%に対し案Gの期待14.5%・学習/テストとも過大評価。能力指数は中央のレースしか数えない）
            is_nar = [re.sub(r"\d", "", r.get("kaisan", "")) in NAR for r in recs]
            n_jra = is_nar.count(False)
            if is_nar[-1] and n_jra <= 3:
                W.append(f"地方デビューで中央はまだ{n_jra}走（能力指数が当てになりにくい。同じ形の馬は3着内8%で、案Gの見込み15%を下回る）")

            # 13. 巻き返し候補（analyze/comeback_test.py・2勝以上）: 案G上位3頭で前走10着以下、かつ大敗に理由がある馬は
            #     人気から見込まれるより3着内+5.4pt（学習+6.3/テスト+4.3・n=393）、複勝回収104%（上位3除外91%）。
            #     理由のない大敗は+1.6ptで優位なし。表示のみ（順位は変えない）
            flat = [r for r in recs if not r.get("dist_raw", "").startswith("障")]
            why = comeback_reasons(flat, surface, dist, race_class) if flat else []
            if rank <= 3 and flat and (_pos(flat[0]) or 0) >= 10 and why:
                S.append(f"巻き返し候補: 前走{_pos(flat[0])}着は{'・'.join(why)}（能力上位で理由のある大敗は、人気より3着内+5pt・複勝回収104%）")
            # 14. 理由のある負け（2026-10-24・表示のみ・analyze/excused_loss_test.py）: 前走6着以下で、休み明け・距離・道悪・馬体重などの理由がある馬。
            #     上の巻き返し候補（検証済み）に当たらない馬すべてに出す。ふだん走れている馬（近4走に3着内か0.5秒差内）は
            #     理由なしの凡走より3着内率が高い（16.2% vs 14.3%）が、案G・人気にほぼ織り込み済み（人気比-0.5pt）で採点には足さない。
            #     理由はあっても大敗続きの馬は、案Gの見込みより3着内-6.6pt（学習-8.3/テスト-5.3・n=1543）と過大評価なので弱みに出す
            elif flat and (_pos(flat[0]) or 0) >= 6:
                why = excuse_reasons(flat, surface, dist, race_class)

                def _close(r):
                    try:
                        return (_pos(r) or 99) <= 3 or float(r.get("margin", "")) <= 0.5
                    except ValueError:
                        return False
                mg = flat[0].get("margin", "")
                head = f"前走{_pos(flat[0])}着" + (f"（{mg}秒差）" if mg else "")
                if why and any(_close(r) for r in flat[1:5]):     # ふだんは走れている馬
                    S.append(f"{head}は{'・'.join(why)}（理由のある負け・参考）")
                elif why and len(flat) >= 2:
                    W.append(f"{head}は{'・'.join(why)}だが、その前も大敗続き（同じ形の馬は案Gの見込みより3着内-7pt）")
            # 15. 前走で逃げて6着以下（2026-12-05・表示のみ・analyze/highpace_front_test.py）: 案G上位5頭に限る。
            #     ハイペースで逃げて潰れた馬は人気より3着内+8.6pt（学習+7.5/テスト+9.8・n=47）・複勝回収111%＝理由のある負け。
            #     楽な流れで逃げて負けた馬は3着内19%・人気比-11.8pt・案G比-15.4pt（両期間マイナス・n=115）＝本当に弱っている
            if rank <= 5 and flat and (_pos(flat[0]) or 0) >= 6:
                lp = lead_pace(flat[0])
                if lp and lp[0] == "hp":
                    S.append(f"前走{_pos(flat[0])}着はハイペース（前半-後半3F {lp[1]}）で逃げたため（理由のある負け。"
                             "能力上位の同じ形は人気より3着内+9pt・複勝回収111%）")
                elif lp:
                    W.append(f"前走は楽な流れ（前半-後半3F {lp[1]}）で逃げて{_pos(flat[0])}着（能力上位の同じ形は3着内19%で、案Gの見込みを15pt下回る）")
        else:
            W.append("通算成績を取得できず（距離・コース・道悪の評価なし）")

        # 8. 調教コメントの実績
        td = (training_data or {}).get(e.horse_name)
        if td and getattr(td, "comment", ""):
            try:
                from training_form import comment_stats_as_of
                h, c = comment_stats_as_of(td.comment, race_date.strftime("%Y/%m/%d"))
                if c >= 30:
                    rate = h / c * 100
                    if rate >= 30:
                        S.append(f"調教「{td.comment}」（同コメントの複勝率{rate:.0f}%）")
                    elif rate <= 16:
                        W.append(f"調教「{td.comment}」（同コメントの複勝率{rate:.0f}%）")
            except Exception:
                pass

        # 10. 人気とのズレ
        pop = pops.get(e.horse_name)
        if pop:
            if rank <= 3 and pop >= rank + 4:
                S.append(f"{pop}番人気だが総合点は{rank}位（人気より高評価）")
            elif pop <= 3 and rank >= pop + 4:
                W.append(f"{pop}番人気だが総合点は{rank}位")

        # 11. 斤量
        if w is not None and wmax is not None and w == wmax and sum(1 for x in weights if x == wmax) == 1:
            others = statistics.median([x for x in weights if x is not None])
            if w - others >= 1:
                W.append(f"斤量{w:g}kgは単独で最も重い")

        out.append({"num": e.horse_number, "name": e.horse_name, "strengths": S, "weaknesses": W,
                    "style": running_style(recs, surface) if recs else ""})
    return out


def csv_section(notes: list[dict]) -> list[list]:
    rows = [[], ["■強み弱み", "馬番", "馬名", "強み", "弱み", "脚質"]]
    for x in notes:
        rows.append(["", x["num"], x["name"], " ／ ".join(x["strengths"]) or "—", " ／ ".join(x["weaknesses"]) or "—",
                     x.get("style", "")])
    return rows
