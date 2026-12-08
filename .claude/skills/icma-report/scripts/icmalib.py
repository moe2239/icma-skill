"""Shared helpers for the ICMA skill: where the database lives, how to open it, Arabic normalization.

Standard library only. The database is looked up in this order:
  1. the ICMA_DB environment variable (full path to hadith_icma.sqlite)
  2. <repo>/data/hadith_icma.sqlite, where <repo> is the clone that contains .claude/skills/icma-report
"""
import html
import os
import re
import sqlite3
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = SKILL_DIR.parent.parent.parent if SKILL_DIR.parent.parent.name == ".claude" else None
DB_NAME = "hadith_icma.sqlite"
DB_SCHEMA = 1  # the database layout these scripts need; raise it when export_skill.py changes the tables
DB_URL = os.environ.get("ICMA_DB_URL",
                        "https://github.com/moe2239/icma-skill/releases/latest/download/hadith_icma.sqlite.xz")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def db_path() -> Path:
    env = os.environ.get("ICMA_DB")
    if env:
        return Path(env).expanduser()
    if REPO_DIR is not None:
        return REPO_DIR / "data" / DB_NAME
    return Path.home() / ".icma" / DB_NAME


def reports_dir() -> Path:
    env = os.environ.get("ICMA_REPORTS")
    if env:
        return Path(env).expanduser()
    return (REPO_DIR or Path.cwd()) / "reports"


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


def normalize_words(text: str) -> str:
    """normalize() plus punctuation removed and spaces collapsed: the form stored in the full-text index."""
    return _SPACES.sub(" ", _NON_WORD.sub(" ", normalize(text))).strip()


PROPHET_NAMES = {normalize_words(n) for n in (
    "رسول الله", "النبي", "رسول الله صلى الله عليه وسلم", "النبي صلى الله عليه وسلم", "محمد رسول الله",
    "النبي ﷺ", "رسول الله ﷺ", "محمد بن عبد الله رسول الله", "رسول الله محمد")}


def is_prophet(name: str) -> bool:
    n = normalize_words(name)
    return n in PROPHET_NAMES or n.startswith("رسول الله") or n.startswith("النبي ")
