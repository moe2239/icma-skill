"""Download the screened hadith database (once) and check it.

    python setup_db.py              # print coverage; if not installed, say where it would go and ask
    python setup_db.py --yes        # install to the default folder without asking
    python setup_db.py --dir FOLDER # install to FOLDER, and remember it (in ~/.icma/location.txt)
    python setup_db.py --force      # download again (e.g. after a new wave was released)
    python setup_db.py --from FILE.sqlite.xz   # install from a file you already downloaded
    python setup_db.py --no-check   # skip the check for a newer skill or database on GitHub

About 100 MB to download and 700 MB once unpacked. Where it goes: see icmalib.db_path().
"""
import argparse
import json
import lzma
import shutil
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

from check_updates import report as check_updates
from icmalib import DB_NAME, DB_URL, LOCATION_FILE, db_path


def progress(done: int, total: int, t0: float) -> None:
    mb = done / 2**20
    rate = mb / max(time.time() - t0, 0.1)
    if total:
        pct = done / total
        bar = "#" * int(pct * 30)
        print(f"\r  [{bar:<30}] {pct:5.1%}  {mb:,.0f}/{total / 2**20:,.0f} MB  {rate:,.1f} MB/s", end="", flush=True)
    else:
        print(f"\r  {mb:,.0f} MB  {rate:,.1f} MB/s", end="", flush=True)


def install(src, dest: Path, total: int = 0) -> None:
    part = dest.with_suffix(".part")
    t0, done = time.time(), 0

    class Counting:
        def __init__(self, f):
            self.f = f

        def read(self, n=-1):
            nonlocal done
            b = self.f.read(n)
            done += len(b)
            progress(done, total, t0)
            return b

    with lzma.open(Counting(src)) as unpacked, open(part, "wb") as out:
        shutil.copyfileobj(unpacked, out, 8 * 2**20)
    print()
    part.replace(dest)


def coverage(dest: Path) -> None:
    con = sqlite3.connect(f"file:{dest.as_posix()}?mode=ro", uri=True)
    meta = {k: json.loads(v) for k, v in con.execute("SELECT k, v FROM meta")}
    version = meta.get("version") or f"db-{meta['built']}"
    print(f"\nDatabase: {dest}  ({version}, built {meta['built']})")
    print(f"Reports: {meta['reports']:,}  (full chains {meta['full_isnad']:,}, marfu {meta['marfu']:,})"
          f"  from {meta['books_with_reports']:,} books")
    for w in meta["waves"]:
        pct = w["pages_done"] / w["pages"] if w["pages"] else 0
        state = "complete" if w["complete"] else f"{pct:.1%} screened"
        print(f"  {w['label']} (authors d. <= {w['max_death']} AH): {w['reports']:>8,} reports  {state}")
    con.execute("SELECT count(*) FROM report_fts WHERE report_fts MATCH 'الاعمال'").fetchone()
    print("Full-text index: OK")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--from", dest="src", help="a local hadith_icma.sqlite.xz")
    ap.add_argument("--no-check", action="store_true", help="do not look for updates on GitHub")
    ap.add_argument("--dir", help="folder for the database; remembered for later runs")
    ap.add_argument("--yes", "-y", action="store_true", help="install to the default folder without asking")
    a = ap.parse_args()
    if a.dir:
        folder = Path(a.dir).expanduser().resolve()
        LOCATION_FILE.parent.mkdir(parents=True, exist_ok=True)
        LOCATION_FILE.write_text(str(folder), encoding="utf-8")
        print(f"Database folder set to {folder} (remembered in {LOCATION_FILE})")
    dest = db_path()
    if not dest.exists() and not (a.dir or a.yes or a.src):
        if not sys.stdin.isatty():
            # Run by Claude: let the user decide where 700 MB go.
            print(f"The hadith database is not installed yet. It is about 100 MB to download and 700 MB on disk."
                  f"\nDefault folder: {dest.parent}"
                  f"\nAsk the user whether that folder is fine, then run this again with --yes, or with --dir FOLDER.")
            sys.exit(2)
        answer = input(f"Install the database (100 MB download, 700 MB on disk) to {dest.parent}?"
                       f"\nPress Enter for yes, or type another folder: ").strip().strip('"')
        if answer.lower() in ("n", "no"):
            sys.exit("Not installed.")
        if answer and answer.lower() not in ("y", "yes"):
            folder = Path(answer).expanduser().resolve()
            LOCATION_FILE.parent.mkdir(parents=True, exist_ok=True)
            LOCATION_FILE.write_text(str(folder), encoding="utf-8")
            dest = folder / DB_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not a.force and not a.src:
        coverage(dest)
        if not a.no_check:
            check_updates()
        return
    if a.src:
        print(f"Unpacking {a.src} -> {dest}")
        with open(a.src, "rb") as f:
            install(f, dest, Path(a.src).stat().st_size)
    else:
        print(f"Downloading {DB_URL}\n         -> {dest}")
        req = urllib.request.Request(DB_URL, headers={"User-Agent": "icma-skill"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                install(r, dest, int(r.headers.get("Content-Length") or 0))
        except Exception as e:  # noqa: BLE001
            sys.exit(f"\nDownload failed: {e}\nDownload the .xz from the repository's Releases page and run:"
                     f"\n  python setup_db.py --from PATH_TO/hadith_icma.sqlite.xz")
    coverage(dest)
    if not a.no_check:
        check_updates()


if __name__ == "__main__":
    main()
