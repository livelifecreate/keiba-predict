"""HS 運用レイヤー: 予想を作って固定する（本番の案G の処理・係数・記録は変えない独立した層）。

  python3 hs_ops/hs_predict.py --date 2026-12-20                      本番の予想（10時の自動実行）のあとに実行 → results/{日付}/hs/
  python3 hs_ops/hs_predict.py --date 2026-12-19 --test --asof "2026-12-19 10:30"   表示テスト（正式な記録にしない）

メイン予想:
  最終順位・軸・相手 = H7 ／ 勝率・連対率・3着内率 = SPL ／ 市場人気予測 = P1 ／ 比較記録 = G0（本番の案G）／ 条件変更 = 注意コメントのみ。
  H7 と SPL の点は平均しない。H7 の順位をそのまま使い、SPL は確率の表示とレースの選別だけに使う。
方式（各100円・三連複。購入指示は HS-A か HS-B のどちらか一方で、合算しない）:
  HS-A（的中率重視）: 購入条件（2勝クラス以上・予想時点の頭数10〜13頭・重賞以外）かつ H7 の軸 = SPL 勝率1位 → H7 1位軸・2〜5位相手の6点
  HS-B（回収率重視）: HS-A のレースで、H7 の6点から P1 の6点（P1 1位軸・2〜5位）と共通の組を除いた残り（第10.5次 F3 と同じ）。0点なら見送り。
  比較記録: G0（本番CSVの三連複・1番人気の入替を含む）、H7通常（購入条件の全レース）、SPL通常（SPL 3着内率の順・第11.5次の定義）。
固定のルール: 同じ日付の記録があれば上書きしない。記録時刻を過ぎて発走したレースは「発走後」として対象外。結果・払戻は読まない。
注意コメント・ブリンカーは表示だけ（点・順位・買い目・購入対象は変えない）。"""
import argparse, hashlib, json, re, sys, time, traceback
from datetime import date, datetime
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(HERE), str(BASE)]
import hs_core as HC   # noqa: E402
import graded as GR    # noqa: E402  重賞専用・検証運用（2026-12-31〜・HS-A/HS-B の計算には関与しない）

CLS = {2: "2勝クラス", 3: "3勝クラス", 4: "OP", 5: "重賞"}
MAIN_ATT = ["初ダート", "初芝", "ブリンカー着用開始", "ブリンカー着用", "ブリンカーを外す", "去勢後初戦", "転厩初戦", "距離延長400m以上", "距離短縮400m以上",
            "重賞好走実績", "長期休養明け", "芝ダ替わり", "地方・海外から", "久しぶりのダート", "久しぶりの芝", "初重・不良"]
BLINK = BASE / "data" / "blinker_log.csv"


# ------------------------------------------------------------------ 注意コメント・ブリンカー（表示だけ）
def blinker_fetch(d, rids):
    """JRA の出馬表（発走前のみ公開）からブリンカー着用を読む → {rid: {馬番: (着用, 馬ID)}}。取れなかったレースは入れない"""
    from jra_scraper import build_jra_url, fetch_html
    out = {}
    for rid in rids:
        try:
            s = fetch_html(build_jra_url(rid, date.fromisoformat(d))); r = {}
            for td in s.select("td.num"):
                m = re.match(r"\d+", td.get_text(strip=True))
                if not m: continue
                tr = td.find_parent("tr"); a = tr.select_one("td.horse a[href*=pw01dud]") if tr else None
                hid = re.search(r"pw01dud\d{2}(\d{10})", a["href"]).group(1) if a else ""
                r[int(m.group())] = (bool(td.select_one("img[alt=ブリンカー着用]")), hid)
            if r: out[rid] = r
        except Exception: pass
        time.sleep(1.0)
    return out


