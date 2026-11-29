#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
CONFIG=/etc/yt/blobfuse2/interstitials.yaml

command -v blobfuse2 >/dev/null || { echo "Install BlobFuse2 first." >&2; exit 1; }
if [[ ! -f "$CONFIG" ]]; then
  if [[ "$(cat /etc/yt/mode 2>/dev/null || true)" == local ]]; then
    echo "Configure $CONFIG with read-only credentials for the interstitials container first." >&2
    exit 1
  fi
  PREFIX=$(cat /etc/yt/nameprefix)
  [[ "$PREFIX" =~ ^[[:alnum:]]{3,20}$ ]] || { echo "Invalid storage account prefix." >&2; exit 1; }
  mkdir -p /etc/yt/blobfuse2
  (umask 077; sed "s/STORAGE_ACCOUNT/${PREFIX,,}/g" "$ROOT_DIR/blobfuse2/interstitials.yaml" > "$CONFIG")
fi

chmod 600 "$CONFIG"
install -d /mnt/interstitials
install -d -m 700 /mnt/interstitials_cache
install -m 644 "$ROOT_DIR/systemd/mnt-interstitials.mount" /etc/systemd/system/mnt-interstitials.mount
systemctl daemon-reload
systemctl enable --now mnt-interstitials.mount
