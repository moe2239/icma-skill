# Changelog

The skill's version is in `.claude/skills/icma-report/VERSION`. The database is versioned separately by its
release tag (`db-YYYY-MM-DD`); see the [Releases](https://github.com/moe2239/icma-skill/releases) page for
what each database adds. `setup_db.py` checks both on every run and shows the entries below that are newer
than your copy.

## 1.8.0 (2026-12-17)

This release needs the new database `db-2026-12-17.2` for grade M and the new groups. Run `setup_db.py --force`
to get it. Everything else still works with the previous database (schema 2, as before).

The figures below come from a fixed test set: 320 hadith families taken from al-Maktaba al-Shāmila's own
cross-references between six collections, in which every pair of reports was labelled the same hadith, a
parallel telling or another hadith, independently of the search. Start from a report: how many of its labelled
versions does the tool hand back?

**Search**

- **`similar` finds versions told in other words: new grade M, near in meaning** (connector: `icma_similar`,
  `min_grade="M"`).
  - When the database was built, a general language model read every matn once. For each wording the database
    keeps the wordings the model puts closest. `similar` lists those that the roots did not already grade A
    or B as **M**, after the B rows, closest first. `m0.94` in a row says how close (1.00 is the same text).
    Nothing is sent anywhere when you search.
  - What it adds: versions found rise from 82% to 89%, reworded versions from 69% to 87%, heavily reworded
    ones from 26% to 44%.
  - What it costs: M is a lead, not a verdict. The model also puts another hadith on the same point close. Of
    6,400 M pairs read one by one by a judging model (one that leans towards "the same"), a little under half
    were the same hadith at m0.92, six in ten from m0.93 to m0.95, eight in ten up to m0.97 and nine in ten
    above; more when the two chains share a narrator (`n1` or more). On the test set, other hadiths wrongly
    listed rise from 1% to 4%. Read every M row before you include it.
  - M rows are listed by default. `--min M` stops after them (A, B and M); `--min B` leaves M and ? out. M
    needs a starting report: with `--text` it is listed only when some report has exactly those words.
- **Short matns are compared.** A matn made of common words («الحرب خدعة») has fewer than three rare roots, and
  `similar` found nothing for it. It is now compared by all its words. Versions found on the test set with
  grades A and B: 82% (before: 80%).
- **The same-hadith groups are rebuilt** (`search.py groups` and `group`, the `g` number in every row;
  connector: `icma_group`).
  - Before, a group held reports whose text overlapped word for word. Now every matn was compared with every
    other the way `similar` does it (10.6 million pairs graded A or B), and each pair was checked by the
    language model.
  - A group is built around its commonest wording. A report is in it when its matn matches that wording itself,
    by roots and by meaning. Nothing joins through a third report, so a group does not drift from one hadith
    into the next. A hadith with several distinct wordings is several groups; the footer of `similar` names
    them.
  - A report's group now holds 69% of its labelled versions (before: 41%) and 52% of the reworded ones (before:
    1%). Another hadith in the same group: 1% (before: 0%). Reports with no partner in their group fall from
    494,843 to 196,207.
  - Repeats inside a book, quotations from an earlier book and the common-link candidates of `groups` are
    worked out again on the new groups: 14,251 repeats (before: 6,482), 80,570 quotations (52,993), 16,287
    groups with a common-link candidate (7,883).
  - Group numbers changed: a `g` number noted with an earlier database points elsewhere now. Report ids did
    not change.

**Guide**

- The collection step says how to read M rows: the matn first, then the narrators the two chains share.

## 1.7.0 (2026-12-17)

This release needs the new database `db-2026-12-17` for the two new searches. Run `setup_db.py --force` to get
it. Everything else still works with the previous database (schema 2, as before).

**Search**

- **Search by root: `search.py text "…" --root`** (connector: `icma_search` with `mode="root"`). Each word is
  matched by its root, so ينوي, نوى, نية and النيات find one another, and so do singular and plural and the other
  verb forms. Before, each form needed its own search.
  - The roots come from al-Maktaba al-Shāmila's morphological analyser, run over every word form of the matns.
    Where a word has several possible roots, the one the rest of the corpus supports most is used, the same one
    in the index and in the query.
  - It is wider than the default search and brings in other hadiths that use the same roots: use it for recall,
    then read what it adds. `--fts --root` gives OR and NEAR on roots.
- **The same hadith in other words: `search.py similar ID`** (connector: new tool `icma_similar`). Give it one
  report, or a matn with `--text`, and it ranks the reports that carry the same hadith, whether or not they share
  a phrase with your searches or sit in the same group.
  - Matns are compared by their rare roots: how much of the shorter one is found in the other in the same
    order, how much the two share in all, and how many narrators the chains share.
  - Grades: **A** same wording; **B** same hadith, reworded, abridged or an excerpt; **?** possible.
    `--min B` leaves out the last. The grade is a pointer: read B and ? before you include them.
  - The footer lists the same-hadith groups the A and B rows fall into. A hadith is often split over several
    groups; this finds them in one step.
  - Limits: it does not find chains whose matn only says مثله or نحوه (use `narrator` for those), or a version
    that shares almost no roots with the start text.

**Guide**

- The collection step now says to run `similar` on a long version, a short version and each distinct wording
  once the first searches have found them.

## 1.6.0 (2026-12-16)

This release comes with the new database `db-2026-12-16` (schema 2, as before). Run `setup_db.py --force` to get it.
The scripts also work with the previous database, but the search and name fixes below are in the new one.

**Search**