def blinker_log(d, X, bl, test):
    """記録（data/blinker_log.csv に追記）と、前回の記録との比較 → {(rid, 馬番): (項目, 表示)}"""
    old = pd.read_csv(BLINK, dtype={"race_id": str, "馬ID": str}) if BLINK.exists() else pd.DataFrame(columns=["日付", "race_id", "馬番", "馬名", "馬ID", "ブリンカー"])
    new, notes = [], {}
    for _, h in X.iterrows():
        v = bl.get(h.rid, {}).get(int(h.num))
        if v is None: continue
        on = v[0]; hid = str(h.hid)
        prev = old[(old.馬ID == hid) & (old.日付 < d)].sort_values("日付")
        if len(prev):
            p = prev.iloc[-1]; pon = bool(p.ブリンカー)
            if on and not pon: notes[(h.rid, int(h.num))] = ("ブリンカー着用開始", f"ブリンカー着用（記録上の前回 {p.日付} は着用なし）")
            elif pon and not on: notes[(h.rid, int(h.num))] = ("ブリンカーを外す", f"ブリンカーを外す（記録上の前回 {p.日付} は着用）")
            elif on: notes[(h.rid, int(h.num))] = ("ブリンカー着用", f"ブリンカー着用（前回 {p.日付} も着用）")
        elif on:
            notes[(h.rid, int(h.num))] = ("ブリンカー着用", "ブリンカー着用（それ以前の着用歴は記録開始前のため不明）")
        new.append(dict(日付=d, race_id=h.rid, 馬番=int(h.num), 馬名=h.horse, 馬ID=hid, ブリンカー=int(on)))
    if new and not test:
        N = pd.DataFrame(new); A = pd.concat([old, N]).drop_duplicates(["日付", "race_id", "馬番"], keep="last")
        A.to_csv(BLINK, index=False, encoding="utf-8-sig")
    return notes


def attention(d, X, out_dir, bnotes):
    """attention116 の判定（全項目）→ 主表示（重要な変化）と詳細に分ける"""
    import attention116 as AT
    ep = out_dir / "entries.json"
    E = json.loads(ep.read_text()) if ep.exists() else AT.fetch_entries(sorted(X.rid.unique()), ep)
    R = pd.read_pickle(HC.NG / "v6" / "ckpt" / "runs.pkl")   # 自作のチェックポイント
    R = R[pd.to_datetime(R.dt) < pd.Timestamp(d)].sort_values("dt")
    lc = {h: r for h, r in R.drop_duplicates("hid", keep="last").set_index("hid")[["dt", "sex", "trainer"]].iterrows()}
    cand = set(zip(X.rid, X.num.astype(int))); rows = []
    for rid, info in E.items():
        if "error" in info: continue
        for h in info["horses"]:
            if (rid, h["num"]) not in cand: continue
            det, src = AT.detect(h, info, date.fromisoformat(d), lc)
            for p, k, txt, why in det: rows.append(dict(rid=rid, 馬番=h["num"], 項目=k, 表示=txt, 判定の元=src))
    for (rid, n), (k, txt) in bnotes.items(): rows.append(dict(rid=rid, 馬番=n, 項目=k, 表示=txt, 判定の元="JRA出馬表"))
    A = pd.DataFrame(rows, columns=["rid", "馬番", "項目", "表示", "判定の元"])
    A["主"] = A.項目.isin(MAIN_ATT); A["_o"] = A.項目.map({k: i for i, k in enumerate(MAIN_ATT)}).fillna(99)
    return A.sort_values(["rid", "馬番", "_o"]).drop(columns="_o"), set(E) - {k for k, v in E.items() if "error" in v}


