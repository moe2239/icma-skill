"""ICMA connector: the skill's database and scripts as a remote MCP server for Claude Desktop and claude.ai.

The server does no AI work and needs no API key. Claude, in the user's own chat, decides what to search, judges
the chains and writes the report; the tools below only look things up in the database, build the chain trees and
render the page. They run the skill's own scripts (.claude/skills/icma-report/scripts), so the results are the
same as in Claude Code.

    ICMA_DB=/var/lib/icma/hadith_icma.sqlite ICMA_DATA=/var/lib/icma ICMA_PUBLIC_URL=https://icma.m2.quest \
        python icma_server.py            # listens on 127.0.0.1:8000; MCP endpoint /mcp, reports /r/<id>
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Literal

import uvicorn

import pages
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SKILL = REPO / ".claude" / "skills" / "icma-report"
SCRIPTS = SKILL / "scripts"
DATA = Path(os.environ.get("ICMA_DATA", HERE / "var"))
REPORTS = DATA / "reports"
WORK = DATA / "work"
PUBLIC_URL = os.environ.get("ICMA_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/")
MAX_OUTPUT = 60_000          # characters returned to Claude per call
MAX_JOBS = int(os.environ.get("ICMA_MAX_JOBS", "3"))   # scripts running at once (1 CPU)
CACHE = {"Cache-Control": "public, max-age=300"}
ID_RE = re.compile(r"^[a-z0-9-]{4,40}$")

ENV = dict(os.environ, ICMA_NO_UPDATE_CHECK="1", PYTHONIOENCODING="utf-8")
ENV.setdefault("ICMA_DB", str(DATA / "hadith_icma.sqlite"))
JOBS = asyncio.Semaphore(MAX_JOBS)
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

GUIDE = (HERE / "guide.md").read_text(encoding="utf-8")
REFERENCE = {
    "methodology": SKILL / "reference" / "methodology.md",
    "chart_rules": SKILL / "reference" / "chart_rules.md",
    "files": SKILL / "reference" / "workflow.md",
}

def _coverage() -> str:
    """'about 1,100,000 reports from works by authors who died by 460 AH', from the database's meta table."""
    try:
        import sqlite3
        con = sqlite3.connect(f"file:{Path(ENV['ICMA_DB']).as_posix()}?mode=ro", uri=True)
        meta = {k: json.loads(v) for k, v in con.execute("SELECT k, v FROM meta")}
        con.close()
        last = max(w["max_death"] for w in meta["waves"] if w["pages"] and w["pages_done"] / w["pages"] >= 0.9)
        return f"about {round(meta['reports'], -4):,} reports from works by authors who died by {last} AH"
    except Exception:  # noqa: BLE001
        return "a large set of reports from the early collections"


INSTRUCTIONS = f"""ICMA (isnad-cum-matn analysis) of hadith, on a pre-screened database of {_coverage()}. Before the first report
in a conversation, call `icma_guide`: it gives the steps, the rules and the fields of the selection and story you
will send to `icma_analyse` and `icma_render`. All judgement is yours; the tools only search, build chain trees
and render the page."""

mcp = MCPServer(name="icma", title="ICMA hadith analysis", instructions=INSTRUCTIONS,
                website_url="https://github.com/moe2239/icma-skill", version="1.4.0")


# --- running the skill's scripts ------------------------------------------------------------------------------

async def run(script: str, *args: str, timeout: float = 90) -> str:
    async with JOBS:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(SCRIPTS / script), *args, env=ENV,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return f"Stopped after {timeout:.0f} s. Narrow the search (a more specific phrase or a lower limit)."
    text = out.decode("utf-8", "replace")
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + f"\n… cut at {MAX_OUTPUT:,} characters: use a lower limit or narrower query."
    return text


def common(limit: int, marfu: bool, full_only: bool, max_death: int | None, by_book: bool, ids_only: bool,
           width: int) -> list[str]:
    a = ["--limit", str(max(1, min(limit, 1000))), "--width", str(max(20, min(width, 2000)))]
    if marfu:
        a.append("--marfu")
    if full_only:
        a.append("--full")
    if max_death:
        a += ["--max-death", str(max_death)]
    if by_book:
        a.append("--by-book")
    if ids_only:
        a.append("--ids")
    return a


def tidy(text: str, folder: Path) -> str:
    """Hide server paths in script output."""
    return text.replace(str(folder), "<report>").replace(str(DATA), "<data>")


# --- tools ----------------------------------------------------------------------------------------------------

@mcp.tool(annotations=READ_ONLY)
async def icma_guide() -> str:
    """Read this first. How to make an ICMA report with these tools: the steps, the rules, and the fields of
    `selection` and `story`. Call it once per conversation before searching."""
    return GUIDE


