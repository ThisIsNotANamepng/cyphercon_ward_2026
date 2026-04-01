#!/usr/bin/env bash
set -euo pipefail
#
# Adds /var/log/auth.log shipping to the existing Grafana Alloy config
# on every node listed in ips.txt.  Run from the project root:
#
#   bash deploy-authlog.sh
#
# Requirements: SSH key access to each node on port 2222 as root.
# The bootstrap already ran — this compensates by appending an auth_logs
# block to /etc/alloy/config.alloy and restarting alloy.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IP_FILE="${SCRIPT_DIR}/ips.txt"

if [[ ! -f "$IP_FILE" ]]; then
  echo "ERROR: ips.txt not found at ${IP_FILE}"
  exit 1
fi

# Read IPs from comma/space-separated file
IFS=', ' read -r -a IPS <<< "$(tr -d '\n' < "$IP_FILE")"

REMOTE_SNIPPET='
# --- auth.log shipping (added by deploy-authlog.sh) ---
local.file_match "auth_logs" {
  path_targets = [
    {
      "__path__" = "/var/log/auth.log",
      "job"      = "authlog",
    },
  ]
}

loki.source.file "auth_logs" {
  targets    = local.file_match.auth_logs.targets
  forward_to = [loki.write.central.receiver]
}
'

SUCCESS=0
FAIL=0

for IP in "${IPS[@]}"; do
  IP="$(echo "$IP" | xargs)"  # trim whitespace
  [[ -z "$IP" ]] && continue

  echo ">>> ${IP}"

  if ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new \
       -p 2222 "root@${IP}" bash -s <<REMOTE_EOF; then
set -euo pipefail

# Skip if already deployed
if grep -q 'auth_logs' /etc/alloy/config.alloy 2>/dev/null; then
  echo "  auth_logs block already present — skipping"
  exit 0
fi

# Inject the sensor/region/provider labels from the existing cowrie block
SENSOR=\$(grep -oP '"sensor"\s*=\s*"\K[^"]+' /etc/alloy/config.alloy | head -1)
REGION=\$(grep -oP '"region"\s*=\s*"\K[^"]+' /etc/alloy/config.alloy | head -1)
PROVIDER=\$(grep -oP '"provider"\s*=\s*"\K[^"]+' /etc/alloy/config.alloy | head -1)
HOST_LABEL=\$(grep -oP '"host"\s*=\s*"\K[^"]+' /etc/alloy/config.alloy | head -1)

cat >> /etc/alloy/config.alloy <<EOF

// auth.log shipping (added by deploy-authlog.sh)
local.file_match "auth_logs" {
  path_targets = [
    {
      "__path__" = "/var/log/auth.log",
      "job"      = "authlog",
      "sensor"   = "\${SENSOR}",
      "region"   = "\${REGION}",
      "provider" = "\${PROVIDER}",
      "host"     = "\${HOST_LABEL}",
    },
  ]
}

loki.source.file "auth_logs" {
  targets    = local.file_match.auth_logs.targets
  forward_to = [loki.write.central.receiver]
}
EOF

# Ensure alloy can read auth.log
usermod -aG adm alloy 2>/dev/null || true

systemctl restart alloy
echo "  auth.log shipping configured and alloy restarted"
REMOTE_EOF
    SUCCESS=$((SUCCESS + 1))
  else
    echo "  FAILED for ${IP}"
    FAIL=$((FAIL + 1))
  fi
done

echo
echo "Done: ${SUCCESS} succeeded, ${FAIL} failed out of ${#IPS[@]} nodes"