# ------------------------------------------------------------------ 1レース分
def race_dict(d, rid, g, T, nums, csv_path, od, A, asof, test):
    import shadow_v105 as SV
    g = g.sort_values("num")
    n = len(g); cls = int(g.cls.iloc[0]); st = str(g.st.iloc[0] or "")
    late = bool(st) and asof > datetime.strptime(f"{d} {st}", "%Y-%m-%d %H:%M")
    B = 10 <= n <= 13 and 2 <= cls < 5
    oh = HC.order(g, "ax:H7", "pt:H7"); op = HC.order(g, "s:P1", "s:P1"); osp = HC.order(g, "pt3:SPL", "pt3:SPL")
    spl1 = int(g.sort_values(["p1:SPL", "num"], ascending=[False, True]).num.iloc[0])
    agree = oh[0] == spl1
    h7 = HC.trio6(oh); p1 = set(HC.trio6(op)); uniq = [c for c in h7 if c not in p1]
    prod = SV.prod_trio(csv_path)
    hsA = B and agree and not late; hsB = hsA and len(uniq) > 0
    why_A = ("発走後のため対象外" if late else "購入条件外（" + ("重賞" if cls >= 5 else f"予想時点{n}頭") + "）" if not B else
             f"H7の軸 {oh[0]}番 と SPL勝率1位 {spl1}番 が不一致（見送り候補）" if not agree else "")
    why_B = why_A or ("H7とP1の6点が完全一致（独自買い目0点）" if not uniq else "")
    tri = od["三連複"]; rk = {h: i + 1 for i, h in enumerate(oh)}

    def summ(combos, inv_n):
        if not combos: return None
        os_ = [tri.get(c) for c in combos]; inv = inv_n * 100
        pr = [HC.p_trio(T, nums, c) for c in combos]; known = [o for o in os_ if o]
        ev = (sum(p * o * 100 for p, o in zip(pr, os_) if o) / inv) if len(known) == len(os_) else None
        return dict(点数=len(combos), 投資=inv, 最低払戻=min(known) * 100 if known else None, 最高払戻=max(known) * 100 if known else None,
                    最低ROI=min(known) * 100 / inv if known else None, 最高ROI=max(known) * 100 / inv if known else None,
                    推定的中率=sum(pr), 推定期待ROI=ev, トリガミ点数=sum(1 for o in known if o * 100 < inv), オッズ取得時刻=od["取得時刻"])
    tix = []
    for c in h7:
        o = tri.get(c)
        tix.append(dict(組=HC.key3(c), H7順位="-".join(str(rk[h]) for h in sorted(c, key=rk.get)), オッズ=o, 払戻100円=o * 100 if o else None,
                        HS_A=hsA, HS_B=hsB and c not in p1, P1共通=c in p1, SPL的中確率=HC.p_trio(T, nums, c),
                        トリガミ_HS_A=(o * 100 < 600) if o else None, トリガミ_HS_B=(o * 100 < len(uniq) * 100) if (o and c not in p1) else None))
    ax = g[g.num == oh[0]].iloc[0]; p6 = sum(HC.p_trio(T, nums, c) for c in h7)
    horses = []
    for pos, h in enumerate(oh, 1):
        r = g[g.num == h].iloc[0]; a = A[(A.rid == rid) & (A.馬番 == h)]
        horses.append(dict(H7順位=pos, 馬番=h, 馬名=r.horse, 能力指数v3=_num(r.能力指数), H7軸点=float(r["ax:H7"]), H7相手点=float(r["pt:H7"]),
                           SPL勝率=float(r["p1:SPL"]), SPL連対率=float(r["pt2:SPL"]), SPL3着内率=float(r["pt3:SPL"]), P1順位=int(r.P1順位),
                           G0順位=int(r.G0順位), 単勝人気=_int(r.朝人気), 単勝オッズ=_num(r.朝オッズ), 調教=str(r.調教コメント or ""),
                           注目="／".join(a[a.主].表示), 注目詳細="／".join(a[~a.主].表示)))
    umaren = [(oh[0], x) for x in oh[1:5]]
    return dict(
        race_id=rid, 場=g.venue.iloc[0], R=int(rid[10:12]), レース名=g.race.iloc[0], 発走=st, 芝ダ=g.surf.iloc[0], 距離=int(g.dist.iloc[0]),
        クラス=CLS.get(cls, str(cls)), 重賞=cls >= 5, 予想時点頭数=n, 購入条件=B, 発走後=late,
        H7軸=oh[0], SPL勝率1位=spl1, 一致=agree, HS_A=hsA, HS_A理由=why_A, HS_B=hsB, HS_B理由=why_B,
        H7順=oh, P1順=op, SPL順=osp, 軸勝率=float(ax["p1:SPL"]), 軸連対率=float(ax["pt2:SPL"]), 軸3着内率=float(ax["pt3:SPL"]),
        相手捕捉率=p6 / float(ax["pt3:SPL"]), 六点推定的中率=p6,
        買い目=tix, 集計_HS_A=summ(h7, 6), 集計_HS_B=summ(uniq, len(uniq)), オッズ取得時刻=od["取得時刻"],
        参考=dict(馬連4点=[dict(組=f"{min(a, b)}-{max(a, b)}", オッズ=od["馬連"].get(frozenset((a, b)))) for a, b in umaren],
                 馬単4点=[f"{a}→{b}" for a, b in umaren], P1の6点=[HC.key3(c) for c in HC.trio6(op)], G0の6点=[HC.key3(c) for c in prod]),
        horses=horses,
        記録=dict(G0=[HC.key3(c) for c in prod], H7通常=[HC.key3(c) for c in h7], SPL通常=[HC.key3(c) for c in HC.trio6(osp)],
                 HS_A=[HC.key3(c) for c in h7] if hsA else [], HS_B=[HC.key3(c) for c in uniq] if hsB else []),
    )


