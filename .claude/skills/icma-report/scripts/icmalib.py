"""Shared helpers for the ICMA skill: where the database lives, how to open it, Arabic normalization.

Standard library only. The skill can be used three ways: from a git clone of the repository, installed as a
Claude Code plugin, or copied to ~/.claude/skills/. The database is looked up in this order:
  1. the ICMA_DB environment variable (full path to hadith_icma.sqlite);
  2. the folder chosen with `setup_db.py --dir`, remembered in ~/.icma/location.txt;
  3. in a git clone: <clone>/data/hadith_icma.sqlite;
  4. otherwise (plugin or copied skill, whose files are replaced on update): ~/.icma/hadith_icma.sqlite.
"""
from __future__ import annotations

import html
import os
import re
import sqlite3
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
_ROOT = SKILL_DIR.parent.parent.parent if SKILL_DIR.parent.parent.name == ".claude" else None
# A clone of the repository (not the plugin cache under ~/.claude, and not ~/.claude/skills itself).
REPO_DIR = _ROOT if _ROOT and (_ROOT / ".git").exists() and ".claude" not in _ROOT.parts else None
HOME = Path.home() / ".icma"
LOCATION_FILE = HOME / "location.txt"
DB_NAME = "hadith_icma.sqlite"
DB_SCHEMA = 2  # the database layout these scripts need; raise it when export_skill.py changes the tables
DB_URL = os.environ.get("ICMA_DB_URL",
                        "https://github.com/moe2239/icma-skill/releases/latest/download/hadith_icma.sqlite.xz")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def db_path() -> Path:
    env = os.environ.get("ICMA_DB")
    if env:
        return Path(env).expanduser()
    if LOCATION_FILE.exists():
        chosen = LOCATION_FILE.read_text(encoding="utf-8").strip()
        if chosen:
            return Path(chosen) / DB_NAME
    if REPO_DIR is not None:
        return REPO_DIR / "data" / DB_NAME
    return HOME / DB_NAME


def reports_dir() -> Path:
    """<clone>/reports in a clone; otherwise icma-reports/ in the folder Claude Code was started in."""
    env = os.environ.get("ICMA_REPORTS")
    if env:
        return Path(env).expanduser()
    return REPO_DIR / "reports" if REPO_DIR is not None else Path.cwd() / "icma-reports"


def connect() -> sqlite3.Connection:
    path = db_path()
    if not path.exists():
        sys.exit(f"Database not found at {path}.\nRun: python {SKILL_DIR / 'scripts' / 'setup_db.py'}")
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT v FROM meta WHERE k='schema'").fetchone()
    if (int(row[0]) if row else 1) < DB_SCHEMA:
        sys.exit(f"The database at {path} is older than this version of the skill needs."
                 f"\nRun: python {SKILL_DIR / 'scripts' / 'setup_db.py'} --force")
    return con


# --- Arabic normalization: identical to the code that built the index -------------------------------------

_TAGS = re.compile(r"<[^>]+>")
_DIACRITICS = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_LETTERS = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ٲ": "ا", "ٳ": "ا",
    "ى": "ي", "ئ": "ي", "ی": "ي",
    "ؤ": "و",
    "ة": "ه",
    "ک": "ك",
})
_NON_WORD = re.compile(r"[^\w\s]")
_SPACES = re.compile(r"\s+")


def strip_html(text: str) -> str:
    if not text:
        return ""
    return html.unescape(_TAGS.sub("", text.replace("<br>", "\n"))).strip()


def normalize(text: str) -> str:
    """No diacritics or tatweel; one form of alif, ya, ta marbuta."""
    if not text:
        return ""
    return _DIACRITICS.sub("", text).translate(_LETTERS)


_WORDS_TABLE: dict[int, str | None] = {}


def _words_table() -> dict[int, str | None]:
    """One str.translate table doing all of normalize_words() except collapsing spaces: diacritics and tatweel
    deleted, letter forms unified, every other non-word character (punctuation, brackets…) turned into a space.
    Built once, for the Basic Multilingual Plane."""
    if not _WORDS_TABLE:
        table: dict[int, str | None] = dict(_LETTERS)
        for cp in range(0x10000):
            if 0xD800 <= cp < 0xE000 or cp in table:
                continue
            ch = chr(cp)
            if _DIACRITICS.match(ch):
                table[cp] = None
            elif _NON_WORD.match(ch):
                table[cp] = " "
        _WORDS_TABLE.update(table)
    return _WORDS_TABLE


def normalize_words(text: str) -> str:
    """normalize() plus punctuation removed and spaces collapsed: the form stored in the full-text index.
    Same result as _SPACES.sub(" ", _NON_WORD.sub(" ", normalize(text))).strip(), about 2.7 times faster
    (it matters for search.py scan, which normalizes every matn)."""
    if not text:
        return ""
    return " ".join(text.translate(_words_table()).split())


def light_words(con: sqlite3.Connection, words: str) -> str:
    """The words without their prefixes (و ف ب ك ل ال), as the light index stores them: بالنيات -> نيات.
    Uses the database's light_map, built from the corpus itself, so query and index always agree."""
    out = []
    for w in words.split():
        row = con.execute("SELECT light FROM light_map WHERE word = ?", (w,)).fetchone()
        out.append(row[0] if row else w)
    return " ".join(out)


def has_roots(con: sqlite3.Connection) -> bool:
    """The root index came with database db-2026-12-17."""
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = 'root_map'").fetchone() is not None


def need_roots(con: sqlite3.Connection) -> None:
    if not has_roots(con):
        sys.exit("This search needs the root index, which your database does not have yet."
                 f"\nRun: python {SKILL_DIR / 'scripts' / 'setup_db.py'} --force")


def has_near(con: sqlite3.Connection) -> bool:
    """The neighbours by meaning (table near, column report.wording) are in databases from db-2026-12-17.2 on."""
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = 'near'").fetchone() is not None


def root_words(con: sqlite3.Connection, words: str) -> str:
    """The words as roots, as the root index stores them: بالنيات -> نوي, ينوي -> نوي. A word without a known
    root keeps its prefix-free form. Uses the database's root_map, so query and index always agree."""
    out = []
    for w in words.split():
        row = con.execute("SELECT root FROM root_map WHERE word = ?", (w,)).fetchone()
        out.append(row[0] if row else w)
    return " ".join(out)


PROPHET_NAMES = {normalize_words(n) for n in (
    "رسول الله", "النبي", "رسول الله صلى الله عليه وسلم", "النبي صلى الله عليه وسلم", "محمد رسول الله",
    "النبي ﷺ", "رسول الله ﷺ", "محمد بن عبد الله رسول الله", "رسول الله محمد")}


def is_prophet(name: str) -> bool:
    n = normalize_words(name)
    return n in PROPHET_NAMES or n.startswith("رسول الله") or n.startswith("النبي ")
