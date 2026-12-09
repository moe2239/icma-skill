#!/usr/bin/env bash
# One-time setup of the ICMA connector on a fresh Ubuntu 24.04 server. Run as root:
#   bash setup.sh
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
REPO=https://github.com/moe2239/icma-skill.git

apt-get update -q
apt-get install -y -q git python3-venv ufw curl debian-keyring debian-archive-keyring apt-transport-https gpg

# Caddy (web server with automatic HTTPS) from its official repository
if ! command -v caddy >/dev/null; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -q && apt-get install -y -q caddy
fi

# 1 GB swap: the server has 1 GB of memory
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# firewall: SSH and web only
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable

# code, Python environment, data
id icma >/dev/null 2>&1 || useradd --system --home /var/lib/icma --shell /usr/sbin/nologin icma
[ -d /opt/icma/.git ] || git clone -q "$REPO" /opt/icma
python3 -m venv /opt/icma/venv
/opt/icma/venv/bin/pip install -q --disable-pip-version-check -r /opt/icma/server/requirements.txt
mkdir -p /var/lib/icma && chown -R icma:icma /var/lib/icma
if [ ! -f /var/lib/icma/hadith_icma.sqlite ]; then
  sudo -u icma env ICMA_DB=/var/lib/icma/hadith_icma.sqlite \
    python3 /opt/icma/.claude/skills/icma-report/scripts/setup_db.py --yes --no-check
fi

install -m 644 /opt/icma/server/deploy/icma.service /etc/systemd/system/icma.service
# Caddy: the connector's site lives in its own file; the main Caddyfile only imports it, so other sites on the
# same server (added by hand) are never overwritten.
mkdir -p /etc/caddy/sites
install -m 644 /opt/icma/server/deploy/icma.caddy /etc/caddy/sites/icma.caddy
# a fresh install comes with a sample Caddyfile (a welcome page on port 80): start from an empty one instead
if grep -q "The Caddyfile is an easy way" /etc/caddy/Caddyfile 2>/dev/null; then : > /etc/caddy/Caddyfile; fi
if ! grep -qF 'import /etc/caddy/sites/*.caddy' /etc/caddy/Caddyfile; then
  echo 'import /etc/caddy/sites/*.caddy' >> /etc/caddy/Caddyfile
fi
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
install -m 755 /opt/icma/server/deploy/update.sh /usr/local/bin/icma-update
systemctl daemon-reload
systemctl enable --now icma
systemctl reload caddy || systemctl restart caddy
for i in $(seq 30); do curl -fsS http://127.0.0.1:8000/healthz 2>/dev/null && break; sleep 1; done && echo && echo "ICMA connector running."
