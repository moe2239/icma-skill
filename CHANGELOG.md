# Changelog

The skill's version is in `.claude/skills/icma-report/VERSION`. The database is versioned separately by its
release tag (`db-YYYY-MM-DD`); see the [Releases](https://github.com/moe2239/icma-skill/releases) page for
what each database adds. `setup_db.py` checks both on every run and shows the entries below that are newer
than your copy.

## 1.4.0 (2026-12-10)

- **Raising test (rafʿ).** Every chain gets a form: marfūʿ, mursal, mawqūf or maqṭūʿ. `analyse` counts the forms
  per line below the common link and says what the pattern means: attribution to the Prophet in several
  independent lines goes back at least to the CL; in one line only, it was probably raised there. Report pages
  show the table and a Form column in the matn comparison.
- **Short chains stay in the tree.** A group whose earliest narrator has a teacher in a bigger bundle's chains
  (a chain stopping at a Companion or Successor, or a mursal that skips the link above) is put into that
  bundle instead of a bundle of its own, unless it has its own common link or is listed in the new
  `selection.separate`. Mursal links are drawn dotted from the Prophet.
- **Dives.** Dive candidates are now only single strands, each with where it joins, how late it is, whether it
  fans out without branching again, and whether it passes a narrator who sits below the CL in other chains
  (a swapped teacher or a dropped link). Routes that avoid the CL and branch again are listed separately, as a
  possible second CL.
- **Dives that change the Companion.** Each smaller bundle is compared with the bigger ones: shared narrators
  (at, above or below the CL) and, for each chain, the line whose wording it is closest to.
- Method: new section 4a on raising and backward growth; the /method page explains both checks.

## 1.3.2 (2026-12-09)

- Database `db-2026-12-09.2`: all four waves fully screened (1,114,424 reports).
- Presentation: a zoomed slide frames the highlighted narrators and the chains below them, so large bundles stay
  readable.
- The example report (actions by intentions) was redone on the full database; the earlier version stays at
  icma.m2.quest/r/niyyat-2026-12-07.

## 1.3.1 (2026-12-09)

- Method text: coverage is now described as every hadith-bearing book in Shāmila by authors who died by 460 AH,
  with later works, books missing from Shāmila and missed chains named as what can still add a PCL.
- Report pages link to the method, explained for readers, at icma.m2.quest/method.

## 1.3.0 (2026-12-09)

- New database: Waves 3 and 4 screened (authors who died by 460 AH), over a million reports.
- Report pages: the coverage note follows the database (waves at least 90% screened count as covered) and links
  to the list of screened books at icma.m2.quest/books.
- Connector site: a homepage with statistics and a chart of where the reports come from, and a searchable table
  of every book.

## 1.2.0 (2026-12-07)

- Install as a Claude Code plugin: paste the repository link into Claude Code and ask it to install the skill.
- The database location is asked for on first use, and `setup_db.py --dir FOLDER` keeps it on any drive.
- Outside a clone of the repository, reports are saved in `icma-reports/` in the current folder.

## 1.1.0 (2026-12-07)

- Update check: `setup_db.py` now says when a newer skill or database is on GitHub, and what changed.
- Databases carry a version and a schema number; the scripts refuse a database that is too old for them.

## 1.0.0 (2026-12-07)

- First release: the ICMA report skill, the method, the chart rules, and the *innamā l-aʿmāl bi-l-niyyāt*
  example.
