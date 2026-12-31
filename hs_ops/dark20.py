"""DARK20（穴馬特選・研究用の並行記録・2026-12-31〜）。正式な購入推奨ではない。

対象 = 重賞専用と同じ（G1・G2・G3 で予想時点の出走予定14頭以上・graded.is_target）。取消・除外とみなした馬は除いて順位を付け直す。
選び方（第20.5次で固定・順序を変えない）:
  第一候補（SPL 独自評価馬）: H7 1位を軸として除く → 残りを SPL 3着内確率の降順（同率は馬番の小さい方）→ 上位4頭 → その中で H7 6位以下 → pt3 が最も高い馬
  第二候補（SIM 独自評価馬）: H7 6位以下・SPL 3着内順位6位以下・SIM2 の V3・M5・M6 がすべて5位以内 → V3 順位が最上位の馬
  最終選出: 第一候補 → いなければ第二候補 → どちらもいなければ見送り。1レース最大1頭・複勝100円・人気やオッズで制限しない。
並行記録（予想時点で固定・上書きしない）:
  E = 第一候補の複勝100円 / F = 第二候補の複勝100円 / G = 最終選出の複勝100円
  H = 重賞専用の標準 B（三連複6点600円）＋ G（複勝100円）
既存の重賞専用 A〜D・H7・SPL・SIM の計算は変えない（HS・SIM2 の固定記録を読むだけ）。

  python3 hs_ops/dark20.py --date 2026-12-27            → results/{日付}/dark20/（dark20.json・dark20_tickets.csv・sha256.txt）
  python3 hs_ops/dark20.py --date D --out DIR --test    表示テスト（集計に入れない）"""
import argparse, hashlib, json, sys, traceback
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
if str(HERE) not in sys.path: sys.path.insert(0, str(HERE))
import graded as GR   # noqa: E402

LOGIC = "DARK20（第20.5次・研究用）"
METHODS = {"E": "E 第一候補（SPL独自）複勝", "F": "F 第二候補（SIM独自）複勝", "G": "G DARK20統合 複勝", "H": "H 重賞専用B 三連複6点＋DARK20複勝"}
PAST = ("過去の成績（2026年・重賞14頭以上93R・研究用の探索結果）: 統合 88R 的中34.1% 複勝ROI 143.1%"
        "（上位3件除外 108.6%・上位5件除外 92.2%・開催日ブートストラップ95%区間 94.8〜200.6%）。未使用のデータで確認中。")
NOTE_KIND = {"第一候補": "第一候補（SPL独自）: 52R 的中42.3% ROI 143.1%（上位3件除外 103.5%）",
             "第二候補": "第二候補（SIM独自）: 71R 的中19.7% ROI 117.9%（上位3件除外 73.9%・高配当頼み）"}


def _rerank(hs, key, desc=False):
    """hs の中で key の順に1から付け直す（同率は馬番の小さい方）。key が無い馬は None"""
    ok = [h for h in hs if h.get(key) is not None]
    ok.sort(key=lambda h: ((-h[key]) if desc else h[key], h["馬番"]))
    out = {h["馬番"]: i + 1 for i, h in enumerate(ok)}
    return {h["馬番"]: out.get(h["馬番"]) for h in hs}


