#!/usr/bin/env bash
set -euo pipefail

# Update script: pulls latest code and re-deploys changed scripts/units.
# Safe to run while streaming — only restarts services whose files changed.
# Usage: update.sh [--branch <branch>] [--restart-streamer]
#
# By default, streamer.service is NOT restarted (to avoid interrupting a live stream).
# Pass --restart-streamer to force a restart.
# --branch <name> selects which branch to pull (default: main)

RESTART_STREAMER=false
BRANCH="main"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --restart-streamer) RESTART_STREAMER=true; shift ;;
    --branch) BRANCH="${2:-main}"; shift 2 ;;
    *) shift ;;
  esac
done

REPO_DIR="/opt/yt"
cd "$REPO_DIR"

echo "=== yt-azure-streamer update ==="
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) Starting update..."
echo "Target branch: $BRANCH"

# --- Pull latest code ---
echo "Pulling latest from origin/$BRANCH..."
BEFORE=$(git rev-parse HEAD)
git fetch origin "$BRANCH"
# Switch to the target branch (create local tracking branch if needed)
git checkout "$BRANCH" 2>/dev/null || git checkout -b "$BRANCH" "origin/$BRANCH"
git reset --hard "origin/$BRANCH"
AFTER=$(git rev-parse HEAD)

# Ensure scripts are executable (git may not preserve +x on some systems)
chmod +x "$REPO_DIR"/scripts/*.sh "$REPO_DIR"/services/streamer/*.sh "$REPO_DIR"/services/scheduler/*.sh 2>/dev/null || true

if [[ "$BEFORE" == "$AFTER" ]]; then
  if [[ -f "$REPO_DIR/services/streamer/streamer-control.py" && ! -f /usr/local/bin/streamer-control.py ]]; then
    echo "Repairing missing playback control helper..."
    install -m 755 "$REPO_DIR/services/streamer/streamer-control.py" /usr/local/bin/streamer-control.py
  fi
  echo "Already up to date ($BEFORE)."
  exit 0
fi

echo "Updated: $BEFORE → $AFTER"
CHANGED=$(git diff --name-only "$BEFORE" "$AFTER")
echo "Changed files:"
echo "$CHANGED"
echo ""

# --- Self-update: install the new copy, then finish this deployment pass ---
# Re-executing here loses BEFORE/AFTER and exits as "already up to date" before
# the other files changed by the same update are installed.
if echo "$CHANGED" | grep -q "^scripts/update.sh$"; then
  echo "Update script itself changed — re-installing..."
  install -m 755 "$REPO_DIR/scripts/update.sh" "/usr/local/bin/yt-update.sh"
fi

# --- Re-install scripts if changed ---
SCRIPTS_CHANGED=false
declare -A SCRIPT_MAP=(
  ["services/streamer/streamer.sh"]="/usr/local/bin/streamer.sh"
  ["services/streamer/streamer-control.py"]="/usr/local/bin/streamer-control.py"
  ["services/streamer/streamer-transport.py"]="/usr/local/bin/streamer-transport.py"
  ["services/streamer/streamer-diagnostics.py"]="/usr/local/bin/streamer-diagnostics.py"
  ["services/scheduler/scheduler.sh"]="/usr/local/bin/scheduler.sh"
  ["services/scheduler/youtube-schedule.py"]="/usr/local/bin/youtube-schedule.py"
  ["scripts/schedule-sync.sh"]="/usr/local/bin/schedule-sync.sh"
  ["scripts/generate-playlist.sh"]="/usr/local/bin/generate-playlist.sh"
  ["scripts/setup-caddy-auth.sh"]="/usr/local/bin/setup-caddy-auth.sh"
  ["scripts/update.sh"]="/usr/local/bin/yt-update.sh"
)

for src in "${!SCRIPT_MAP[@]}"; do
  if echo "$CHANGED" | grep -q "^${src}$"; then
    dest="${SCRIPT_MAP[$src]}"
    echo "Updating script: $src → $dest"
    install -m 755 "$REPO_DIR/$src" "$dest"
    SCRIPTS_CHANGED=true
  fi
done

# --- Re-install systemd units if changed ---
UNITS_CHANGED=false
STREAMER_UNIT_SOURCE=systemd/streamer.service
if [[ "$(cat /etc/yt/mode 2>/dev/null || true)" == local ]]; then
  STREAMER_UNIT_SOURCE=systemd/streamer-local.service
fi
declare -A UNIT_MAP=(
  ["$STREAMER_UNIT_SOURCE"]="/etc/systemd/system/streamer.service"
  ["systemd/scheduler.service"]="/etc/systemd/system/scheduler.service"
  ["systemd/youtube-sync.service"]="/etc/systemd/system/youtube-sync.service"
  ["systemd/youtube-sync.timer"]="/etc/systemd/system/youtube-sync.timer"
  ["systemd/schedule-sync.service"]="/etc/systemd/system/schedule-sync.service"
  ["systemd/schedule-sync.timer"]="/etc/systemd/system/schedule-sync.timer"
  ["systemd/caddy.service"]="/etc/systemd/system/caddy.service"
  ["systemd/caddy-auth-setup.service"]="/etc/systemd/system/caddy-auth-setup.service"
  ["systemd/caddy-auth-setup.timer"]="/etc/systemd/system/caddy-auth-setup.timer"
  ["systemd/web-backend.service"]="/etc/systemd/system/web-backend.service"
  ["systemd/blobfuse2.mount"]="/etc/systemd/system/mnt-blobfuse2.mount"
  ["systemd/mnt-interstitials.mount"]="/etc/systemd/system/mnt-interstitials.mount"
)

for src in "${!UNIT_MAP[@]}"; do
  if [[ "$src" == systemd/mnt-interstitials.mount && ! -f /etc/systemd/system/mnt-interstitials.mount ]]; then
    continue
  fi
  if echo "$CHANGED" | grep -q "^${src}$"; then
    dest="${UNIT_MAP[$src]}"
    echo "Updating unit: $src → $dest"
    install -m 644 "$REPO_DIR/$src" "$dest"
    UNITS_CHANGED=true
  fi
done

if [[ "$UNITS_CHANGED" == true ]]; then
  echo "Reloading systemd daemon..."
  systemctl daemon-reload
fi

if [[ "$(cat /etc/yt/mode 2>/dev/null || true)" == "local" ]] &&
   echo "$CHANGED" | grep -qE "^systemd/youtube-sync\.(service|timer)$"; then
  systemctl enable --now youtube-sync.timer
fi

# --- Re-install Caddyfile if changed ---
# The Caddyfile in the repo is a TEMPLATE (contains CADDY_SITE_ADDRESS placeholder).
# The deployed config lives at /etc/yt/caddy/Caddyfile.
# We do NOT overwrite it. If the template structure changes, log a notice.
if echo "$CHANGED" | grep -q "^caddy/Caddyfile$"; then
  echo "NOTE: caddy/Caddyfile template changed. Review /etc/yt/caddy/Caddyfile manually if needed."
fi

# Same for blobfuse2 config
if echo "$CHANGED" | grep -q "^blobfuse2/blobfuse2.yaml$"; then
  echo "NOTE: blobfuse2/blobfuse2.yaml template changed. Review /etc/yt/blobfuse2/blobfuse2.yaml manually if needed."
fi
if echo "$CHANGED" | grep -q "^blobfuse2/interstitials.yaml$"; then
  echo "NOTE: Interstitial storage is optional. See the README for mounting its separate container."
fi

# --- Restart affected services ---
# Determine which services need restarting based on what changed.
RESTART_LIST=()

# Backend
if echo "$CHANGED" | grep -qE "^web/backend/"; then
  RESTART_LIST+=("web-backend.service")
fi

# Scheduler
if echo "$CHANGED" | grep -q "^services/scheduler/"; then
  RESTART_LIST+=("scheduler.service")
fi

# Streamer (only if flag passed)
if echo "$CHANGED" | grep -q "^services/streamer/" && [[ "$RESTART_STREAMER" == true ]]; then
  RESTART_LIST+=("streamer.service")
elif echo "$CHANGED" | grep -q "^services/streamer/"; then
  echo "NOTE: streamer controls changed but streamer NOT restarted (pass --restart-streamer to force)."
  echo "Live queue controls require the updated player; restart deliberately to reset temporary requests."
fi

for unit in "${RESTART_LIST[@]}"; do
  echo "Restarting $unit..."
  systemctl restart "$unit" || true
done

# --- Summary ---
echo ""
echo "=== Update complete ==="
echo "Commit: $(git rev-parse --short HEAD)"
echo "Scripts updated: $SCRIPTS_CHANGED"
echo "Units updated: $UNITS_CHANGED"
echo "Services restarted: ${RESTART_LIST[*]:-none}"
if echo "$CHANGED" | grep -qE "^web/frontend/"; then
  echo "Frontend updated: yes (live immediately via Caddy)"
fi
