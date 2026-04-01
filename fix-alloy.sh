#!/usr/bin/env bash
set -euo pipefail
#
# Repairs Alloy configs broken by deploy-authlog.sh which used '#' comments
# (Alloy uses '//' comments). Replaces '#' comment lines with '//' and restarts Alloy.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IP_FILE="${SCRIPT_DIR}/ips.txt"
IFS=', ' read -r -a IPS <<< "$(tr -d '\n' < "$IP_FILE")"

SUCCESS=0
FAIL=0

for IP in "${IPS[@]}"; do
  IP="$(echo "$IP" | xargs)"
  [[ -z "$IP" ]] && continue
  echo ">>> ${IP}"

  if ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new \
       -p 2222 "root@${IP}" bash -s <<'REMOTE_EOF'; then
set -euo pipefail

CONFIG="/etc/alloy/config.alloy"

if [[ ! -f "$CONFIG" ]]; then
  echo "  no config found"
  exit 0
fi

# Replace '# ' comment lines with '// ' (Alloy syntax)
if grep -qP '^\s*#' "$CONFIG"; then
  sed -i 's/^\(\s*\)# /\1\/\/ /g; s/^\(\s*\)#$/\1\/\//g' "$CONFIG"
  echo "  fixed comment syntax"
fi

# Ensure alloy can read auth.log
usermod -aG adm alloy 2>/dev/null || true

systemctl restart alloy
sleep 1

if systemctl is-active --quiet alloy; then
  echo "  alloy running OK"
else
  echo "  WARNING: alloy still not running"
  journalctl -u alloy --no-pager -n 5 2>/dev/null || true
fi
REMOTE_EOF
    SUCCESS=$((SUCCESS + 1))
  else
    echo "  FAILED for ${IP}"
    FAIL=$((FAIL + 1))
  fi
done

echo
echo "Done: ${SUCCESS} succeeded, ${FAIL} failed out of ${#IPS[@]} nodes"
