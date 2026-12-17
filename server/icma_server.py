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
    """'about 1,240,000 reports from every work by authors who died by 460 AH and the books with chains by authors
    who died by 500 AH', from the database's meta table."""
    try:
        import sqlite3
        con = sqlite3.connect(f"file:{Path(ENV['ICMA_DB']).as_posix()}?mode=ro", uri=True)
        meta = {k: json.loads(v) for k, v in con.execute("SELECT k, v FROM meta")}
        con.close()
        last = max(w["max_death"] for w in meta["waves"] if w["pages"] and w["pages_done"] / w["pages"] >= 0.9)
        full = min(meta.get("all_books_until", last), last)
        tail = f" and the books with chains by authors who died by {last} AH" if last > full else ""
        return f"about {round(meta['reports'], -4):,} reports from every work by authors who died by {full} AH{tail}"
    except Exception:  # noqa: BLE001
        return "a large set of reports from the early collections"


INSTRUCTIONS = f"""ICMA (isnad-cum-matn analysis) of hadith, on a pre-screened database of {_coverage()}. Before the first report
in a conversation, call `icma_guide`: it gives the steps, the rules and the fields of the selection and story you
will send to `icma_analyse` and `icma_render`. All judgement is yours; the tools only search, build chain trees
and render the page."""

mcp = MCPServer(name="icma", title="ICMA hadith analysis", instructions=INSTRUCTIONS,
                website_url="https://github.com/moe2239/icma-skill", version="1.8.0")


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


def common(limit: int, offset: int, marfu: bool, full_only: bool, max_death: int | None, by_book: bool,
           groups: bool, ids_only: bool, include_all: bool, width: int) -> list[str]:
    cap = 20000 if ids_only else 1000
    a = ["--limit", str(max(1, min(limit, cap))), "--offset", str(max(0, offset)),
         "--width", str(max(20, min(width, 2000)))]
    for flag, on in (("--marfu", marfu), ("--full", full_only), ("--by-book", by_book), ("--groups", groups),
                     ("--ids", ids_only), ("--all", include_all)):
        if on:
            a.append(flag)
    if max_death:
        a += ["--max-death", str(max_death)]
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
async def icma_search(query: str, mode: Literal["phrase", "root", "exact", "fts", "contains"] = "phrase",
                      field: Literal["matn", "isnad", "narrators", "all"] = "matn", limit: int = 300, offset: int = 0,
                      marfu: bool = False, full_only: bool = False, max_death: int | None = None,
                      by_book: bool = False, groups: bool = False, ids_only: bool = False,
                      include_all: bool = False, width: int = 110, fts: bool = False) -> str:
    """Find reports by their wording. `query` is Arabic; diacritics and letter forms (أإآ/ا, ى/ي, ة/ه) are
    ignored. Modes:
    - `phrase` (default): the words in this order, with their prefixes ignored, so بالنيات, النيات, للنيات and
      نيات match one another (و ف ب ك ل ال are stripped on both sides);
    - `root`: the words in this order, each matched by its root, so نوى, ينوي, نية and النيات match one another,
      and so do singular and plural and other verb forms. Wider than `phrase`: use it for recall, then read;
    - `exact`: the words exactly as written;
    - `fts`: FTS5 syntax on the prefix-free words: OR, AND, NOT, NEAR(a b, 5), prefix* ("نيه OR نيات");
    - `contains`: a string of 3+ letters anywhere in the matn, inside words too (fast substring search).
    `fts=true` with `mode="root"` gives FTS5 syntax on roots. To gather the versions of a hadith you have
    already found, use icma_similar.
    `field` searches the isnad, narrator names or all (phrase/exact/fts only). `groups=true` shows the
    same-hadith groups the matches fall into (read one with icma_group). `max_death` keeps reports written
    down by that year.
    Every result ends with the TOTAL number of matches, however many rows were shown. For a hadith with hundreds
    of reports: get the overview first (`by_book=true` or `groups=true` count ALL matches), take the ids with
    `ids_only=true` (up to 20,000 per call), and read rows page by page with `offset`. Modern collections and
    secondary editions are left out unless `include_all=true` (the footer says how many).
    Rows: id | compiler (d.; and who really wrote it down, when that differs) | book vol/page #no |
    full/PART ascription | g<same-hadith group> | chain, Companion first | matn."""
    by_root = mode == "root"
    if fts:
        mode = "fts"
    if mode == "contains":
        args = ["contains", query]
    else:
        args = ["text", query, "--in", field] + (["--fts"] if mode == "fts" else []) + \
               (["--exact"] if mode == "exact" else []) + (["--root"] if by_root else [])
    args += common(limit, offset, marfu, full_only, max_death, by_book, groups, ids_only, include_all, width)
    return await run("search.py", *args)



@mcp.tool(annotations=READ_ONLY)
async def icma_scan(pattern: str, limit: int = 300, offset: int = 0, marfu: bool = False, full_only: bool = False,
                    max_death: int | None = None, by_book: bool = False, groups: bool = False,
                    ids_only: bool = False, include_all: bool = False, width: int = 110) -> str:
    """Regular-expression scan over every matn (normalized: no diacritics, ا for أإآ, ي for ى, ه for ة), e.g.
    "هجرته.*دنيا". A plain run of 3+ letters in the pattern is looked up in the substring index first, so most
    scans take a second; a pattern without one reads every matn (up to a minute). Use it to check the recall
    of icma_search. Same paging and overview options as icma_search."""
    return await run("search.py", "scan", pattern, *common(limit, offset, marfu, full_only, max_death, by_book,
                                                            groups, ids_only, include_all, width), timeout=150)


