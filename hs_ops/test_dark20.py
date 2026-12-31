"""DARK20（研究用の並行記録）の確認（2026-12-31）。外部アクセスなし。  python3 hs_ops/test_dark20.py

1. 研究データ（第20.5次 core205.pick）と選出が一致: 2026年 重賞14頭以上93R・2026年の全レース
2. 抽出の順序（H7 6位以下に絞る前に SPL 上位4頭を取る）・同率・取消除外・SIM2 なし（人工データ）
3. 12/26・12/27 の固定記録から表示テスト版を作り、E〜H の買い目と採点が動く・上書きしない・固定後の改変を検出
4. 既存の重賞専用 A〜D の選び方と三連複 B が同じ（graded.py を使っている）"""
import json, sys, tempfile, shutil
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent; BASE = HERE.parent
sys.path[:0] = [str(HERE), str(BASE / "research" / "next_gen" / "v205")]
import dark20 as DK, graded as GR   # noqa: E402

OK = []
def check(name, cond, info=""):
    OK.append(bool(cond)); print(("合格 " if cond else "不合格 ") + name + (f"  {info}" if info else ""))


def H(n, h7, pt3, v=None, m5=None, m6=None): return dict(馬番=n, H7順位=h7, SPL3着内率=pt3, V3順位=v, M5順位=m5, M6順位=m6)


def main():
    # 1
    try:
        import core205 as C
        X = C.load(); S = C.scope93(X); R = pd.read_pickle(C.CK / "R93.pkl").set_index("rid")
        f = lambda v: None if v is None or v != v else int(v)
        def same(r, g):
            P = DK.pick([H(int(x.num), int(x.h7r), float(x.pt3), int(x.V3r), int(x.M5r), int(x.M6r)) for x in r.itertuples()])
            return (P["第一候補"], P["第二候補"], P["選出"]) == (f(g["first"]), f(g["second"]), f(g["final"]))
        bad = sum(not same(r, R.loc[rid]) for rid, r in S.groupby("rid"))
        check("研究の93Rと選出が一致", bad == 0, f"不一致 {bad}/93")
        K = pd.read_pickle(C.CK / "picks_all.pkl").set_index("rid"); T = X[(X.dt >= "2026-01-01")]
        bad = n = 0
        for rid, r in T.groupby("rid"):
            if r.V3r.isna().any(): continue
            n += 1; bad += not same(r, K.loc[rid])
        check("2026年の全レースで研究と一致", bad == 0, f"不一致 {bad}/{n}")
    except FileNotFoundError as ex:
        print("（研究データが無いため1は省略）", ex)
    # 2 人工データ
    hs = [H(1, 1, .60, 6, 6, 6), H(2, 2, .50, 7, 7, 7), H(3, 3, .45, 8, 8, 8), H(4, 7, .40, 9, 9, 9), H(5, 4, .30, 10, 10, 10),
          H(6, 6, .35, 11, 11, 11), H(7, 5, .10, 12, 12, 12), H(8, 8, .05, 1, 1, 1), H(9, 9, .04, 2, 2, 2), H(10, 10, .03, 3, 3, 3),
          H(11, 11, .02, 4, 4, 4), H(12, 12, .01, 5, 5, 5), H(13, 13, .009, 13, 13, 13), H(14, 14, .008, 14, 14, 14)]
    P = DK.pick(hs)
    check("第一候補 = 軸を除く pt3 上位4頭(2,3,4,6)のうち H7 6位以下の最上位 → 4番", P["軸"] == 1 and P["第一候補の母集団"] == [2, 3, 4, 6] and P["第一候補"] == 4, P)
    check("第二候補 = H7 6位以下・SPL 6位以下・V3/M5/M6 5位以内の V3 最上位 → 8番", P["第二候補"] == 8 and P["選出"] == 4 and P["区分"] == "第一候補")
    hs2 = [dict(h, SPL3着内率=(.33 if h["馬番"] == 6 else h["SPL3着内率"])) for h in hs]
    hs2 = [dict(h, SPL3着内率=.01) if h["馬番"] == 4 else h for h in hs2]
    P = DK.pick(hs2)
    check("SPL 5位の馬が H7 6位以下（6番）なら選ぶ・H7 で先に絞らない", P["第一候補の母集団"] == [2, 3, 6, 5] and P["第一候補"] == 6, P["第一候補の母集団"])
    hs3 = [dict(h, SPL3着内率=.40) if h["馬番"] in (4, 6) else h for h in hs]
    check("pt3 の同率は馬番の小さい方", DK.pick(hs3)["第一候補"] == 4)
    P = DK.pick(hs, scratched=[1])
    check("取消除外は除いて順位を付け直す（軸は2番になる）", P["軸"] == 2 and 1 not in P["順位"], P["軸"])
    hs4 = [dict(h, V3順位=None, M5順位=None, M6順位=None) for h in hs]
    hs4 = [dict(h, SPL3着内率=.01) if h["馬番"] in (4, 6) else h for h in hs4]
    P = DK.pick(hs4)
    check("SIM2 が無いとき第二候補は判定しない（入力不足）", P["SIM2あり"] is False and P["第二候補"] is None and P["区分"] == "見送り")
    # 3 固定記録から表示テスト
    tmp = Path(tempfile.mkdtemp())
    try:
        import subprocess, graded_score  # noqa: F401
        import dark20_score as DS
        for d, rid, k in (("2026-12-27", "202606050811", "第二候補"), ("2026-12-26", "202609050711", "第一候補")):
            o = tmp / d
            subprocess.run([sys.executable, str(HERE / "dark20.py"), "--date", d, "--out", str(o), "--test"], check=True, capture_output=True)
            J = json.loads((o / "dark20.json").read_text(encoding="utf-8")); x = next(y for y in J["races"] if y["race_id"] == rid)
            T = pd.read_csv(o / "dark20_tickets.csv", dtype={"race_id": str, "組": str}); t = T[T.race_id == rid]
            r = next(y for y in json.loads((BASE / "results" / d / "hs" / "races.json").read_text(encoding="utf-8"))["races"] if y["race_id"] == rid)
            b = {GR.key(c) for c in GR.tickets(r)["B"] for c in [c[1]]}
            check(f"{d}: 区分 {k}・G は1点100円・H は三連複 B 6点＋複勝1点", x["区分"] == k and (t.方式 == "G").sum() == 1 and set(t[(t.方式 == "H") & (t.券種 == "3連複")].組) == b
                  and (t[t.方式 == "H"].金額.sum() == 700))
            check(f"{d}: テストの印が付く", J["meta"]["テスト"] is True)
            r2 = subprocess.run([sys.executable, str(HERE / "dark20.py"), "--date", d, "--out", str(o)], capture_output=True, text=True)
            check(f"{d}: 同じ場所に作り直さない（上書きしない）", "上書きしない" in r2.stdout)
            DS.score(d, o); S = pd.read_csv(o / "dark20_score.csv", dtype={"race_id": str})
            check(f"{d}: E〜H を採点できる", set(S.方式) == set("EFGH"), S[S.購入][["方式", "投資", "払戻"]].to_dict("records"))
        o = tmp / "2026-12-27"; (o / "dark20_tickets.csv").write_text((o / "dark20_tickets.csv").read_text() + "\n")
        check("固定後に変わった記録は採点しない", DS.score("2026-12-27", o) == 1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{sum(OK)}/{len(OK)} 合格")
    return 0 if all(OK) else 2


if __name__ == "__main__":
    sys.exit(main())
