#!/usr/bin/env bash
set -euo pipefail

########################################
# CONFIGURE THESE
########################################
SENSOR_NAME="${SENSOR_NAME:-cowrie-test-01}"
SENSOR_LABEL="${SENSOR_LABEL:-test-01}"
REGION_LABEL="${REGION_LABEL:-nyc1}"
PROVIDER_LABEL="${PROVIDER_LABEL:-linode}"

# Full Loki push URL, including basic auth if you want.
# Example:
#   https://ingest:grafana123@cti.silaseacret.com/loki/api/v1/push
LOKI_PUSH_URL="${LOKI_PUSH_URL:-https://ingest:grafana123@cti.silaseacret.com/loki/api/v1/push}"

ROOT_SSH_PUBKEY='ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPgyZQazyoMUX3wWRZvHN0oO8udm7rPwIQiPP+i/L6CP silas@silas'

########################################
# SAFETY CHECK
########################################
if [[ "${EUID}" -ne 0 ]]; then
  echo "Run this script as root."
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive

########################################
# BASE PACKAGES
########################################
apt-get update
apt-get upgrade -y

apt-get install -y \
  git \
  python3 \
  python3-venv \
  python3-pip \
  libssl-dev \
  libffi-dev \
  build-essential \
  authbind \
  logrotate \
  curl \
  wget \
  ufw \
  ca-certificates \
  gnupg \
  openssh-server

hostnamectl set-hostname "${SENSOR_NAME}"

########################################
# ROOT SSH KEY
########################################
install -d -m 700 /root/.ssh
touch /root/.ssh/authorized_keys
chmod 600 /root/.ssh/authorized_keys

if ! grep -Fq "$ROOT_SSH_PUBKEY" /root/.ssh/authorized_keys; then
  echo "$ROOT_SSH_PUBKEY" >> /root/.ssh/authorized_keys
fi

########################################
# SSH HARDENING
########################################
mkdir -p /etc/ssh/sshd_config.d

cat >/etc/ssh/sshd_config.d/99-sensor-hardening.conf <<'EOF'
Port 2222
Protocol 2

PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
ChallengeResponseAuthentication no
PubkeyAuthentication yes
UsePAM yes

X11Forwarding no
PermitEmptyPasswords no
EOF

sshd -t
systemctl restart ssh || systemctl restart sshd

########################################
# FIREWALL
########################################
ufw --force reset
ufw default deny incoming
ufw default allow outgoing

# Cowrie honeypot
ufw allow 22/tcp comment 'cowrie honeypot - silas'

# Real admin SSH
ufw limit 2222/tcp comment 'admin SSH - silas'

ufw --force enable

########################################
# COWRIE USER
########################################
if ! id -u cowrie >/dev/null 2>&1; then
  adduser --disabled-password --gecos "" cowrie
fi

########################################
# INSTALL COWRIE
########################################
sudo -u cowrie -H bash <<'EOF'
set -euo pipefail
cd /home/cowrie

if [[ ! -d /home/cowrie/cowrie ]]; then
  git clone https://github.com/cowrie/cowrie.git
fi

cd /home/cowrie/cowrie

if [[ ! -d cowrie-env ]]; then
  python3 -m venv cowrie-env
fi

source cowrie-env/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .

if [[ ! -f etc/cowrie.cfg ]]; then
  cp etc/cowrie.cfg.dist etc/cowrie.cfg
fi
EOF

########################################
# CONFIGURE COWRIE
########################################
python3 <<EOF
from pathlib import Path
import re

cfg = Path("/home/cowrie/cowrie/etc/cowrie.cfg")
text = cfg.read_text()

# Ensure [ssh] section exists and is correct
if "[ssh]" not in text:
    text += "\n[ssh]\nenabled = true\nlisten_endpoints = tcp:22:interface=0.0.0.0\n"
else:
    if not re.search(r'^\[ssh\]$', text, flags=re.M):
        text += "\n[ssh]\nenabled = true\nlisten_endpoints = tcp:22:interface=0.0.0.0\n"
    else:
        # Set enabled=true within [ssh]
        if re.search(r'(?ms)^\[ssh\]\n.*?^enabled\s*=.*?$', text):
            text = re.sub(r'(?ms)(^\[ssh\]\n.*?^enabled\s*=)\s*.*?$',
                          r'\1 true', text)
        else:
            text = re.sub(r'(?m)^\[ssh\]$', '[ssh]\nenabled = true', text, count=1)

        # Set listen_endpoints within [ssh]
        if re.search(r'(?ms)^\[ssh\]\n.*?^listen_endpoints\s*=.*?$', text):
            text = re.sub(r'(?ms)(^\[ssh\]\n.*?^listen_endpoints\s*=)\s*.*?$',
                          r'\1 tcp:22:interface=0.0.0.0', text)
        else:
            text = re.sub(r'(?m)^\[ssh\]$', '[ssh]\nlisten_endpoints = tcp:22:interface=0.0.0.0', text, count=1)

