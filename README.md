<div align="center">

# ICMA Skill for Claude

**Trace any hadith back to the person who first spread it, in one prompt.**

An isnad-cum-matn analysis (ICMA) skill for [Claude Code](https://claude.com/claude-code), built on a
pre-screened database of the early hadith collections.

<!-- badges:start -->
![hadith reports: 1,239,744](docs/badges/reports.svg) ![waves: 5 of 5 complete](docs/badges/waves.svg) ![Python: 3.9+](docs/badges/python.svg) ![API key: not needed](docs/badges/api.svg)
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
**1,239,744** hadith reports · **784,369** complete chains · **1,386** books · updated 2026-12-17

| Wave | Authors who died by | Progress | Reports |
|:---:|:---:|---|---:|
| 1 | 200 AH | `████████████████████` 100% ✅ | 32,982 |
| 2 | 300 AH | `████████████████████` 100% ✅ | 362,723 |
| 3 | 400 AH | `████████████████████` 100% ✅ | 496,614 |
| 4 | 460 AH | `████████████████████` 100% ✅ | 239,591 |
| 5 | 500 AH | `████████████████████` 100% ✅ | 107,834 |

**Overall** `████████████████████` 100% of 1,247,269 pages screened
<!-- stats:end -->

Waves 1–2 include the Muwaṭṭaʾ, the Muṣannafs, the Musnads of al-Ṭayālisī, al-Ḥumaydī and Aḥmad, and five of
the Six Books. Waves 3–4 add al-Nasāʾī, Ibn Khuzayma, Ibn Ḥibbān, al-Ṭabarānī, al-Dāraquṭnī, al-Ḥākim,
al-Bayhaqī and the other works of authors who died by 460 AH. Wave 5 adds the books with chains by authors who
died 461–500 AH: al-Khaṭīb al-Baghdādī, Ibn ʿAbd al-Barr, al-Wāḥidī, al-Ḥumaydī and others. The other recensions
of the Muwaṭṭaʾ (Abū Muṣʿab, al-Shaybānī) and the other parts of al-Ṭabarī's *Tahdhīb al-āthār*, Saʿīd b. Manṣūr's
*Sunan* and Ibn Saʿd's *Ṭabaqāt* are in too. Every book and how much of it was screened:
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

On first use Claude asks where to keep the database (about 850 MB download, 4 GB on disk). You need Python 3.9 or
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

- Chains were split into narrators automatically from the printed books and contain some misreadings, missing
  links and wrong name completions. Narrators are matched to al-Mizzī's *Tahdhīb al-Kamāl* by rule, and every
  link whose two narrators are not in each other's teacher and student lists, or whose death years are too far
  apart, is flagged. The skill checks the chains its conclusions rest on, and every report links to its page.
- Each report is dated by whoever wrote it down: the author, or the compiler or later transmitter who added it
  (al-*Mudawwana* by Saḥnūn, ʿAbd Allāh b. Aḥmad's additions to the Musnad). Modern collections of an early
  scholar's sayings are left out.
- Covered: every book in al-Maktaba al-Shāmila by authors who died by 460 AH, and the books with chains by
  authors who died 461–500 AH. A later work that quotes an early chain, or a book missing from Shāmila, may
  hide a partial common link.
- Searches ignore Arabic prefixes (بالنيات = النيات = نيات), always report the total number of matches, page
  through results of any size, and group versions of one hadith across the whole database. A search can also
  match by root (ينوي = نية = النيات), and `similar` ranks the reports that carry the same hadith as a given
  report in other words.
- `similar` also lists reports that a general language model puts near in meaning (grade M). The model was not
  trained on hadith and also puts another hadith on the same point close, so an M row is a lead for Claude to
  read, not a match. On a test set of 320 hadith families labelled independently of the search, `similar`
  hands back 89% of a report's other versions with M and 82% without it; of the heavily reworded ones, 44%
  and 26%.
- Narrators' death dates come from Ibn Ḥajar's *Taqrīb* or Claude's knowledge of the biographical sources.
  Check them wherever an exact year matters.
</details>

## License

The code is under the [MIT License](LICENSE). The database, the examples and the method texts are under
[CC BY 4.0](LICENSE-DATA.md): use them freely, with credit. The source texts come from al-Maktaba al-Shāmila
and stay under their own terms.

---

<div align="center">

Texts from [al-Maktaba al-Shāmila](https://shamela.ws) · Videos on [YouTube @MuhammadfromGOD](https://www.youtube.com/@MuhammadfromGOD)

</div>
