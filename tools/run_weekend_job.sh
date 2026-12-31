#!/bin/zsh
# 週末の自動実行（launchd: com.keiba.weekend.predict / .results から毎週土日に起動）
#   予想モード  : 予想を実行 → RACE_LOG.md に追記 → コミット＆push
#   結果モード  : レース結果を取得 → RACE_LOG.md の結果欄を埋める → コミット＆push
# 使い方: zsh tools/run_weekend_job.sh predict sun    /  zsh tools/run_weekend_job.sh results
MAIN="/Users/du/Documents/競馬予想システム"
PY="/usr/local/bin/python3"
MODE="${1:-predict}"
DAY="${2:-auto}"         # sat / sun / today / auto（auto=実行した曜日で判定。土日以外＝祝日開催は today＝当日の日付で予想）
if [[ "$DAY" == "auto" ]]; then
  case $(date +%u) in 6) DAY=sat ;; 7) DAY=sun ;; *) DAY=today ;; esac
fi

mkdir -p "$MAIN/cache/logs"
LOG="$MAIN/cache/logs/weekend_job.log"
exec >>"$LOG" 2>&1
echo "\n===== $(date '+%Y-%m-%d %H:%M:%S') 開始 (mode=$MODE day=$DAY) ====="
cd "$MAIN" || { echo "cd 失敗"; exit 1; }

LOCK="$MAIN/cache/logs/weekend_job.lock"
if ! mkdir "$LOCK" 2>/dev/null; then echo "別のジョブが実行中のため終了"; exit 0; fi
trap 'rmdir "$LOCK"' EXIT

TODAY=$(date '+%Y-%m-%d')

if [[ "$MODE" == "predict" ]]; then
  # 能力指数の元データ（race_result）の鮮度確認。古くても予想は止めず、ログに警告を残すだけ（2026-12-14 追加）
  "$PY" research/next_gen/v55/datafix55.py check-stale || echo "⚠ 能力指数の元データ（race_result）が古いまま予想しています（週次取り込み com.keiba.weekly.update を確認）"
  if [[ "$DAY" == "sat" ]]; then "$PY" -u saturday_predict.py
  elif [[ "$DAY" == "today" ]]; then "$PY" -u weekend_predict.py --dates "$TODAY"
  else "$PY" -u sunday_predict.py; fi
  "$PY" -u bet_odds.py --date "$TODAY"     # 買い目の想定オッズ（Web表示用）
  echo "----- $(date '+%H:%M:%S') 予想完了 → RACE_LOG.md に追記 -----"
  "$PY" -u tools/update_race_log.py --predict --date "$TODAY"
  MSG="$TODAY 予想（自動実行）"
else
  echo "----- $(date '+%H:%M:%S') 結果を取得 -----"
  "$PY" -u tools/update_race_log.py --results --date "$TODAY"
  MSG="$TODAY 結果を記録（自動実行）"
fi

# 予想CSVと記録をコミットして push（変更が無ければ何もしない）
git add "results/$TODAY" RACE_LOG.md 2>/dev/null
if git diff --cached --quiet; then
  echo "変更なし（コミットせず）"
else
  git commit -q -m "$MSG

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>" && echo "コミット: $(git log --oneline -1)"
  git push origin main && echo "push 完了" || echo "⚠ push 失敗"
fi

# H7・SPL のメイン予想（HS 運用レイヤー hs_ops/・2026-12-20〜）。本番の案G の記録と push の後に実行するので、失敗しても本番には影響しない
echo "----- $(date '+%H:%M:%S') H7・SPL（HS-A・HS-B） -----"
if [[ "$MODE" == "predict" ]]; then
  "$PY" -u hs_ops/hs_predict.py --date "$TODAY"
  HSMSG="$TODAY H7・SPL 予想（自動実行）"
else
  "$PY" -u hs_ops/hs_score.py --date "$TODAY"
  "$PY" -u hs_ops/graded_score.py --date "$TODAY"   # 重賞専用（14頭以上）の A・B・C・D の照合（記録のみ・失敗しても HS には影響なし）
  HSMSG="$TODAY H7・SPL 結果照合（自動実行）"
fi
for P in "results/$TODAY/hs" results/hs_summary.json results/graded_summary.json data/blinker_log.csv; do
  [[ -e "$P" ]] && git add "$P"
done
if git diff --cached --quiet; then
  echo "HS: 変更なし（コミットせず）"
else
  git commit -q -m "$HSMSG

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>" && echo "コミット: $(git log --oneline -1)"
  git push origin main && echo "push 完了" || echo "⚠ push 失敗"