# Ensure JSON logging is enabled
if "[output_jsonlog]" not in text:
    text += "\n[output_jsonlog]\nenabled = true\n"
else:
    if re.search(r'(?ms)^\[output_jsonlog\]\n.*?^enabled\s*=.*?$', text):
        text = re.sub(r'(?ms)(^\[output_jsonlog\]\n.*?^enabled\s*=)\s*.*?$',
                      r'\1 true', text)
    else:
        text = re.sub(r'(?m)^\[output_jsonlog\]$', '[output_jsonlog]\nenabled = true', text, count=1)

# Set a fake hostname if the default exists
text = text.replace("hostname = svr04", f"hostname = ${SENSOR_NAME}")

cfg.write_text(text)
EOF

chown -R cowrie:cowrie /home/cowrie/cowrie

########################################
# AUTHBIND FOR PORT 22
########################################
mkdir -p /etc/authbind/byport
touch /etc/authbind/byport/22
chown cowrie:cowrie /etc/authbind/byport/22
chmod 500 /etc/authbind/byport/22

########################################
# LOG ROTATION
########################################
cat >/etc/logrotate.d/cowrie <<'EOF'
/home/cowrie/cowrie/var/log/cowrie/*.log
/home/cowrie/cowrie/var/log/cowrie/*.json
{
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
EOF

########################################
# COWRIE SYSTEMD SERVICE
########################################
cat >/etc/systemd/system/cowrie.service <<'EOF'
[Unit]
Description=Cowrie SSH Honeypot
After=network-online.target
Wants=network-online.target

[Service]
Type=forking
User=cowrie
Group=cowrie
WorkingDirectory=/home/cowrie/cowrie
Environment="PATH=/home/cowrie/cowrie/cowrie-env/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ExecStart=/usr/bin/authbind --deep /home/cowrie/cowrie/cowrie-env/bin/cowrie start
ExecStop=/usr/bin/authbind --deep /home/cowrie/cowrie/cowrie-env/bin/cowrie stop
ExecReload=/usr/bin/authbind --deep /home/cowrie/cowrie/cowrie-env/bin/cowrie restart
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

########################################
# INSTALL GRAFANA ALLOY
########################################
install -d -m 0755 /etc/apt/keyrings
wget -q -O /etc/apt/keyrings/grafana.asc https://apt.grafana.com/gpg.key
chmod 644 /etc/apt/keyrings/grafana.asc

cat >/etc/apt/sources.list.d/grafana.list <<'EOF'
deb [signed-by=/etc/apt/keyrings/grafana.asc] https://apt.grafana.com stable main
EOF

apt-get update
apt-get install -y alloy

########################################
# ALLOY ACCESS TO COWRIE LOGS
########################################
usermod -aG cowrie alloy

chgrp cowrie /home/cowrie
chgrp cowrie /home/cowrie/cowrie
chgrp cowrie /home/cowrie/cowrie/var
chgrp cowrie /home/cowrie/cowrie/var/log
chgrp -R cowrie /home/cowrie/cowrie/var/log/cowrie

chmod 750 /home/cowrie
chmod 750 /home/cowrie/cowrie
chmod 750 /home/cowrie/cowrie/var
chmod 750 /home/cowrie/cowrie/var/log
chmod 750 /home/cowrie/cowrie/var/log/cowrie

if [[ -f /home/cowrie/cowrie/var/log/cowrie/cowrie.json ]]; then
  chmod 640 /home/cowrie/cowrie/var/log/cowrie/cowrie.json
fi

########################################
# CONFIGURE ALLOY
########################################
mkdir -p /etc/alloy

cat >/etc/alloy/config.alloy <<EOF
local.file_match "cowrie_logs" {
  path_targets = [
    {
      "__path__" = "/home/cowrie/cowrie/var/log/cowrie/cowrie.json*",
      "job"      = "cowrie",
      "sensor"   = "${SENSOR_LABEL}",
      "region"   = "${REGION_LABEL}",
      "provider" = "${PROVIDER_LABEL}",
      "host"     = "${SENSOR_NAME}",
    },
  ]
}

loki.source.file "cowrie_logs" {
  targets    = local.file_match.cowrie_logs.targets
  forward_to = [loki.write.central.receiver]
}

loki.write "central" {
  endpoint {
    url = "${LOKI_PUSH_URL}"
  }
}
EOF

########################################
# START SERVICES
########################################
systemctl daemon-reload
systemctl reset-failed cowrie || true
systemctl enable --now cowrie
systemctl enable --now alloy

########################################
# FINAL STATUS
########################################
echo
echo "=== DONE ==="
echo "Reconnect with: ssh -p 2222 root@$(hostname -I | awk '{print $1}')"
echo "Cowrie should listen on port 22."
echo "Alloy will ship /home/cowrie/cowrie/var/log/cowrie/cowrie.json to Loki."
echo

systemctl --no-pager --full status cowrie || true
systemctl --no-pager --full status alloy || true
ss -tulpn | grep -E ':22|:2222' || true
ufw status verbose || true
