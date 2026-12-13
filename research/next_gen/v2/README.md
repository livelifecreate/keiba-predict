# 第2次検証のファイルと再実行の手順

本番の予想・自動実行・公開・購入処理には触れていない。すべて `research/next_gen/v2/` の中で完結する（前回の `../common.py` を土台に使う）。

| ファイル | 内容 | 出力 |
|---|---|---|
| `core.py` | 発走時刻順の並び・時系列OOF（四半期の区切りごとに案Gの重み・案I・案M・案N3・γを推定し直す）・各予測 | `out/predictions_horse.csv`・`out/predictions_race.csv`・`out/models.json` |
| `audit2.py` | 第1章 集計の完全性 | `out/audit2.md` |
| `ch2_axis.py` | 第2章 軸信頼度 S〜D | `out/ch2_axis.md`・`.csv` |
| `ch345.py` | 第3章 相手信頼度 / 第4章 的中確率 / 第5章 軸×相手 | `out/ch3.md`〜`ch5.md`・`ch4_bands.csv`・`ch5_cross.csv`・`thresholds.json` |
| `ch8_scores.py` | 第8章用 過去モデル6種の採点（LightGBM は作業用の仮想環境で `--lgbm`） | `out/ch8_scores_*.csv` |
| `ch678.py` | 第6章 6点の各組 / 第7章 H+I / 第8章 一致度 | `out/ch6.md`〜`ch8.md` と CSV |
| `shadow_log2.py` | 第9章 並行記録（拡張版・凍結つき） | `shadow/{日付}.csv` |
| `report2.py` | 第10章 レポート | `out/第2次検証レポート.pdf` |

再実行: `python3 -c "import core; core.build_predictions(force=True)"` → `audit2.py` → `ch2_axis.py` → `ch345.py` → `ch8_scores.py`（＋`--lgbm`）→ `ch678.py` → `report2.py`

並行記録の運用: 予想の後に `python3 research/next_gen/v2/shadow_log2.py --date D`、結果の記録の後に `--score`、たまったら `--summary`。
記録は一度作ると上書きできない（採点前のみ `--force` 可）。結果が既にあるレースは記録しない。本番への組み込みは未実施（手順は `shadow_log2.py` の先頭に記載）。