fi

# SIM1（展開予測・評価 S/A/B）。H7・SPL の記録と push の後に別プログラムで実行するので、失敗しても H7・SPL には影響しない（2026-12-27〜）
echo "----- $(date '+%H:%M:%S') SIM1（展開予測） -----"
if [[ "$MODE" == "predict" ]]; then
  "$PY" -u hs_ops/sim1_predict.py --date "$TODAY"
  "$PY" -u hs_ops/elim_predict.py --date "$TODAY"   # 消去候補の判定を固定（表示・記録のみ・失敗しても SIM1 には影響なし）
  S1MSG="$TODAY SIM1 展開予想（自動実行）"
else
  "$PY" -u hs_ops/sim1_score.py --date "$TODAY"
  "$PY" -u hs_ops/elim_score.py --date "$TODAY"     # 消去候補の結果照合と累積集計
  S1MSG="$TODAY SIM1 結果照合（自動実行）"
fi
for P in "results/$TODAY/sim1" results/sim1_summary.json results/elim_summary.json; do
  [[ -e "$P" ]] && git add "$P"
done
if git diff --cached --quiet; then
  echo "SIM1: 変更なし（コミットせず）"
else
  git commit -q -m "$S1MSG

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>" && echo "コミット: $(git log --oneline -1)"
  git push origin main && echo "push 完了" || echo "⚠ push 失敗"
fi
# SIM2（第18次: SIM1-V3・SIM2-M5・M6・伏兵/危険な人気馬の表示・研究用の比較買い目 P0〜P3）。SIM1 の push の後に別プログラムで実行。
# 失敗しても H7・SPL・SIM1 には影響しない。SIM2=0 で無効（2026-12-27〜）
echo "----- $(date '+%H:%M:%S') SIM2（V3・M5・M6・伏兵） -----"
if [[ "${SIM2:-1}" != "0" ]]; then
  if [[ "$MODE" == "predict" ]]; then
    "$PY" -u hs_ops/sim2_predict.py --date "$TODAY" --run-kind 自動 || echo "⚠ SIM2 の予想に失敗（H7・SPL・SIM1 は記録済み）"
    S2MSG="$TODAY SIM2 展開・伏兵（自動実行）"
  else
    [[ -f "results/$TODAY/sim2/races.json" ]] && { "$PY" -u hs_ops/sim2_score.py --date "$TODAY" || echo "⚠ SIM2 の照合に失敗"; }
    S2MSG="$TODAY SIM2 結果照合（自動実行）"
  fi
  for P in "results/$TODAY/sim2" results/sim2_summary.json; do
    [[ -e "$P" ]] && git add "$P"
  done
  if git diff --cached --quiet; then
    echo "SIM2: 変更なし（コミットせず）"
  else
    git commit -q -m "$S2MSG

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && echo "コミット: $(git log --oneline -1)"
    git push origin main && echo "push 完了" || echo "⚠ push 失敗"
  fi
fi
# DARK20（第20.5次・穴馬特選の研究用並行記録 E〜H）。SIM2 の push の後に別プログラムで実行。
# 対象は重賞専用と同じ（G1〜G3・14頭以上）。失敗しても H7・SPL・SIM・重賞専用には影響しない。DARK20=0 で無効（2026-12-31〜）
echo "----- $(date '+%H:%M:%S') DARK20（研究用） -----"
if [[ "${DARK20:-1}" != "0" ]]; then
  if [[ "$MODE" == "predict" ]]; then
    "$PY" -u hs_ops/dark20.py --date "$TODAY" || echo "⚠ DARK20 の記録に失敗"
    D2MSG="$TODAY DARK20 穴馬特選・研究用（自動実行）"
  else
    [[ -f "results/$TODAY/dark20/dark20.json" ]] && { "$PY" -u hs_ops/dark20_score.py --date "$TODAY" || echo "⚠ DARK20 の照合に失敗"; }
    D2MSG="$TODAY DARK20 結果照合（自動実行）"
  fi
  for P in "results/$TODAY/dark20" results/dark20_summary.json; do
    [[ -e "$P" ]] && git add "$P"
  done
  if git diff --cached --quiet; then
    echo "DARK20: 変更なし（コミットせず）"
  else
    git commit -q -m "$D2MSG

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && echo "コミット: $(git log --oneline -1)"
    git push origin main && echo "push 完了" || echo "⚠ push 失敗"
  fi
fi
echo "===== $(date '+%Y-%m-%d %H:%M:%S') 終了 ====="
