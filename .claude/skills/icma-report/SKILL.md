---
name: icma-report
description: Isnad-cum-matn analysis (ICMA) of a hadith the user names. Finds every chain of it in a local, pre-screened database of over a million hadith reports from works by authors who died up to 460 AH, finds the common link and partial common links, tests the matn against the lines of transmission, dates the earliest version, and writes a single HTML page with an ICMA chart, a step-by-step presentation of how the hadith came to be, a synoptic matn table and the sources. Use when the user asks for an ICMA, isnad analysis, isnad bundle or chart, common link, dating or origin of a hadith, "how did this hadith come about", or gives a hadith (Arabic or English) to analyse.
---

# ICMA report

You produce an isnad-cum-matn analysis of one hadith from the local database, and a web page that shows it.
Everything runs offline with the scripts in `scripts/` (Python 3 standard library only). Do not call any
model API, and do not use web search for the chains: the evidence is the database. Your own knowledge is used
only for the identification of narrators, their death dates and cities, and the scholarly context, and must be
marked as such where it matters.

Read these before the first report in a session:
- `reference/methodology.md`: the method, step by step (what to do and what to watch for);
- `reference/chart_rules.md`: the terms (CL, PCL, dive, spider, seeming CL) and the decision table;
- `reference/workflow.md`: every command, option and file field.

Below, `S` stands for this skill's `scripts/` folder; run the scripts with its full path.

## Steps

1. **Database and updates.** Run `python S/setup_db.py`. It prints the coverage (the date limit and any
   wave still incomplete); it goes into the report. If the database is not installed yet, it exits with the folder
   it would use (100 MB download, 700 MB on disk). Ask the user whether that folder is fine. Then run it again
   with `--yes`, or with `--dir FOLDER` for the folder they name (it is remembered).
   It then checks GitHub for a newer skill or database ("Updates:"). If one is available, tell the user in a
   line or two what is new (the changelog lines or the new database version) and ask whether to update first.
   Do not update without their yes. If they agree: for the skill, run the command it prints; after a
   `git pull` read this SKILL.md and the reference files again, and after a plugin update tell the user to
   restart Claude Code. For the database, run `python S/setup_db.py --force`. A report made with an older database says so through its coverage section.
   If the check could not reach GitHub, carry on without mentioning it.

2. **Pin down the hadith.** From the user's words, establish the Arabic wording and its clauses. If the user
   gives only a topic or an English paraphrase that fits several hadiths, ask which one. Choose a short
   English slug (`niyyat`, `moon_split`) and run `python S/icma.py new SLUG`.

3. **Collect every report** (methodology §1). Search several wordings with `search.py text` (singular and
   plural, with and without prefixes, each clause), check recall with `search.py scan`, and find chains
   whose matn only refers to another wording (مثله، نحوه، بإسناده) with `search.py narrator`. Read the
   candidates and put the ids of those that match the definition into `selection.json` → `include`, with
   `definition` and `searches` (each query and its hit count). Keep partial and late reports too.
   Keep versions that stop at a Companion or a Successor, or reach the Prophet without the Companion
   (mawqūf, maqṭūʿ, mursal), and versions with another Companion: the raising and dive checks need them.

4. **Analyse and clean** (methodology §2–3). Run `python S/icma.py analyse SLUG`. Then:
   - check the "Possibly the same person" pairs and other split names, and add real ones to `merge`;
   - check the identifications of the CL and PCL candidates with `search.py show ID`;
   - add `people` (English name, death AH, city) for the Companion(s), the single strand, the CL, the PCLs and
     the compilers;
   - re-run `analyse` until the tree is clean.

5. **Matn test** (methodology §4). Define 5–10 `elements` that can vary, re-run `analyse`, and read the
   synoptic table line by line. Read the actual matns of each line as well. Decide what the CL's version was,
   which features belong to which PCL, and whether the dive candidates are dives.
   Then read the three checks `analyse` prints (methodology §3 and §4a): the dive candidates (where each joins,
   how late it is, and whether it passes narrators who sit below the CL in other chains); the comparison of
   bundles with another Companion against the bigger bundle (shared narrators, closest line); and the raising
   test (how far the chains in each line go). Say in the write-up what each check showed.

6. **Write `story.json`**: `verdict`, `key_facts`, `sections` (the chains, CL and PCLs, matn test, dives
   or other bundles, conclusion), `slides` (the presentation of how the hadith came to be, generation by
   generation; see the pattern in workflow.md), final `roles`, `dives` and `caveats`. Write for an educated
   reader who is not a specialist: neutral and academic. Give the strongest conclusion the evidence supports
   and the evidence against it. Cite sigla (A3) or report ids for every claim, and give both the Juynboll and
   the Motzki/Görke reading of the CL where they differ.

7. **Render** with `python S/icma.py render SLUG` and fix any names it reports as not found. Open the
   `index.html` it prints in the browser if you can, and give the user the path. Report the CL and its
   date in one or two sentences, and state the coverage.

`examples/niyyat/` in the repository is a finished example (selection.json, story.json, index.html).

## Rules

- **Never invent a chain, a report or a quotation.** Everything shown must come from the database. A claim
  from outside the database (a classical critic's verdict, a death date) is marked as coming from your
  knowledge, or left out when you are not sure.
- Do not judge the hadith by classical grading (ṣaḥīḥ/ḍaʿīf). Include weak and late chains; ICMA needs whole
  bundles.
- One person = one node: merge spelling variants, keep homonyms apart, and explain doubtful identifications.
- Collector-era branching (compilers and their teachers) is not evidence for the early history.
- State the coverage: the hadith-bearing books in Shāmila by authors who died by 460 AH (see `setup_db.py`
  for any wave still incomplete). Later works, books absent from Shāmila and missed chains may add PCLs.
- If the hadith has fewer than about three independent chains, say that ICMA cannot date it, and still render
  the page with what there is.
- Save reports where `icma.py new` puts them: `<clone>/reports/` in a clone of the repository, otherwise
  `icma-reports/` in the current folder. Do not write into the skill folder: a plugin update replaces it.