@mcp.tool(annotations=READ_ONLY)
async def icma_reference(part: Literal["methodology", "chart_rules", "files"]) -> str:
    """The full reference texts. `methodology`: the ICMA method step by step (collecting, cleaning, common
    links, the matn test, dating, pitfalls). `chart_rules`: the terms (CL, PCL, dive, spider, seeming CL) and the
    decision table. `files`: every field of selection and story, slide options and the database tables."""
    return REFERENCE[part].read_text(encoding="utf-8")


@mcp.tool(annotations=READ_ONLY)
async def icma_search(query: str, fts: bool = False, field: Literal["matn", "isnad", "narrators", "all"] = "matn",
                      limit: int = 150, marfu: bool = False, full_only: bool = False, max_death: int | None = None,
                      by_book: bool = False, ids_only: bool = False, width: int = 110) -> str:
    """Find reports by their wording. `query` is Arabic; diacritics and letter forms (أإآ/ا, ى/ي, ة/ه) are
    ignored. By default it is a phrase searched in the matn. With `fts=true` it is FTS5 syntax: OR, AND, NOT,
    NEAR(a b, 5), prefix* (e.g. "بالنية OR بالنيات"). `field` searches the isnad, narrator names or all.
    Rows: id | compiler (d.) | book vol/page #no | full/PART ascription | chain, Companion first | matn.
    `by_book` gives counts per book; `ids_only` gives ids to put in selection.include; `max_death` keeps
    compilers who died by that year; `width` is how much matn is shown per row."""
    args = ["text", query, "--in", field, *common(limit, marfu, full_only, max_death, by_book, ids_only, width)]
    if fts:
        args.append("--fts")
    return await run("search.py", *args)


@mcp.tool(annotations=READ_ONLY)
async def icma_scan(pattern: str, limit: int = 150, marfu: bool = False, full_only: bool = False,
                    max_death: int | None = None, ids_only: bool = False, width: int = 110) -> str:
    """Regular-expression scan over every matn (normalized: no diacritics, ا for أإآ, ي for ى, ه for ة).
    Slower (up to a minute) but catches wordings the phrase search misses, e.g. "هجرته.*دنيا". Use it to check
    the recall of icma_search."""
    return await run("search.py", "scan", pattern, *common(limit, marfu, full_only, max_death, False, ids_only, width),
                     timeout=150)


@mcp.tool(annotations=READ_ONLY)
async def icma_narrator(name: str, text: str | None = None, exact: bool = False, limit: int = 150,
                        marfu: bool = False, full_only: bool = False, max_death: int | None = None,
                        ids_only: bool = False, width: int = 110) -> str:
    """Reports whose chain contains this narrator (Arabic name; matches identifications and the name as written).
    `text` also requires a phrase in the matn. Use it to find chains whose matn only refers to another
    wording (مثله، نحوه، بإسناده), and to check identifications."""
    args = ["narrator", name, *common(limit, marfu, full_only, max_death, False, ids_only, width)]
    if text:
        args += ["--text", text]
    if exact:
        args.append("--exact")
    return await run("search.py", *args)


@mcp.tool(annotations=READ_ONLY)
async def icma_show(ids: list[int]) -> str:
    """Full records of reports by id: book, volume/page, Shamela link, whole isnad and matn, and every narrator
    link with its identification and transmission term."""
    if not ids:
        return "Give at least one report id."
    return await run("search.py", "show", *[str(i) for i in ids[:60]])


@mcp.tool(annotations=READ_ONLY)
async def icma_books(query: str = "") -> str:
    """Books in the database whose title or author contains `query` (empty: the coverage of every wave),
    with the author's death date, wave, pages screened and number of reports."""
    if not query.strip():
        return await run("search.py", "stats")
    return await run("search.py", "books", query)