def _num(v):
    try: v = float(v); return None if np.isnan(v) else v
    except Exception: return None


def _int(v):
    v = _num(v); return None if v is None else int(v)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date", required=True); ap.add_argument("--asof", default=None)
    ap.add_argument("--test", action="store_true", help="表示テスト（記録の集計に入れない・ブリンカー記録に追記しない）")
    ap.add_argument("--out", default=None, help="出力先（動作確認用。既定は results/{日付}/hs）")
    a = ap.parse_args(); d = a.date
    asof = datetime.strptime(a.asof, "%Y-%m-%d %H:%M") if a.asof else datetime.now()
    out = Path(a.out) if a.out else BASE / "results" / d / "hs"
    if (out / "races.json").exists(): print(f"作成済みのため上書きしない: {out}"); return 0
    out.mkdir(parents=True, exist_ok=True); log = []
    X, tens, csvs, odds = HC.compute(d, asof, log)
    bl = {} if a.test else blinker_fetch(d, sorted(X.rid.unique()))   # JRA の出馬表は発走前だけ公開（テストでは取りに行かない）
    log.append(f"ブリンカー: JRA出馬表から {len(bl)}/{X.rid.nunique()}R 取得" + ("（発走後は取得できない）" if len(bl) < X.rid.nunique() else ""))
    A, got = attention(d, X, out, blinker_log(d, X, bl, a.test))
    races = []
    for rid, g in X.groupby("rid", sort=False):
        T, nums = tens[rid]
        r = race_dict(d, rid, g, T, nums, csvs[rid], odds[rid], A, asof, a.test)
        if GR.is_target(r): r["重賞専用"] = GR.build(r, odds[rid])   # 表示と並行記録だけ。HS-A/HS-B・tickets.csv は変えない
        races.append(r)
    races.sort(key=lambda r: (r["発走"], r["race_id"]))
    meta = dict(日付=d, 記録時刻=f"{asof:%Y-%m-%d %H:%M}", 作成時刻=f"{datetime.now():%Y-%m-%d %H:%M:%S}", テスト=a.test, モデル版=HC.VERSION, 記録=log,
                注=("表示テスト: レース後に、予想時点（記録時刻）までのデータだけで作成。正式な記録ではない。" if a.test else ""))
    (out / "races.json").write_text(json.dumps(dict(meta=meta, races=races), ensure_ascii=False, indent=1, default=_js), encoding="utf-8")
    H = X[["rid", "num", "horse", "hid", "s:G0", "s:G2-B", "s:P1", "s:P3n", "s:T3", "s:W3", "ax:H7", "pt:H7", "p1:SPL", "pt2:SPL", "pt3:SPL",
           "G0順位", "P1順位", "朝オッズ", "朝人気"]]
    H.to_csv(out / "horses.csv", index=False, encoding="utf-8-sig")
    try:    # SIM1（別プログラム sim1_predict.py）が読む入力。H7・SPL の予想には使わない
        keep = [c for c in ("rid", "dt", "st", "venue", "surf", "dist", "cls", "race", "cond", "track", "num", "frame", "horse", "hid", "jockey",
                            "sex", "age", "carried", "ax:H7", "pt:H7", "p1:SPL", "pt2:SPL", "pt3:SPL", "朝オッズ", "朝人気", "G0順位", "P1順位") if c in X]
        X[keep].to_csv(out / "sim1_input.csv", index=False, encoding="utf-8-sig")
    except Exception as e:
        print(f"  SIM1 用の入力を保存できず（H7・SPL には影響なし）: {e}")
    rec = []
    for r in races:
        for m, cs in r["記録"].items():
            tgt = (r["購入条件"] and not r["発走後"]) if m in ("G0", "H7通常", "SPL通常") else r[m]
            why = "" if tgt else (r["HS_A理由"] if m == "HS_A" else r["HS_B理由"] if m == "HS_B" else ("発走後" if r["発走後"] else "購入条件外"))
            rec.append(dict(日付=d, race_id=r["race_id"], 発走=r["発走"], 方式=m, 対象=tgt, 見送り理由=why, 点数=len(cs) if tgt else 0, 買い目=";".join(cs) if tgt else ""))
    pd.DataFrame(rec).to_csv(out / "tickets.csv", index=False, encoding="utf-8-sig")
    A.to_csv(out / "attention.csv", index=False, encoding="utf-8-sig")
    fixed = ["races.json", "horses.csv", "tickets.csv"]
    gt = [x for r in races for x in GR.ticket_rows(d, r)]
    if gt:   # 重賞専用（14頭以上）の A・B・C・D を予想時点で固定（研究用の並行記録）
        pd.DataFrame(gt).to_csv(out / "graded_tickets.csv", index=False, encoding="utf-8-sig"); fixed.append("graded_tickets.csv")
    try:    # SPL の着順確率 T[1着,2着,3着]（消去後の残存確率の表示用・2026-12-27〜）。H7・SPL の予想値は変えない
        np.savez_compressed(out / "spl_tensor.npz", **{f"T_{rid}": tens[rid][0] for rid in tens}, **{f"nums_{rid}": tens[rid][1] for rid in tens})
        fixed.append("spl_tensor.npz")
    except Exception as e:
        print(f"  着順確率の保存に失敗（H7・SPL には影響なし）: {e}")
    with open(out / "sha256.txt", "w") as f:
        for fn in fixed: f.write(f"{hashlib.sha256((out / fn).read_bytes()).hexdigest()}  {fn}\n")
    print("\n".join(log))
    print(f"固定 → {out}  {len(races)}R・HS-A {sum(r['HS_A'] for r in races)}R・HS-B {sum(r['HS_B'] for r in races)}R・重賞専用 {sum('重賞専用' in r for r in races)}R")
    return 0


def _js(o):
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating,)): return None if np.isnan(o) else float(o)
    if isinstance(o, (np.bool_,)): return bool(o)
    if isinstance(o, frozenset): return sorted(o)
    return str(o)


if __name__ == "__main__":
    try: sys.exit(main())
    except Exception:
        traceback.print_exc(); print("⚠ HS の予想作成に失敗（本番の案G の予想には影響なし）"); sys.exit(0)
