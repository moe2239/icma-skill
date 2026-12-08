# Changelog

The skill's version is in `.claude/skills/icma-report/VERSION`. The database is versioned separately by its
release tag (`db-YYYY-MM-DD`); see the [Releases](https://github.com/moe2239/icma-skill/releases) page for
what each database adds. `setup_db.py` checks both on every run and shows the entries below that are newer
than your copy.

## 1.1.0 (2026-12-07)

- Update check: `setup_db.py` now says when a newer skill or database is on GitHub, and what changed.
- Databases carry a version and a schema number; the scripts refuse a database that is too old for them.

## 1.0.0 (2026-12-07)

- First release: the ICMA report skill, the method, the chart rules, and the *innamā l-aʿmāl bi-l-niyyāt*
  example.
