"""重賞専用・検証運用（2026-12-31〜）。対象 = G1・G2・G3 で予想時点の出走予定14頭以上。

標準予想 B「H7軸＋SPL複勝上位」（第19次 STEP2 の方式E と同じ選び方）:
  軸 = H7 1位。相手 = SPL の3着内確率（pt3）の高い順に並べ（同率は馬番の小さい方）、軸を除いた上から4頭。
  三連複1軸4頭流し6点・各100円（600円）。※SPL「勝率」の順ではない。
並行記録（研究用・予想時点で固定）:
  A = H7単独（H7 1位軸・H7 2〜5位）の三連複6点
  C = H7 1位軸の馬連4点（相手 H7 2〜5位）各200円
  D = 同じ馬連4点を 100/100/300/300円（相手1・2番手 100円、3・4番手 300円）
購入処理はしない。予想モデル・係数・通常の購入条件（HS-A/HS-B）は変えない。"""
import itertools

FS = frozenset
LOGIC = "重賞専用・H7＋SPL方式"
METHODS = {"A": "A 現行H7単独 三連複6点", "B": "B H7＋SPL 三連複6点（標準）", "C": "C H7軸 馬連4点 均等", "D": "D H7軸 馬連4点 伏兵重視"}
HIGH = (5, 10, 20)   # 高配当 = そのレースの総投資の 5・10・20 倍以上の払戻（固定）


def scratched(r):
    """予想時点で取消・除外とみなす馬: 半数以上の馬に発売中の単勝オッズがあるのに、オッズが無い馬（オッズ未取得の日は判定しない）"""
    hs = r["horses"]; got = [h for h in hs if h.get("単勝オッズ") is not None]
    return sorted(h["馬番"] for h in hs if h.get("単勝オッズ") is None) if len(got) * 2 >= len(hs) and got else []


def n_runners(r):
    """予想時点の出走予定頭数（取消・除外とみなした馬を除く）"""
    return len(r["horses"]) - len(scratched(r))


def is_target(r):
    return bool(r.get("重賞")) and n_runners(r) >= 14


def spl_order(r):
    """SPL 3着内確率の降順（同率は馬番の小さい方）"""
    return [h["馬番"] for h in sorted(r["horses"], key=lambda h: (-h["SPL3着内率"], h["馬番"]))]


def partners(order, axis, k=4, exclude=()):
    """第19次 core19.partners と同じ: 並びの上から、軸と除外馬を飛ばして k 頭"""
    return [n for n in order if n != axis and n not in exclude][:k]


def trio(axis, part):
    return [FS((axis, x, y)) for x, y in itertools.combinations(part, 2)]


def key(c): return "-".join(str(h) for h in sorted(c))


def select(r):
    """→ dict(軸, H7相手, SPL相手, 標準相手=SPL相手)"""
    ex = set(scratched(r)); ax = [n for n in r["H7順"] if n not in ex][0]
    return dict(軸=ax, H7相手=partners(r["H7順"], ax, exclude=ex), SPL相手=partners(spl_order(r), ax, exclude=ex), 取消除外=sorted(ex))


def tickets(r):
    """→ {方式: [(券種, 組 frozenset, 金額)]}"""
    s = select(r); ax = s["軸"]
    return {"A": [("3連複", c, 100) for c in trio(ax, s["H7相手"])],
            "B": [("3連複", c, 100) for c in trio(ax, s["SPL相手"])],
            "C": [("馬連", FS((ax, p)), 200) for p in s["H7相手"]],
            "D": [("馬連", FS((ax, p)), st) for p, st in zip(s["H7相手"], (100, 100, 300, 300))]}


def build(r, od):
    """予想時点で固定する記録（races.json の 重賞専用 に入れる）。od = HC.snapshot の結果"""
    s = select(r); T = tickets(r)
    tab = {"3連複": od.get("三連複") or {}, "馬連": od.get("馬連") or {}}
    def rows(m):
        return [dict(券種=k, 組=key(c), 金額=st, オッズ=tab[k].get(c), 想定払戻=(tab[k][c] * st if tab[k].get(c) else None)) for k, c, st in T[m]]
    return dict(論理=LOGIC, 軸=s["軸"], H7相手=s["H7相手"], SPL相手=s["SPL相手"], 標準="B", オッズ取得時刻=od.get("取得時刻", ""),
                出走予定頭数=n_runners(r), 取消除外とみなした馬=s["取消除外"],
                方式={m: dict(名前=METHODS[m], 買い目=rows(m), 投資=sum(x[2] for x in T[m])) for m in METHODS},
                順位=[dict(馬番=h["馬番"], H7順位=h["H7順位"], H7軸点=h["H7軸点"], H7相手点=h["H7相手点"], SPL勝率=h["SPL勝率"], SPL連対率=h["SPL連対率"],
                          SPL3着内率=h["SPL3着内率"], 人気=h["単勝人気"], オッズ=h["単勝オッズ"]) for h in r["horses"]])


def ticket_rows(d, r):
    """graded_tickets.csv の行（1行 = 1点）"""
    g = r.get("重賞専用")
    if not g: return []
    return [dict(日付=d, race_id=r["race_id"], 発走=r["発走"], 出走予定頭数=g["出走予定頭数"], 方式=m, 券種=t["券種"], 組=t["組"], 金額=t["金額"],
                 発走後=r["発走後"], 予想時点オッズ=t["オッズ"])
            for m, x in g["方式"].items() for t in x["買い目"]]
