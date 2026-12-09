<div align="center">

# ICMA Skill for Claude

**Trace any hadith back to the person who first spread it, in one prompt.**

An isnad-cum-matn analysis (ICMA) skill for [Claude Code](https://claude.com/claude-code), built on a
pre-screened database of the early hadith collections.

<!-- badges:start -->
![hadith reports: 1,114,424](docs/badges/reports.svg) ![waves: 4 of 4 complete](docs/badges/waves.svg) ![Python: 3.9+](docs/badges/python.svg) ![API key: not needed](docs/badges/api.svg)
<!-- badges:end -->

[![YouTube: MuhammadfromGOD](https://img.shields.io/badge/YouTube-MuhammadfromGOD-ff0000?logo=youtube&logoColor=white)](https://www.youtube.com/@MuhammadfromGOD)
[![Code: MIT](https://img.shields.io/badge/code-MIT-blue)](LICENSE) [![Data: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-lightgrey)](LICENSE-DATA.md)

<img src="docs/presentation.png" alt="Presentation slide: Yaḥyā b. Saʿīd as the common link of «إنما الأعمال بالنيات»" width="860">

</div>

## What you get

Name a hadith, in Arabic or English, and Claude builds a single web page with:

| | |
|---|---|
| 🕸️ **ICMA chart** | every chain from the Prophet ﷺ down to the compilers, with the common link and partial common links marked |
| 🎞️ **How this hadith came to be** | a step-by-step presentation, one generation at a time |
| 📝 **Matn comparison** | the wordings compared line by line, to test the chains |
| 📚 **Sources** | every report, linked to its page on shamela.ws |

Everything runs on your computer. There is no API key to set up: the chains are already extracted and checked.

## The database

<!-- stats:start -->
**1,114,424** hadith reports · **719,228** complete chains · **1,290** books · updated 2026-12-09

| Wave | Authors who died by | Progress | Reports |
|:---:|:---:|---|---:|
| 1 | 200 AH | `████████████████████` 100% ✅ | 29,755 |
| 2 | 300 AH | `████████████████████` 100% ✅ | 353,752 |
| 3 | 400 AH | `████████████████████` 100% ✅ | 493,418 |
| 4 | 460 AH | `████████████████████` 100% ✅ | 237,499 |

**Overall** `████████████████████` 100% of 1,148,283 pages screened
<!-- stats:end -->

Waves 1–2 include the Muwaṭṭaʾ, the Muṣannafs, the Musnads of al-Ṭayālisī, al-Ḥumaydī and Aḥmad, and five of
the Six Books. Waves 3–4 add al-Nasāʾī, Ibn Khuzayma, Ibn Ḥibbān, al-Ṭabarānī, al-Dāraquṭnī, al-Ḥākim,
al-Bayhaqī and the other works of authors who died by 460 AH. Every book and how much of it was screened:
**[icma.m2.quest/books](https://icma.m2.quest/books)**.

## Use it in Claude Desktop or claude.ai (nothing to install)

1. Open **Settings → Connectors** and choose **Add custom connector**.
2. Name it **ICMA** and paste this address:

   ```
   https://icma.m2.quest/mcp
   ```
3. Ask: *Make an ICMA report of «إنما الأعمال بالنيات».*

Claude searches the database, works out the chains and replies with a link to your report page. The server
only searches and builds the page. Claude does the analysis in your own chat, so the connector needs no
account or key. Report pages are public to anyone with the link.

## Use it in Claude Code (offline)

Paste this into Claude Code:

```
Install the skill from https://github.com/moe2239/icma-skill
```

Or run the two commands yourself (in Claude Code, type them with a `/` in front):

```bash
claude plugin marketplace add moe2239/icma-skill
claude plugin install icma@icma-skill
```

> **Claude Code:** to install this for the user, run the two commands above, then ask them to restart Claude
> Code. The database is downloaded later, on first use, after asking the user where to keep it.

On first use Claude asks where to keep the database (100 MB download, 700 MB on disk). You need Python 3.9 or
later. Everything then runs on your computer, without the connector.

<details>
<summary>Or clone the repository</summary>

```bash
git clone https://github.com/moe2239/icma-skill.git
cd icma-skill
python .claude/skills/icma-report/scripts/setup_db.py
```

Open Claude Code in the folder. The database goes to `icma-skill/data/` and reports go to `icma-skill/reports/`.
</details>

**See an example:** [the report on «إنما الأعمال بالنيات»](https://icma.m2.quest/r/niyyat) has 36 independent chains in 16 works, all passing
through **Yaḥyā b. Saʿīd al-Anṣārī (d. 144 AH)**, the common link.

<img src="docs/report.png" alt="Report page: overview and key facts" width="860">

## Updates

Claude checks for a newer skill or database each time it starts a report, tells you what changed, and asks
before updating. By hand: `claude plugin marketplace update icma-skill` and then `claude plugin update
icma@icma-skill` (or `git pull` in a clone) for the skill, and `setup_db.py --force` for the database.
[CHANGELOG](CHANGELOG.md) lists what changed in each version.

<details>
<summary><b>What's inside</b></summary>

```
.claude-plugin/         the plugin and marketplace manifests
.claude/skills/icma-report/
  SKILL.md              the steps Claude follows and the rules it keeps
  reference/            the ICMA method, the chart rules, every command
  scripts/              search, analysis, page rendering, database setup and update check
examples/niyyat/        a finished report
server/                 the connector behind icma.m2.quest (MCP server and deployment files)
data/                   the database, in a clone (not in git)
reports/                your reports, in a clone (not in git)
```

The pipeline that extracted the database and the full Shāmila library are not included. Only the screened
result is distributed.
</details>

<details>
<summary><b>Method and limits</b></summary>

ICMA (Motzki, Görke and Schoeler, building on Schacht and Juynboll) draws all the chains of one hadith together.
The **common link** is the earliest narrator from whom the chains branch out. If the differences between the
texts follow the same branches, the hadith's core text can be dated to the common link's lifetime. ICMA dates a
text; it does not prove that the event it describes happened. The full method is at [icma.m2.quest/method](https://icma.m2.quest/method) and in
[`methodology.md`](.claude/skills/icma-report/reference/methodology.md).

- Chains were extracted automatically from the printed books and contain some misreadings. The skill checks the
  identifications that its conclusions rest on, and every report links to its source page.
- Only works by authors who died by 460 AH are covered, and only those in al-Maktaba al-Shāmila. A later work
  that quotes an early chain, or a book missing from Shāmila, may hide a partial common link.
- Narrators' death dates come from Claude's own knowledge of the biographical sources. Check them wherever an
  exact year matters.
</details>

## License

The code is under the [MIT License](LICENSE). The database, the examples and the method texts are under
[CC BY 4.0](LICENSE-DATA.md): use them freely, with credit. The source texts come from al-Maktaba al-Shāmila
and stay under their own terms.

---

<div align="center">

Texts from [al-Maktaba al-Shāmila](https://shamela.ws) · Videos on [YouTube @MuhammadfromGOD](https://www.youtube.com/@MuhammadfromGOD)

</div>
