# The ICMA connector

`icma_server.py` serves the skill's database and scripts as a remote MCP server, so Claude Desktop and
claude.ai can use them without installing anything: Settings → Connectors → Add custom connector →
`https://icma.m2.quest/mcp`.

No AI runs here, and no API key is used. The user's own Claude decides what to search, judges the chains and
writes the report. The tools only search, build the chain trees (with the skill's own `search.py` and
`icma.py`) and publish the page at `/r/<id>`.

| Tool | Does |
|---|---|
| `icma_guide`, `icma_reference` | the steps and rules for Claude; the full method texts |
| `icma_search`, `icma_similar`, `icma_scan`, `icma_narrator`, `icma_show`, `icma_books` | search the database |
| `icma_analyse` | bundles, chain trees, CL / PCL / dive candidates, synoptic matn table |
| `icma_render` | builds and publishes the report page; `report_id` and `edit_key` update the same link |

## Running it

On a fresh Ubuntu 24.04 server, as root, with a DNS A record for the domain pointing at it:

```bash
curl -fsSL https://raw.githubusercontent.com/moe2239/icma-skill/main/server/deploy/setup.sh | bash
```

This installs Caddy (HTTPS), a firewall, a 1 GB swap file, the code in `/opt/icma`, the database in
`/var/lib/icma`, and the `icma` service. To use another domain, change it in `deploy/icma.caddy` (installed as `/etc/caddy/sites/icma.caddy`; the main Caddyfile only imports it, so other sites on the server are left alone) and
`ICMA_PUBLIC_URL` in `deploy/icma.service`.

| To | Run on the server |
|---|---|
| deploy new code from GitHub | `icma-update` |
| also install the newest database release | `icma-update db` |
| see the log | `journalctl -u icma -f` |
| check it end to end | `/opt/icma/venv/bin/python /opt/icma/server/smoke_test.py http://127.0.0.1:8000` |

Reports are stored in `/var/lib/icma/reports/<id>/`. The test leaves a report behind; delete it afterwards.

To run it locally: `pip install -r requirements.txt`, then
`ICMA_DB=path/to/hadith_icma.sqlite python icma_server.py` and connect to `http://127.0.0.1:8000/mcp`.
