#!/bin/zsh
# 調教師データの一括取得（launchd: com.keiba.trainer から起動・1回限り・2026-12-07 月曜）
# 終わったら予約を解除して plist を削除する
MAIN="/Users/du/Documents/競馬予想システム"
LOG="$MAIN/cache/logs/trainer_job.log"
PLIST="$HOME/Library/LaunchAgents/com.keiba.trainer.plist"
cd "$MAIN" || exit 1
echo "===== $(date '+%Y-%m-%d %H:%M:%S') 調教師データ取得 開始 =====" >> "$LOG"
/usr/local/bin/python3 -u tools/fetch_race_trainer.py --run --limit 8000 >> "$LOG" 2>&1
echo "===== $(date '+%Y-%m-%d %H:%M:%S') 終了・予約を解除 =====" >> "$LOG"
rm -f "$PLIST"
launchctl remove com.keiba.trainer 2>/dev/null