- **Words behind و and ف that search missed are now found.** Example: وكاءها found 64 reports and ووكاءها 244;
  the same hadith needed both searches. Now either form finds all of them.
  - Cause: a prefix was only removed when the bare word was at least half as frequent as the prefixed one, to
    protect words such as وضوء and وجد where the و belongs to the root.
  - Now a morphological analyser decides those cases: the prefix is removed when no reading of the word has the
    letter in its root. 2,147 more word forms (257,000 occurrences) are reached this way, among them ورسوله,
    وبركاته, فلما and فليقل. `--exact` still matches the written form.

**Narrators**

- **An author who also narrates is one node.** When a compiler's own book is in the selection and other books
  narrate through him, his book now hangs under his narrator node. Before, the two were counted apart, so a
  narrator such as Mālik lost the students of his own Muwaṭṭaʾ, and common-link counts were too low.
- **Wrongly expanded names are corrected.** The database stores a standard name next to the name written in the
  chain. In some chains the standard name was another man: يزيد مولى المنبعث stored as يزيد بن خصيفة.
  - A name is corrected only when the written name fits exactly one Tahdhīb al-Kamāl entry, the stored name
    does not, and that entry's teacher or student lists name a neighbour in the chain while the other man's do not.
  - 6,065 chain positions in 6,051 reports. A known nickname of the same man (ابن راهويه for إسحاق بن إبراهيم
    الحنظلي) keeps its name and only gains the identification.
  - The analysis marks these as "from the name written in the chain, confirmed by teacher/student".
  - Names with stray Latin or other foreign letters (صالح بن كيسan) are repaired.
- **The article no longer blocks identification.** الليث بن سعد and ليث بن سعد are the same Tahdhīb entry; so are
  الفضيل / فضيل, الحسين / حسين, العباس / عباس. About 56,000 more chain positions are identified, and their
  links are checked against the teacher and student lists.
- The table of versions sorts sigla in natural order (A2 before A11).

## 1.5.0 (2026-12-12)

This release needs the new database `db-2026-12-12` (schema 2). Run `setup_db.py --force` to get it; the scripts
refuse the old one.

**Coverage**

- **Wave 5:** works with chains by authors who died 461–500 AH. All books are still covered up to 460 AH.
- **Recensions and parts that were missing are back.** Examples: the Muwaṭṭaʾ recensions of Abū Muṣʿab al-Zuhrī and al-Shaybānī,
  and numbered parts of the same work.
  - Cause: a build step cut book titles at the first dash and treated these books as editions of one work.
  - Real second editions are still recognised, and are now hidden from search by default.
- **Modern compilations are hidden** by default. Example: al-Jāmiʿ li-ʿulūm al-Imām Aḥmad. Add `--all`
  (connector: `include_all`) to show them.

**Dating**

- **Reports are dated by the person who wrote them down,** not by the book's author.
  - When a chain passes through a known narrator who died more than 20 years after the author, the report is
    dated to that narrator and marked as a later addition. Examples: Mujāhid's Tafsīr through Ādam b. Abī Iyās,
    ʿAbd Allāh b. Aḥmad's additions to the Musnad.
  - Books compiled by a later hand are dated to that hand. Examples: the Mudawwana, Yūnus b. Bukayr's Sīra.
  - The report page names who wrote each report down.
- Death dates from Ibn Ḥajar's Taqrīb are now matched to the right Tahdhīb entries. Before this, some narrators
  picked up a neighbour's date.

**Narrators**

- **Narrators are identified with Tahdhīb al-Kamāl.** One person written three ways is now one node. Two different
  men with the same short name are kept apart when the chain gives enough to tell them apart.
  - The analysis lists every identification with how it was made, so you can check it.
  - `selection.merge` still overrides any identification.
- **Link checks.** Each teacher–student step is checked against Tahdhīb's teacher and student lists, and against
  death dates and tabaqāt. The analysis lists:
  - unlisted links;
  - impossible age gaps;
  - teachers who died long after their students.
- Authors and transmitters of a book are no longer drawn as links of the chain.

**Search**

- **Prefixes no longer hide words.** Searching النيات also finds بالنيات, and قال also finds وقال.
  `--exact` matches the written form.
- **Totals and paging.** Every search says how many reports match in all, and `--offset` pages through them.
  This applies to the connector too: use `ids_only` (up to 20,000) for very large hadiths.
- **New searches:**
  - `contains`: any part of a word or phrase, from a substring index.
  - `groups` and `group ID`: reports already grouped as the same hadith.
  - `--by-book`: counts per book.
- `scan` (regular expressions) now uses the substring index first, so it is much faster, and it no longer stops at
  the first matches.

**Connector**

- New `icma_group` tool.
- `icma_search` has modes (phrase, exact, fts, contains), plus offset, groups and include_all.
- `icma_narrator` can look up a person.
- The server now has twice the CPUs and four times the memory.
- The guide explains how to work with hadiths that have hundreds of reports.
- New page `/changelog` on the site, and a "New in" line on the homepage.
- When older versions of a report are kept, the report page has a version selector.

**Example report**

- The example report on intentions was redone on the new database. It now has 218 chains from ʿUmar in 89 works up to
  500 AH; the conclusion is unchanged.
  - New witnesses: the Muwaṭṭaʾ of al-Shaybānī, al-Khaṭīb, Ibn Mākūlā and al-Shajarī.
  - The link check found one wrong identification, which `merge` now corrects.
- The earlier versions stay online, at /r/niyyat-2026-12-10 and /r/niyyat-2026-12-07.
- A merged node keeps its Tahdhīb identification only while the canonical name is that person. See `merge` in the
  workflow.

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
