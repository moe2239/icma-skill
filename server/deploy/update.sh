#!/usr/bin/env bash
# Update the ICMA connector. Run as root on the server:
#   icma-update          new code from GitHub (git pull), then restart
#   icma-update db       also download the newest database release
set -euo pipefail
cd /opt/icma
git pull -q --ff-only
/opt/icma/venv/bin/pip install -q --disable-pip-version-check -r server/requirements.txt
install -m 644 server/deploy/icma.service /etc/systemd/system/icma.service
# Caddy: the connector's site lives in its own file; the main Caddyfile only imports it, so other sites on the
# same server (added by hand) are never overwritten.
mkdir -p /etc/caddy/sites
install -m 644 /opt/icma/server/deploy/icma.caddy /etc/caddy/sites/icma.caddy
if ! grep -qF 'import /etc/caddy/sites/*.caddy' /etc/caddy/Caddyfile; then
  echo 'import /etc/caddy/sites/*.caddy' >> /etc/caddy/Caddyfile
fi
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
install -m 755 server/deploy/update.sh /usr/local/bin/icma-update
if [ "${1:-}" = "db" ]; then
  sudo -u icma env ICMA_DB=/var/lib/icma/hadith_icma.sqlite \
    python3 /opt/icma/.claude/skills/icma-report/scripts/setup_db.py --force --no-check
fi
systemctl daemon-reload && systemctl restart icma && systemctl reload caddy
for i in $(seq 30); do curl -fsS http://127.0.0.1:8000/healthz 2>/dev/null && break; sleep 1; done && echo && echo "Updated."
