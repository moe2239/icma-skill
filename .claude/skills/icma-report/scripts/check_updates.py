"""Is there a newer version of this skill or of the database on GitHub?

    python check_updates.py

setup_db.py runs this check after it prints the coverage. It compares:
  - the skill: the VERSION file in this skill folder with the VERSION file on the main branch, and lists the
    CHANGELOG.md entries in between;
  - the database: the `version` in the local database's meta table with the tag of the latest GitHub release.
It only reads from GitHub (5-second timeout) and changes nothing. Offline, it says it could not check.
Set ICMA_NO_UPDATE_CHECK=1 to skip it.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.request

from icmalib import DB_SCHEMA, REPO_DIR, SKILL_DIR, db_path

GITHUB = "moe2239/icma-skill"
MARKETPLACE, PLUGIN = "icma-skill", "icma"  # names in .claude-plugin/marketplace.json and plugin.json
RAW = f"https://raw.githubusercontent.com/{GITHUB}/main"
SKILL_REL = ".claude/skills/icma-report"
TIMEOUT = 5


def fetch(url: str) -> tuple[str, str]:
    """(final URL after redirects, body)."""
    req = urllib.request.Request(url, headers={"User-Agent": "icma-skill"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.geturl(), r.read().decode("utf-8", "replace")


def vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def local_skill_version() -> str:
    f = SKILL_DIR / "VERSION"
    return f.read_text(encoding="utf-8").strip() if f.exists() else "0"


def local_db() -> tuple[str, int] | None:
    """(version, schema) of the installed database, or None if it is not installed."""
    path = db_path()
    if not path.exists():
        return None
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    meta = {k: json.loads(v) for k, v in con.execute("SELECT k, v FROM meta")}
    con.close()
    return meta.get("version") or f"db-{meta['built']}", int(meta.get("schema", 1))


def changes_since(changelog: str, since: str) -> list[str]:
    """CHANGELOG.md lines of the entries newer than `since` (entries start with '## <version>')."""
    out, keep = [], False
    for line in changelog.splitlines():
        m = re.match(r"##\s+v?(\d[\w.]*)", line)
        if m:
            keep = vtuple(m.group(1)) > vtuple(since)
        if keep and line.strip():
            out.append(line)
    return out


def check() -> dict:
    """Compare local and remote versions. Each part is None when it could not be checked."""
    res = {"skill": None, "db": None, "errors": []}
    mine = local_skill_version()
    try:
        _, remote = fetch(f"{RAW}/{SKILL_REL}/VERSION")
        remote = remote.strip()
        res["skill"] = {"local": mine, "remote": remote, "newer": vtuple(remote) > vtuple(mine), "changes": []}
        if res["skill"]["newer"]:
            try:
                res["skill"]["changes"] = changes_since(fetch(f"{RAW}/CHANGELOG.md")[1], mine)
            except Exception:  # noqa: BLE001
                pass
    except Exception as e:  # noqa: BLE001
        res["errors"].append(f"skill: {e}")

    db = local_db()
    try:
        url, _ = fetch(f"https://github.com/{GITHUB}/releases/latest")
        tag = url.rstrip("/").rsplit("/", 1)[-1]
        if not tag.startswith("db-"):
            raise ValueError(f"unexpected release URL {url}")
        res["db"] = {"local": db[0] if db else None, "remote": tag,
                     "newer": db is None or vtuple(tag) > vtuple(db[0])}
    except Exception as e:  # noqa: BLE001
        res["errors"].append(f"database: {e}")
    if db and db[1] < DB_SCHEMA:
        res["db_too_old"] = True
    return res


def report() -> None:
    if os.environ.get("ICMA_NO_UPDATE_CHECK"):
        return
    r = check()
    plugin = "plugins" in SKILL_DIR.parts and ".claude" in SKILL_DIR.parts
    print("\nUpdates:")
    s = r["skill"]
    if s is None:
        print("  skill: could not check (offline?)")
    elif s["newer"]:
        print(f"  SKILL UPDATE AVAILABLE: {s['local']} -> {s['remote']}")
        for line in s["changes"]:
            print(f"    {line}")
        if plugin:
            print(f"    update with: claude plugin marketplace update {MARKETPLACE}"
                  f" && claude plugin update {PLUGIN}@{MARKETPLACE}")
            print("    then restart Claude Code so the new version loads.")
        elif REPO_DIR is not None:
            print(f"    update with: git -C \"{REPO_DIR}\" pull")
            print("    then read SKILL.md again: the steps may have changed.")
        else:
            print(f"    update by downloading https://github.com/{GITHUB} and replacing the folder {SKILL_DIR}")
            print("    then read SKILL.md again: the steps may have changed.")
    else:
        print(f"  skill {s['local']}: up to date")
    d = r["db"]
    if d is None:
        print("  database: could not check (offline?)")
    elif d["newer"]:
        print(f"  DATABASE UPDATE AVAILABLE: {d['local']} -> {d['remote']}"
              f"  (see https://github.com/{GITHUB}/releases/latest)")
        print("    update with: python setup_db.py --force   (downloads about 100 MB)")
    else:
        print(f"  database {d['local']}: up to date")
    if r.get("db_too_old"):
        print("  THE INSTALLED DATABASE IS TOO OLD FOR THIS SKILL VERSION: run python setup_db.py --force")


if __name__ == "__main__":
    report()
