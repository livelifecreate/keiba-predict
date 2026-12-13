# 進捗メモ（中断しても再開できるように）

作業場所: `research/next_gen/`（本番コードは変更しない）。計画は `PLAN.md`。**全章完了（2026-12-13）。**

## 実行コマンド（この順で再現できる）
```
cd research/next_gen
python3 -c "import common as C; C.build_races(force=True, mode='legacy'); C.build_races(force=True, mode='fixed')"
python3 audit.py; python3 plan_h.py; python3 failure.py; python3 swap_recheck.py
python3 plan_i.py; python3 plan_j.py; python3 plan_k.py; python3 plan_l.py
python3 integrate.py; python3 odds_morning.py; python3 report.py
```
出力: `out/*.md`（章ごと）、`out/all_results.csv`（全案）、`out/failure_races.csv`、`out/次世代ロジック検証レポート.pdf`

## 並行記録（本番に触らない）
予想後 `python3 research/next_gen/shadow_log.py --date D`、結果記録後 `--score`、集計 `--summary`。

## 主な結論
- 修正版の基準: 三連複1軸6点 22.6%/118%（学習95・テスト134・除3 83）
- 保留（並行記録）: 案H 芝=三連複/ダ=単勝（154%・事後仮説）、案I 軸変更、案K S5選別、H+I、H+K
- 却下: 案J（組み合わせ確率）、案L（同時好走の補正）
- 目標をすべて満たす案は無し