@mcp.tool(annotations=READ_ONLY)
async def icma_similar(report_id: int | None = None, text: str | None = None,
                       min_grade: Literal["A", "B", "M", "?"] = "?", limit: int = 300, offset: int = 0,
                       marfu: bool = False, full_only: bool = False, max_death: int | None = None,
                       ids_only: bool = False, include_all: bool = False, width: int = 110) -> str:
    """Reports that carry the same hadith as one report (`report_id`) or as a matn you give (`text`), ranked,
    whatever group they are in and also when reworded or abridged. The matns are compared by their rare roots:
    how much of the shorter one is found in the other in the same order (`ordered`), how much the two share in
    all (`overlap`), and how many narrators the chains share (`n`). A short text made of common words is
    compared by all its words. Grades: A same wording; B same hadith, reworded, abridged or an excerpt;
    M near in meaning; ? possible. The footer lists the same-hadith groups the A and B rows fall into: a hadith
    is often split over several groups, and this is the quick way to find them all.
    M rows come from a general language model, not from shared roots: it put the two matns close when the
    database was built (`m`: how close, 1.00 = the same text). That is how a version in quite other words is
    found, but the model also puts other hadiths on the same point close, so an M row is a lead to read, never
    a match to take unread. M rows are listed when you start from a `report_id`, or from a `text` that some
    report has word for word.
    Use it after a search has found one or two good versions: run it on a long version and on a short one, and
    on each distinct wording. The grade is a pointer, not a verdict: read B, M and ? rows before you include
    them; `min_grade="B"` leaves M and ? out. It does not find chains whose matn only says مثله / نحوه
    (icma_narrator does).
    Rows: grade ordered/overlap n<shared narrators> m<meaning> | id | compiler | book | ascription | group |
    chain | matn."""
    if report_id is None and not text:
        return "Give report_id or text."
    args = ["similar"] + ([str(report_id)] if report_id is not None else ["--text", text]) + ["--min", min_grade]
    return await run("search.py", *args, *common(limit, offset, marfu, full_only, max_death, False, False,
                                                 ids_only, include_all, width))


@mcp.tool(annotations=READ_ONLY)
async def icma_group(group_id: int, limit: int = 300, offset: int = 0, marfu: bool = False,
                     full_only: bool = False, max_death: int | None = None, by_book: bool = False,
                     ids_only: bool = False, include_all: bool = False, width: int = 110) -> str:
    """Every report of one same-hadith group (the g-number in search rows, or from groups=true): the reports
    across the whole database whose matn matches the group's commonest wording, by rare roots and by meaning,
    with the chains whose matn only refers to another wording (مثله، نحوه). A quick way to collect a hadith
    with hundreds of reports. A hadith with several distinct wordings is several groups (icma_similar names
    them); still read the edges (another hadith built on the same key phrase can be in the group)."""
    return await run("search.py", "group", str(group_id), *common(limit, offset, marfu, full_only, max_death,
                                                                   by_book, False, ids_only, include_all, width))


@mcp.tool(annotations=READ_ONLY)
async def icma_narrator(name: str = "", person: int | None = None, text: str | None = None, exact: bool = False,
                        limit: int = 300, offset: int = 0, marfu: bool = False, full_only: bool = False,
                        max_death: int | None = None, by_book: bool = False, ids_only: bool = False,
                        include_all: bool = False, width: int = 110) -> str:
    """Reports whose chain contains this narrator: an Arabic `name` (matches the name as identified and as
    written), or `person`, a Tahdhib al-Kamal person id from icma_show or icma_analyse (every spelling of that
    person). `text` also requires a phrase in the matn. Use it to find chains whose matn only refers to another
    wording (مثله، نحوه، بإسناده), and to check identifications."""
    args = ["narrator"] + ([name] if name else []) + (["--person", str(person)] if person else [])
    if text:
        args += ["--text", text]
    if exact:
        args.append("--exact")
    args += common(limit, offset, marfu, full_only, max_death, by_book, False, ids_only, include_all, width)
    return await run("search.py", *args)


@mcp.tool(annotations=READ_ONLY)
async def icma_show(ids: list[int]) -> str:
    """Full records of reports by id: book, volume/page, Shamela link, whole isnad and matn, its same-hadith
    group, whether it is quoted from an earlier book or repeated, who wrote it down when that is not the author,
    and every narrator with its identification (Tahdhib al-Kamal person, death, grade, how it was identified),
    transmission term, and a warning where two neighbours are not in each other's teacher/student lists."""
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
    versions = pages.report_versions(REPORTS, rid)
    if not versions:
        return FileResponse(page, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})
    # several versions of this report are kept: put a version selector at the top of the page
    text = page.read_text(encoding="utf-8")
    bar = pages.version_bar(versions, rid)
    text = re.sub(r"<body[^>]*>", lambda m: m.group(0) + "\n" + bar, text, count=1)
    return HTMLResponse(text, headers={"Cache-Control": "no-cache"})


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


@mcp.custom_route("/changelog", methods=["GET"])
async def changelog(request: Request):
    return HTMLResponse(pages.changelog_page(), headers=CACHE)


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
    # the repository's example reports are published at /r/<folder> and refreshed on every start; older versions
    # of an example are kept as <folder>-YYYY-MM-DD and offered in a version selector on the page
    for example in sorted((REPO / "examples").glob("*/index.html")):
        shutil.copytree(example.parent, REPORTS / example.parent.name, dirs_exist_ok=True)
    app = mcp.streamable_http_app(
        stateless_http=True, json_response=True,
        # Public server behind a reverse proxy: the DNS-rebinding check is for servers on a user's own machine.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    uvicorn.run(app, host=os.environ.get("ICMA_HOST", "127.0.0.1"), port=int(os.environ.get("ICMA_PORT", "8000")),
                proxy_headers=True, forwarded_allow_ips="127.0.0.1")


if __name__ == "__main__":
    main()
