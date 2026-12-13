# 第1章 集計修正の完全性確認

## 1. 軸の3着内率 57.2%（306R）と 分類A+B+C 305R の差
- 軸が3着内で、2〜5位から2頭以上が3着内なのに払戻0のレース: 1R（前回の分類ではFに入っていた）
  - 2025-12-28 202509050812: 3着内の頭数 4（着順 [1, 2, 3, 3]）・三連複払戻 [([2, 6, 10], 1190), ([6, 8, 10], 2710)]
- 原因: 3着同着で3着内が4頭になり、払戻の組が「軸＋2〜5位の2頭」と一致しないケース（買った組の外の同着組で決着）。前回の分類は「2〜5位から何頭」で数えたため、的中でもB/Cでもない F に落ちた。分類のずれで、成績の計算には影響しない。

## 2. 集計順序（発走時刻順か）
- 前回の並べ方: 日付だけで並べ替え（同じ日の中の順序は並べ替え処理任せ・安定ソートでない）。同じ日に複数の買い条件レースがある日 157日 / 全206日
- 今回: 日付→発走時刻（race_result の start_time）→race_id の順に安定ソート。発走時刻の欠損 0R
- 三連複1軸6点の 最長連敗 27 → 27 ／ 最大DD 34,110 → 34,110円（的中率・ROIは並び順で変わらない）

## 3. 統合案の最大DD とグラフ表示の差
- 前回のドローダウン図の右端のラベルは「最後のレース時点の落ち込み」を表示しており、表の「最大DD（期間中で最も深い落ち込み）」と別の値だった（例: H+I 表 20,470円 / 図のラベル 1.0万円）。今回のグラフは表と同じ ledger から作り、ラベルも最大DDを表示する。

## 4. 同着・取消・返還・欠損払戻
- 着順が無い馬（取消・除外・中止）を含むレース: 0R。うち案G上位5頭に含まれるもの: 0R
  - 取消・除外の馬を含む組は返還されるが、検証では「外れ（払戻0）・投資は満額」で数えている（保守的＝実際より少し不利）。採点済みCSVに取消馬が残るかはデータ次第で、件数が少ないため結果への影響は小さい。
- 3着内が4頭以上（3着同着）: 1R、1着同着: 0R、三連複の払戻が2組以上: 1R。払戻は払戻表の組をそのまま照合しており、同着の複数組はどちらに当たっても払戻を数える。
- 単勝は払戻表でなく 単勝オッズ×100 で計算している（1着同着のときは実際の払戻と異なりうる。該当 0R）。
- 払戻の欠損で除外: 0R、race_id対応なし: 0R、8頭未満: 49R（2勝以上 1950R 中）
- 複勝の払戻データが無い（または読めない）買い条件レース: 0R（複勝ROIはこれを除いて計算）

## 5. 学習期間内WF の将来情報の混入
- **見つかった混入**: 前回は案Gの重み（v3・能力以外・巧者の3つ）を学習期間全体（〜2025-06）で推定しており、学習期間内の fold 評価（2025-01〜06）でも評価対象の期間を含めて推定した重みを使っていた。案I の fold 評価・閾値選択と、案K の閾値選択がこの影響を受ける（テスト期間の評価は影響なし）。
  - 区切り 2024-10-01（その前のデータだけで推定）: 重み [0.0, 0.507, -0.102]（全体推定は [0.585, 0.338, 0.09]）、評価区間 238R のうち予想1位が入れ替わるレース 181R
  - 区切り 2025-01-01（その前のデータだけで推定）: 重み [0.438, 0.429, 0.018]（全体推定は [0.585, 0.338, 0.09]）、評価区間 247R のうち予想1位が入れ替わるレース 34R
  - 区切り 2025-04-01（その前のデータだけで推定）: 重み [0.534, 0.39, 0.063]（全体推定は [0.585, 0.338, 0.09]）、評価区間 179R のうち予想1位が入れ替わるレース 13R
- **今回の対応**: 学習期間を四半期で区切り（2024-10〜12 / 2025-01〜03 / 2025-04〜06）、各区切りの評価にはその前のデータだけで推定した 案Gの重み・案I・案M・案N3・γ を使う（時系列OOF）。最初の区間（2024-06〜09）は評価に使わない。テスト期間は本番と同じ重み・学習期間全体で推定したモデル。
- 過去走の特徴量（horse_full_history）はレース日より前の走だけを使っており、混入はない。能力指数θもレース日時点の値。

## 6. 既存の検証ツールの修正対象（本番の予想処理は対象外）
| ファイル | (日付,レース名)で集計 | 払戻の読み取り（parse_horse_nums/get_payout） |
|---|---|---|
| `analyze/ability_blend_backtest.py` | ○ | ○ |
| `analyze/axis_favorite_test.py` | ○ | ○ |
| `analyze/bigfield_profile_test.py` | ○ |  |
| `analyze/comeback_test.py` |  | ○ |
| `analyze/exacta_trifecta_sweep.py` | ○ | ○ |
| `analyze/favorite_include_test.py` | ○ |  |
| `analyze/favorite_lowrank_test.py` | ○ |  |
| `analyze/favorite_swap_patterns.py` | ○ |  |
| `analyze/field_width_test.py` | ○ | ○ |
| `analyze/front_ace_blend_test.py` | ○ | ○ |
| `analyze/fukusho_roll_test.py` | ○ | ○ |
| `analyze/handicap_test.py` | ○ |  |
| `analyze/lgbm_rank_test.py` | ○ |  |
| `analyze/margin_blend_why.py` | ○ |  |
| `analyze/margin_trio_pattern_test.py` | ○ |  |
| `analyze/market_bias.py` |  | ○ |
| `analyze/rank_combo_sweep.py` | ○ | ○ |
| `analyze/strength_profile.py` | ○ | ○ |
| `analyze/trainer_test.py` | ○ |  |
| `analyze/trifecta_patterns.py` | ○ | ○ |
| `analyze/trio_formation_test.py` | ○ |  |
| `analyze/trio_width_sweep.py` | ○ | ○ |
| `analyze/umaren_pattern_test.py` | ○ |  |
| `verify/analyze_shuji.py` |  | ○ |
| `verify/baren_strategy.py` |  | ○ |
| `verify/bet_analysis2.py` |  | ○ |
| `verify/bet_metrics_standard.py` |  | ○ |
| `verify/odds_score_roi.py` |  | ○ |
| `verify/roi_with_skip.py` |  | ○ |
| `verify/score_gap_box_roi.py` |  | ○ |
| `verify/trio_strategy.py` |  | ○ |

- 中心は `verify/bet_analysis2.py`（`load_races` の集計キーと `parse_horse_nums` の区切り方）。ここを直せば大半の analyze スクリプトが直る。
- 本番側: `plan_d.py`（能力指数）は `analyze/ability_index.load_races`（race_id 単位）を使っており影響なし。`tools/update_race_log.py` / `record_bet.py` は独自の `load_races(day)`（予想CSV単位）で影響なし。