#!/bin/bash

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# Target directory
PROJECT_DIR="/Users/drop/breachblog"
NEXTJS_DIR="${NEXTJS_DIR:-/Users/drop/BreachLawAgency}"
cd "$PROJECT_DIR" || exit 1

LOCK_FILE="$PROJECT_DIR/.cron_running.lock"
if [ -f "$LOCK_FILE" ]; then
    # Check if lock file is stale (older than 2 hours / 120 minutes)
    if [ -n "$(find "$LOCK_FILE" -mmin +120 2>/dev/null)" ]; then
        echo "$(date): Stale lock file found (>2h old). Removing stale lock." >> "$PROJECT_DIR/cron_run.log"
        rm -f "$LOCK_FILE"
    else
        echo "$(date): Another instance is already running (lock file exists). Exiting." >> "$PROJECT_DIR/cron_run.log"
        exit 0
    fi
fi
touch "$LOCK_FILE"
trap "rm -f '$LOCK_FILE'" EXIT

# Check if today's post is already published in BreachLawAgency
TODAY=$(date -u +%Y-%m-%d)
if grep -q "date: \"$TODAY\"" "$NEXTJS_DIR/src/app/blog/data.ts" 2>/dev/null; then
    echo "$(date): Daily threat intelligence post for $TODAY already published. Exiting cleanly." >> "$PROJECT_DIR/cron_run.log"
    exit 0
fi

# Run the python script
echo "$(date): Executing automated trending topic publication for $TODAY..." >> "$PROJECT_DIR/cron_run.log"
if ! command -v git-lfs &> /dev/null; then
    echo "$(date): Warning: git-lfs is not installed. Large file pushes may fail." >> "$PROJECT_DIR/cron_run.log"
fi

.venv/bin/python publish_trending.py >> "$PROJECT_DIR/cron_run.log" 2>&1
EXIT_CODE=$?
echo "$(date): Execution finished with exit code ${EXIT_CODE}." >> "$PROJECT_DIR/cron_run.log"

if [ "$EXIT_CODE" -eq 0 ]; then
    echo "$(date): Auto-publish succeeded for $TODAY." >> "$PROJECT_DIR/cron_run.log"
    # Ensure BreachLawAgency is deployed to Cloudflare
    if [ -d "$NEXTJS_DIR" ]; then
        echo "$(date): Verifying Cloudflare website deployment..." >> "$PROJECT_DIR/cron_run.log"
        (cd "$NEXTJS_DIR" && npm run deploy >> "$PROJECT_DIR/cron_run.log" 2>&1)
        DEPLOY_EXIT=$?
        if [ "$DEPLOY_EXIT" -eq 0 ]; then
            echo "$(date): Website successfully deployed to Cloudflare!" >> "$PROJECT_DIR/cron_run.log"
        else
            echo "$(date): Warning: Cloudflare deploy exited with code $DEPLOY_EXIT" >> "$PROJECT_DIR/cron_run.log"
        fi
    fi
else
    echo "$(date): Run failed. Will retry on the next scheduled run." >> "$PROJECT_DIR/cron_run.log"
fi
