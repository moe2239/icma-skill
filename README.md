# ICMA skill for Claude: date a hadith from its chains

A [Claude Code](https://claude.com/claude-code) skill that carries out an **isnad-cum-matn analysis (ICMA)** of
any hadith you name. It searches a pre-screened database of early hadith collections for every chain of that
hadith and finds the **common link** and **partial common links**. It then tests whether the variation in the
text follows the lines of transmission, and dates the earliest version it can. The result is a single web
page with:

- **an ICMA chart**: every chain drawn from the Prophet or Companion at the top to the compilers at the bottom,
  with the common link, partial common links and dives marked;
- **a presentation, "How this hadith came to be"**: a step-by-step walk through the chart, one generation
  at a time;
- **a matn comparison**: a synoptic table of the text's elements, line by line;
- **the sources**: every report with its book, volume/page and a link to the page on shamela.ws;
- **the method and coverage**: what was searched and what the database does and does not contain.

It runs entirely on your computer and needs no API key: all the chains have already been extracted and
screened.

## The database

<!-- stats:start -->
**384,287 hadith reports** with their chains, from **542 books**, with 1,601,133 narrator links (245,148 complete chains, 188,593 attributed to the Prophet ﷺ). Database built 2026-12-07.

| Wave | Works by authors who died by | Books | Pages screened | Reports | Progress |
|---|---|---:|---:|---:|---|
| Wave 1 | 200 AH | 93 | 46,948 / 46,948 | 29,755 | `████████████████████████` 100% ✅ complete |
| Wave 2 | 300 AH | 425 | 358,325 / 358,325 | 353,752 | `████████████████████████` 100% ✅ complete |
| Wave 3 | 400 AH | 569 | 392 / 470,140 | 371 | `░░░░░░░░░░░░░░░░░░░░░░░░` 0% ⏳ pilot only |
| Wave 4 | 460 AH | 300 | 320 / 272,870 | 409 | `░░░░░░░░░░░░░░░░░░░░░░░░` 0% ⏳ pilot only |

**Overall:** `██████████████░░░░░░░░░░░░░░░░░░░░░░░░░░` 35.4% of 1,148,283 pages screened

Reports go into ICMA only when their wave is complete; a report should state the coverage it used.
<!-- stats:end -->

Waves 1 and 2 cover the hadith-bearing works of al-Maktaba al-Shāmila by authors who died by 300 AH,
including the Muwaṭṭaʾ, the Muṣannafs of ʿAbd al-Razzāq and Ibn Abī Shayba, the Musnads of al-Ṭayālisī,
al-Ḥumaydī, Aḥmad and al-Bazzār, the Six Books except al-Nasāʾī (d. 303), and the early zuhd, tafsīr and
history works. Each page was read and every report on it recorded: its chain narrator by narrator (with the
transmission term), its text, and whether it is complete, partial, prophetic, a Companion's or a Successor's
saying. Waves 3 and 4 (al-Nasāʾī, Ibn Khuzayma, Ibn Ḥibbān, al-Ṭabarānī, al-Ḥākim, al-Bayhaqī…) are in
progress and will be released as new versions of the database.

## Install

You need [Claude Code](https://claude.com/claude-code) and Python 3.9 or later (no packages to install).

```bash
git clone https://github.com/moe2239/icma-skill.git
cd icma-skill
python .claude/skills/icma-report/scripts/setup_db.py
```

`setup_db.py` downloads the database once (about 100 MB, about 700 MB unpacked) from this repository's
[Releases](https://github.com/moe2239/icma-skill/releases) into `icma-skill/data/`, and prints the coverage.
The database is stored inside the folder you cloned into, so clone onto the drive where you want it.

To use the skill from any project instead of only inside this folder, copy `.claude/skills/icma-report` to
`~/.claude/skills/`, and set the environment variable `ICMA_DB` to the full path of `hadith_icma.sqlite`.

## Use

Open Claude Code in the `icma-skill` folder and ask for a hadith, in Arabic or English:

```
Make an ICMA report of «إنما الأعمال بالنيات».
Who is the common link of the hadith "whoever lies about me deliberately"?
ICMA chart and presentation for the hadith of the splitting of the moon.
```

Claude then works through the steps in the skill:

1. searches the database for every version of the hadith, including chains that only say «مثله» or «نحوه»;
2. groups the chains into bundles, merges the spellings of one narrator, and checks the key identifications;
3. finds the common link and partial common links, and any dives or spiders;
4. compares the texts line by line (the matn test) and reconstructs the common link's version;
5. writes the analysis and the presentation, and renders `reports/<name>/index.html`.

Open the page in any browser. It is one self-contained file you can also send to someone. In the
presentation, use → and ← or the buttons, and F for full screen. In the chart, pick a bundle, drag to move,
scroll to zoom, and click a narrator to list his chains.

**Example:** [`examples/niyyat/`](examples/niyyat/) is a finished report on «إنما الأعمال بالنيات»: 36
independent chains in 16 works, all through ʿUmar → ʿAlqama → Muḥammad b. Ibrāhīm → **Yaḥyā b. Saʿīd
al-Anṣārī (d. 144)**, the common link. To view it, download `index.html` and open it in a browser.

## Updates

Each time Claude starts a report it runs `setup_db.py`, which also checks this repository for a newer
version of the skill (`.claude/skills/icma-report/VERSION`) or of the database (the latest release). If there is
one, Claude tells you what changed, from [CHANGELOG.md](CHANGELOG.md) or the release, and asks before updating.
You can also check yourself:

```bash
python .claude/skills/icma-report/scripts/check_updates.py   # only checks, changes nothing
git pull                                                      # update the skill
python .claude/skills/icma-report/scripts/setup_db.py --force # download the newest database
```

The check only reads two small files from GitHub. Set `ICMA_NO_UPDATE_CHECK=1` to turn it off.

## What the package includes

```
.claude/skills/icma-report/
  SKILL.md                  what Claude does, step by step, and the rules it follows
  reference/methodology.md  the ICMA method: collecting, cleaning, common links, the matn test, dating, pitfalls
  reference/chart_rules.md  terms (CL, PCL, dive, spider, seeming CL), decision table, charting rules, references
  reference/workflow.md     every command, option and file field
  scripts/setup_db.py       downloads and checks the database
  scripts/check_updates.py  says whether a newer skill or database is on GitHub
  VERSION                   the skill's version
  scripts/search.py         searches the database (phrase, FTS, regex scan, by narrator, full record)
  scripts/icma.py           builds bundles and the CL/PCL analysis, the synoptic table, and the web page
  scripts/template.html     the page: chart, presentation, matn table, sources
  scripts/icmalib.py        shared helpers (database location, Arabic normalization)
examples/niyyat/            a finished report (selection.json, story.json, index.html)
CHANGELOG.md                what changed in each version of the skill
data/                       the database, after setup_db.py (not in git)
reports/                    your reports (not in git)
```

The extraction pipeline, the full Shamela library and the model runs that built the database are not part of
this repository; only the screened result is distributed.

## Method in brief

ICMA (Motzki, Görke, Schoeler, building on Schacht and Juynboll) collects all chains of one report and
overlays them. The **common link** is the earliest narrator from whom the chains branch out to several
students who branch again. If the differences between the texts follow the same branches, the transmission
is likely to be real, and the core shared by all branches can be dated to the common link's lifetime. For
Juynboll the common link is normally the originator of the wording; for Motzki and Görke its earliest
datable collector. ICMA dates a text. It does not prove that the event it describes took place. The full
method, with references, is in [`reference/methodology.md`](.claude/skills/icma-report/reference/methodology.md)
and [`reference/chart_rules.md`](.claude/skills/icma-report/reference/chart_rules.md).

## Limits

- Chains and narrator identifications were extracted automatically from the printed text. They contain
  misreadings and occasional wrong identifications, so the skill checks the identifications its conclusion
  depends on, and every report links to its Shamela page.
- Coverage is limited to the screened waves (see the table above). A missing collection can hide a partial
  common link.
- Death dates and places come from the standard biographical works as known to Claude, and should be checked
  for any conclusion that depends on an exact year.

## Sources

Texts: [al-Maktaba al-Shāmila](https://shamela.ws). The editions used are those in the Shāmila library; each
report links to its page.
