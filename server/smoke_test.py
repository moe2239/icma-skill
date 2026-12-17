"""End-to-end check of a running ICMA connector over plain HTTP (standard library only).

    python smoke_test.py https://icma.m2.quest        # or http://127.0.0.1:8000

Lists the tools, runs a search, analyses and renders the «innamā l-aʿmāl bi-l-niyyāt» example, and fetches
the published page.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "niyyat"
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
           "MCP-Protocol-Version": "2025-06-18", "User-Agent": "icma-smoke-test"}
_id = 0


def rpc(method: str, params: dict | None = None) -> dict:
    global _id
    _id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _id, "method": method, "params": params or {}}).encode()
    req = urllib.request.Request(f"{BASE}/mcp", data=body, headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=200) as r:
        raw = r.read().decode("utf-8")
    if raw.lstrip().startswith("event:") or raw.lstrip().startswith("data:"):
        raw = next(ln[5:] for ln in raw.splitlines() if ln.startswith("data:"))
    msg = json.loads(raw)
    if "error" in msg:
        raise SystemExit(f"{method}: {msg['error']}")
    return msg["result"]


def call(tool: str, **args) -> str:
    t0 = time.time()
    res = rpc("tools/call", {"name": tool, "arguments": args})
    text = "".join(c.get("text", "") for c in res.get("content", []))
    print(f"\n== {tool} ({time.time() - t0:.1f}s){' ERROR' if res.get('isError') else ''}")
    return text


init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                          "clientInfo": {"name": "smoke-test", "version": "1"}})
print("server:", init["serverInfo"], "\ninstructions:", (init.get("instructions") or "")[:80], "…")
tools = rpc("tools/list")["tools"]
print("tools:", ", ".join(t["name"] for t in tools))

print(call("icma_guide")[:120], "…")
print(call("icma_books")[:400])
print(call("icma_search", query="إنما الأعمال بالنيات", limit=5, width=60))
print(call("icma_scan", pattern="هجرته.*دنيا", limit=3, width=60)[:600])
print(call("icma_search", query="نيات", mode="contains", by_book=True)[-300:])
print(call("icma_search", query="ينوي", mode="root", limit=2, width=60)[-400:])
print(call("icma_similar", report_id=15975, limit=5, width=60)[-900:])
groups = call("icma_search", query="إنما الأعمال بالنيات", groups=True, limit=3, width=60)
print(groups)
gid = next((ln.split()[0][1:] for ln in groups.splitlines() if re.match(r"g\d+ ", ln)), None)
if gid:
    print(call("icma_group", group_id=int(gid), ids_only=True, limit=20)[:300])
print(call("icma_narrator", name="يحيى بن سعيد الأنصاري", text="النيات", limit=3, width=60)[:600])
selection = json.loads((EXAMPLE / "selection.json").read_text(encoding="utf-8"))
story = json.loads((EXAMPLE / "story.json").read_text(encoding="utf-8"))
out = call("icma_analyse", selection=selection, max_lines=10)
print(out[:700], f"… ({len(out):,} characters)")
out = call("icma_render", selection=selection, story=story)
print(out)
url = next(ln.split(" ", 1)[1] for ln in out.splitlines() if ln.startswith("Published:"))
rid = next(ln.split(": ", 1)[1] for ln in out.splitlines() if ln.startswith("report_id:"))
key = next(ln.split()[1] for ln in out.splitlines() if ln.startswith("edit_key:"))
print(call("icma_render", selection=selection, story=story, report_id=rid, edit_key=key).splitlines()[0],
      "(update, same link)")
print(call("icma_render", selection=selection, story=story, report_id=rid, edit_key="wrong"), "(wrong key)")
page_url = f"{BASE}/r/{rid}"  # the same page, from the server under test (the public link may not resolve yet)
with urllib.request.urlopen(urllib.request.Request(page_url, headers={"User-Agent": "icma-smoke-test"}),
                            timeout=60) as r:
    page = r.read()
print(f"\nGET {page_url}: {r.status}, {len(page):,} bytes, has chart data: {b'/*__DATA__*/' not in page}")
print(f"public link: {url}")
print(f"test report id: {rid} (on a production server, delete /var/lib/icma/reports/{rid})")