def pick(horses, scratched=()):
    """horses = [dict(馬番, H7順位, SPL3着内率, V3順位, M5順位, M6順位)]（SIM2 の値は無ければ None）
    → dict(軸, 第一候補, 第二候補, 選出, 区分, 第一候補の母集団, 順位{馬番: {H7, SPL, V3, M5, M6}}, SIM2あり)"""
    hs = [h for h in horses if h["馬番"] not in set(scratched)]
    rk = {k: _rerank(hs, src, desc) for k, src, desc in (("H7", "H7順位", False), ("SPL", "SPL3着内率", True),
                                                          ("V3", "V3順位", False), ("M5", "M5順位", False), ("M6", "M6順位", False))}
    axis = min(hs, key=lambda h: (rk["H7"][h["馬番"]], h["馬番"]))["馬番"]
    rest = sorted((h for h in hs if h["馬番"] != axis), key=lambda h: (-h["SPL3着内率"], h["馬番"]))[:4]   # 1→2→3
    c1 = [h["馬番"] for h in rest if rk["H7"][h["馬番"]] >= 6]                                             # 4（rest は pt3 順）
    first = c1[0] if c1 else None
    sim_ok = all(rk[k][h["馬番"]] is not None for h in hs for k in ("V3", "M5", "M6"))
    second = None
    if sim_ok:
        c2 = [h["馬番"] for h in hs if rk["H7"][h["馬番"]] >= 6 and rk["SPL"][h["馬番"]] >= 6 and all(rk[k][h["馬番"]] <= 5 for k in ("V3", "M5", "M6"))]
        if c2: second = min(c2, key=lambda n: (rk["V3"][n], n))
    final = first if first is not None else second
    kind = "第一候補" if first is not None else ("第二候補" if second is not None else "見送り")
    return dict(軸=axis, 第一候補=first, 第二候補=second, 選出=final, 区分=kind, 第一候補の母集団=[h["馬番"] for h in rest], SIM2あり=sim_ok,
                順位={n: {k: rk[k][n] for k in rk} for n in (h["馬番"] for h in hs)})


def place_odds(rid, asof):
    """記録時刻までの当日最新の発売中オッズから複勝の (下限, 上限) {馬番: (lo, hi)}・取得時刻"""
    best = None
    for f in sorted((BASE / "cache" / "odds_snapshots" / rid).glob(f"{asof:%Y%m%d}_*.json")):
        try: js = json.loads(f.read_text())
        except Exception: continue
        if js.get("status") != "middle": continue
        if datetime.strptime(js["fetched_at"], "%Y-%m-%d %H:%M:%S") > asof: continue
        best = js
    if not best: return {}, ""
    out = {}
    for k, v in ((best.get("odds") or {}).get("2") or {}).items():
        try: lo = float(v[0]); hi = float(v[1]) if v[1] else lo
        except (ValueError, TypeError, IndexError): continue
        out[int(k[:2])] = (lo, hi)
    return out, best["fetched_at"]


def _rank_desc(vals):
    """{馬番: 値} → {馬番: 降順の順位}（同率は馬番の小さい方）"""
    o = sorted(vals, key=lambda n: (-vals[n], n)); return {n: i + 1 for i, n in enumerate(o)}