def write_report(folder: Path, selection: dict[str, Any], story: dict[str, Any] | None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "selection.json").write_text(json.dumps(selection, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "story.json").write_text(json.dumps(story or {}, ensure_ascii=False, indent=1), encoding="utf-8")


@mcp.tool(annotations=READ_ONLY)
async def icma_analyse(selection: dict[str, Any], max_lines: int = 120) -> str:
    """Analyse the chosen reports. `selection` is the selection object described in icma_guide (include,
    exclude, merge, people, elements, versions, title_en, title_ar, definition, searches). Returns the bundles,
    the chain trees, CL / PCL candidates, dive candidates and alternative routes, the raising test (marfūʿ /
    mursal / mawqūf / maqṭūʿ per line), other-Companion bundles compared with the bigger ones (possible dives
    that changed the Companion), possible duplicate names, and the synoptic matn table for the elements. Call it again after each change to merge, people or elements."""
    if not selection.get("include"):
        return "selection.include is empty: put the report ids you chose in it."
    folder = WORK / secrets.token_hex(8)
    try:
        write_report(folder, selection, None)
        out = await run("icma.py", "analyse", str(folder), "--max-lines", str(max(20, min(max_lines, 1000))),
                        timeout=120)
        return tidy(out, folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@mcp.tool()
async def icma_render(selection: dict[str, Any], story: dict[str, Any], report_id: str | None = None,
                      edit_key: str | None = None) -> str:
    """Build the report page (ICMA chart, presentation, analysis, matn table, sources) from the final
    `selection` and `story` (fields in icma_guide), and publish it. Returns the link to give the user, an
    edit_key, and any names in the story that were not found in the chart (fix them and render again).
    To correct a report you rendered earlier, pass its report_id and edit_key: the same link is updated."""
    if not selection.get("include"):
        return "selection.include is empty."
    if report_id:
        if not ID_RE.match(report_id) or not (REPORTS / report_id).is_dir():
            return f"Unknown report_id {report_id!r}. Omit it to publish a new report."
        key_file = REPORTS / report_id / ".edit_key"
        if not edit_key or not key_file.exists() or not secrets.compare_digest(key_file.read_text().strip(), edit_key):
            return "Wrong or missing edit_key for this report_id. Omit report_id to publish a new report."
    else:
        report_id = secrets.token_hex(5)
        edit_key = secrets.token_urlsafe(12)
    folder = REPORTS / report_id
    write_report(folder, selection, story)
    (folder / ".edit_key").write_text(edit_key, encoding="utf-8")
    out = await run("icma.py", "render", str(folder), timeout=150)
    if not (folder / "index.html").exists():
        return "The page could not be built:\n" + tidy(out, folder)
    url = f"{PUBLIC_URL}/r/{report_id}"
    lines = [ln for ln in tidy(out, folder).splitlines() if not ln.startswith("wrote ")]
    notes = [ln for ln in lines if re.search(r"not found|warning|unknown", ln, re.I)]
    return "\n".join([
        f"Published: {url}",
        f"report_id: {report_id}",
        f"edit_key: {edit_key}   (pass both to icma_render to update this same page)",
        "Names not found in the chart (fix and render again):" if notes else "All story names were found.",
        *notes,
    ])


# --- web pages -------------------------------------------------------------------------------------------------

@mcp.custom_route("/r/{report_id}", methods=["GET"])
async def report_page(request: Request):
    rid = request.path_params["report_id"]
    page = REPORTS / rid / "index.html"
    if not ID_RE.match(rid) or not page.exists():
        return PlainTextResponse("No such report.", status_code=404)
    return FileResponse(page, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request: Request):
    db = Path(ENV["ICMA_DB"])
    return JSONResponse({"ok": db.exists(), "db_mb": round(db.stat().st_size / 2**20) if db.exists() else 0,
                         "time": int(time.time())})


@mcp.custom_route("/", methods=["GET"])
async def home(request: Request):
    return HTMLResponse(pages.home_page(ENV["ICMA_DB"], f"{PUBLIC_URL}/mcp"), headers=CACHE)


@mcp.custom_route("/method", methods=["GET"])
async def method(request: Request):
    return HTMLResponse(pages.method_page(ENV["ICMA_DB"]), headers=CACHE)


@mcp.custom_route("/books", methods=["GET"])
async def books(request: Request):
    return HTMLResponse(pages.books_page(ENV["ICMA_DB"]), headers=CACHE)


@mcp.custom_route("/books.json", methods=["GET"])
async def books_json(request: Request):
    return JSONResponse(pages.load(ENV["ICMA_DB"])["books"], headers=CACHE)


@mcp.custom_route("/books.csv", methods=["GET"])
async def books_csv(request: Request):
    return PlainTextResponse(pages.books_csv(ENV["ICMA_DB"]), media_type="text/csv; charset=utf-8",
                             headers={**CACHE, "Content-Disposition": 'attachment; filename="icma-books.csv"'})


@mcp.custom_route("/stats.json", methods=["GET"])
async def stats_json(request: Request):
    data = pages.load(ENV["ICMA_DB"])
    return JSONResponse({k: v for k, v in data.items() if k != "books"}, headers=CACHE)


def main() -> None:
    for d in (REPORTS, WORK):
        d.mkdir(parents=True, exist_ok=True)
    if Path(ENV["ICMA_DB"]).exists():
        pages.load(ENV["ICMA_DB"])  # compute the site statistics once, before the first visitor
    # the repository's example reports are published at /r/<folder>, and replaced when the example changes
    for example in sorted((REPO / "examples").glob("*/index.html")):
        live = REPORTS / example.parent.name / "index.html"
        if not live.exists() or live.read_bytes() != example.read_bytes():
            shutil.copytree(example.parent, live.parent, dirs_exist_ok=True)
    app = mcp.streamable_http_app(
        stateless_http=True, json_response=True,
        # Public server behind a reverse proxy: the DNS-rebinding check is for servers on a user's own machine.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    uvicorn.run(app, host=os.environ.get("ICMA_HOST", "127.0.0.1"), port=int(os.environ.get("ICMA_PORT", "8000")),
                proxy_headers=True, forwarded_allow_ips="127.0.0.1")


if __name__ == "__main__":
    main()