def reasons(n, kind, P, h, s1h, inp):
    """表示用の根拠（ルールの文・採点には使わない）。プラス材料・注意材料"""
    rk = P["順位"][n]; plus, minus = [], []
    plus.append(f"SPL 3着内率 {h['SPL3着内率'] * 100:.1f}%（SPL {rk['SPL']}位）に対し H7 は {rk['H7']}位＝SPL のほうが高く見ている" if kind == "第一候補"
                else f"SIM2 の V3 {rk['V3']}位・M5 {rk['M5']}位・M6 {rk['M6']}位（展開モデルがそろって上位）")
    if inp:
        ms = "・".join(f"{k} {v}位" for k, v in inp.items() if v is not None)
        if ms: plus.append(f"SPL の入力モデルの順位: {ms}")
    if kind == "第一候補" and P["SIM2あり"] and all(rk[k] <= 5 for k in ("V3", "M5", "M6")): plus.append("SIM2（V3・M5・M6）でも5位以内")
    if s1h and s1h.get("Q2") == "○": minus.append("予想4角・上がりとも上位（Q2）。研究では Q2 で絞ると成績が落ちた（参考）")
    elif s1h and s1h.get("予想上がり順位") is not None and s1h["予想上がり順位"] <= -(-len(P["順位"]) // 4):
        minus.append(f"予想上がり {s1h['予想上がり順位']}位（上位）。研究では予想上がり上位の選出馬は3着内19%（それ以外44%）で、上積みは確認できない（参考）")
    if kind == "第二候補": minus.append("第二候補は第一候補より成績が弱く、高配当の数件に頼っている")
    minus.append("143.1% は93Rの探索的な結果。未使用のデータでの確認前")
    return plus, minus


def build_race(r, s2r, s1r, od, inp_rank):
    """1レース分の固定記録（対象外のレースは None）"""
    if not GR.is_target(r): return None
    ex = GR.scratched(r)
    s2 = {h["馬番"]: h for h in (s2r or {}).get("horses", [])} if s2r and s2r.get("状態", "ok") == "ok" else {}
    s1 = {h["馬番"]: h for h in (s1r or {}).get("horses", [])} if s1r and s1r.get("状態", "ok") == "ok" else {}
    hs = [dict(馬番=h["馬番"], H7順位=h["H7順位"], SPL3着内率=h["SPL3着内率"], **{k: (s2.get(h["馬番"]) or {}).get(k) for k in ("V3順位", "M5順位", "M6順位")})
          for h in r["horses"]]
    P = pick(hs, ex); nm = {h["馬番"]: h for h in r["horses"]}
    trio = GR.select(r); b_set = {trio["軸"], *trio["SPL相手"]}
    def info(n, kind):
        if n is None: return None
        h = nm[n]; s1h = s1.get(n); rk = P["順位"][n]; lo_hi = od.get(n)
        plus, minus = reasons(n, kind, P, h, s1h, inp_rank.get(n, {}))
        return dict(馬番=n, 馬名=h.get("馬名"), 区分=kind, H7順位=rk["H7"], SPL3着内順位=rk["SPL"], SPL3着内率=round(h["SPL3着内率"], 4),
                    SPL勝率=round(h["SPL勝率"], 4), V3順位=rk["V3"], M5順位=rk["M5"], M6順位=rk["M6"],
                    予想4角=(s1h or {}).get("予想4角"), 予想上がり順位=(s1h or {}).get("予想上がり順位"), Q2=(s1h or {}).get("Q2"),
                    人気=h.get("単勝人気"), 単勝オッズ=h.get("単勝オッズ"), 複勝オッズ=list(lo_hi) if lo_hi else None,
                    三連複Bに含まれる=n in b_set, 入力モデルの順位=inp_rank.get(n, {}), プラス材料=plus, 注意材料=minus)
    sel = P["選出"]; kind = P["区分"]
    other = P["第二候補"] if kind == "第一候補" else None
    why = ("" if sel is not None else
           ("該当なし（第一候補なし・第二候補なし）" if P["SIM2あり"] else "第一候補なし・SIM2 の記録が無いため第二候補は判定不能（入力不足）"))
    return dict(race_id=r["race_id"], 場=r["場"], R=r["R"], レース名=r["レース名"], 発走=r["発走"], 発走後=bool(r.get("発走後")),
                出走予定頭数=GR.n_runners(r), 取消除外とみなした馬=ex, 軸=P["軸"], 第一候補の母集団=P["第一候補の母集団"], SIM2あり=P["SIM2あり"],
                区分=kind, 選出=info(sel, kind), 次点=info(other, "第二候補"), 見送り理由=why,
                第一候補=P["第一候補"], 第二候補=P["第二候補"], 三連複B=[GR.key(c) for c in GR.trio(trio["軸"], trio["SPL相手"])])


def tickets(d, x):
    rows = []
    def add(m, kind, combo, amt): rows.append(dict(日付=d, race_id=x["race_id"], 発走=x["発走"], 発走後=x["発走後"], 方式=m, 券種=kind, 組=combo, 金額=amt))
    if x["第一候補"] is not None: add("E", "複勝", str(x["第一候補"]), 100)
    if x["第二候補"] is not None: add("F", "複勝", str(x["第二候補"]), 100)
    if x["選出"]: add("G", "複勝", str(x["選出"]["馬番"]), 100)
    for c in x["三連複B"]: add("H", "3連複", c, 100)
    if x["選出"]: add("H", "複勝", str(x["選出"]["馬番"]), 100)
    return rows


def input_ranks(hd):
    """HS の horses.csv から SPL の入力モデル（G2-B・P1・T3）の順位（表示用）"""
    import pandas as pd
    f = hd / "horses.csv"
    if not f.exists(): return {}
    H = pd.read_csv(f, dtype={"rid": str}); out = {}
    for rid, g in H.groupby("rid"):
        rr = {lab: _rank_desc(dict(zip(g.num, g[col]))) for lab, col in (("G2-B", "s:G2-B"), ("人気予測P1", "s:P1"), ("T3", "s:T3")) if col in g}
        out[rid] = {int(n): {lab: rr[lab].get(n) for lab in rr} for n in g.num}
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date", required=True); ap.add_argument("--out"); ap.add_argument("--test", action="store_true"); a = ap.parse_args()
    d = a.date; hd = BASE / "results" / d / "hs"
    out = Path(a.out) if a.out else BASE / "results" / d / "dark20"
    if (out / "dark20.json").exists(): print(f"{d}: DARK20 の記録が既にあるため上書きしない（{out}）"); return 0
    J = json.loads((hd / "races.json").read_text(encoding="utf-8"))
    tgt = [r for r in J["races"] if GR.is_target(r)]
    if not tgt: print(f"{d}: DARK20 の対象（重賞14頭以上）なし"); return 0
    def load(sub):
        f = BASE / "results" / d / sub / "races.json"
        return {r["race_id"]: r for r in json.loads(f.read_text(encoding="utf-8"))["races"]} if f.exists() else {}
    S2, S1 = load("sim2"), load("sim1"); IR = input_ranks(hd)
    asof = datetime.strptime(J["meta"]["記録時刻"], "%Y-%m-%d %H:%M")
    races, rows = [], []
    for r in tgt:
        od, t = place_odds(r["race_id"], asof)
        x = build_race(r, S2.get(r["race_id"]), S1.get(r["race_id"]), od, IR.get(r["race_id"], {})); x["複勝オッズ取得時刻"] = t
        races.append(x); rows += tickets(d, x)
    import pandas as pd
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(日付=d, 論理=LOGIC, HSの記録時刻=J["meta"]["記録時刻"], 作成時刻=f"{datetime.now():%Y-%m-%d %H:%M:%S}",
                テスト=bool(a.test or J["meta"].get("テスト")), SIM2あり=bool(S2), SIM1あり=bool(S1), 過去の成績=PAST, 区分の成績=NOTE_KIND,
                注="研究用の表示と並行記録。正式な購入推奨ではない（自動購入しない）。HS・SIM2 の固定記録だけを読み、結果・払戻は読まない。")
    (out / "dark20.json").write_text(json.dumps(dict(meta=meta, races=races), ensure_ascii=False, indent=1), encoding="utf-8")
    pd.DataFrame(rows).to_csv(out / "dark20_tickets.csv", index=False, encoding="utf-8-sig")
    with open(out / "sha256.txt", "w") as f:
        for fn in ("dark20.json", "dark20_tickets.csv"): f.write(f"{hashlib.sha256((out / fn).read_bytes()).hexdigest()}  {fn}\n")
    for x in races:
        s = x["選出"]
        print(f"{x['場']}{x['R']}R {x['レース名']}: {x['区分']}" + (f" {s['馬番']}番 {s['馬名']}（H7 {s['H7順位']}位・SPL {s['SPL3着内順位']}位）" if s else f"（{x['見送り理由']}）"))
    print(f"固定 → {out}  {len(races)}R")
    return 0


if __name__ == "__main__":
    try: sys.exit(main())
    except Exception:
        traceback.print_exc(); print("⚠ DARK20 の記録に失敗（HS・SIM・重賞専用の記録には影響なし）"); sys.exit(0)
