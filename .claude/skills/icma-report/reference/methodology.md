# ICMA: the method, step by step

How to carry out an isnad-cum-matn analysis (ICMA) of one hadith with this skill's database. The concepts and
the drawing rules are in [`chart_rules.md`](chart_rules.md); the commands and file fields are in
[`workflow.md`](workflow.md).

---

## 0. What ICMA can and cannot show

ICMA dates a tradition. It finds the latest point at which a version of the report demonstrably existed, and
who spread it. It does this by showing that **variation in the matn follows the lines of transmission**. If
the students of a narrator each pass on a recognisably different version, and those versions share a common
core, the core goes back at least to that narrator.

It does not prove that the event happened. On its own it also does not prove that the narrator really received
the report from the person he names. Claims about the generation before the earliest common link need extra
evidence (section 5).

| Term | Meaning |
|---|---|
| Bundle | All chains going back to one Companion (or other earliest authority) |
| Common link (CL) | The earliest narrator from whom the transmission branches out to several students, who in turn have several students |
| Partial common link (PCL) | A narrator who passes the report to two or more students, below or alongside the CL |
| Single strand | A stretch of chain with one narrator per generation and no branching |
| Dive | A chain that bypasses the CL and reaches the Companion or an early authority by a separate single strand |
| Spider | A bundle made mostly of single strands that only meet at the top, with no real branching |

---

## 1. Collect the reports

The goal is **every** report of the hadith in the database, including weak, odd, late and partial ones.
Filtering by grading or by matn content before the isnad analysis removes PCLs and can create or hide a CL.

1. **Write the definition first.** What counts as "this hadith": the shared core of matn elements, not one
   exact wording. Put it in `selection.json` → `definition`.
2. **Search several wordings.** The index matches words after normalization (no diacritics; أ/إ/آ → ا,
   ى → ي, ة → ه), and by default without their prefixes: و، ف، ب، ك، ل and the article are stripped from the
   index and from the query alike, so «بالنيات», «للنيات», «النيات» and «نيات» match each other (a prefix is
   stripped only when the corpus shows the rest is a word of its own, so «وضوء» stays «وضوء»). `--exact`
   searches the words as written. Singular and plural («بالنية» / «بالنيات»), other verb forms and suffixes are
   still different words: search each, and the key phrase of each clause, not only the opening. Use `--fts`
   with `OR` and `NEAR` for variants, and `contains` for a string inside words («نيات» inside «بنياتهم»).
   `--root` searches by root instead: «ينوي», «نوى», «نية» and «النيات» all match. It is wider than the default
   and brings in other hadiths that use the same roots, so read what it adds.
   **Then widen from what you found.** `search.py similar ID` ranks the reports that carry the same hadith as
   report ID, compared by rare roots in order, whether or not they share a phrase with your searches or sit in
   the same group. Run it on a long version, a short one and each distinct wording. A = same wording; B = same
   hadith reworded, abridged or an excerpt; ? = possible. Read B and ? before you include them.
   M = near in meaning. These rows do not come from shared roots: a general language model read every matn
   when the database was built, and M lists the reports whose matn it puts close to the starting report's
   (`m0.93` is how close; 1.00 is the same text). It is the way to a version told in quite other words
   (riwāya bi-l-maʿnā), which no comparison of words can find. The model was not trained on hadith, and it
   also puts another hadith on the same point close: two rulings on one question, the same event with another
   number or day. How often an M row is the same hadith depends on how close it is: of 6,400 such pairs read
   one by one by a judging model (one that leans towards "the same"), a little under half were the same hadith
   at m0.92, six in ten from m0.93 to m0.95, eight in ten up to m0.97 and nine in ten above; where the two
   chains share a narrator, two thirds already at m0.92. So an M row is a lead: read the matn, look at the
   narrators the two chains share (`n`), and include it only when it is this hadith. The rows are listed
   closest first, so the likeliest come first.
   **Every result ends with the total number of matches.** When it is larger than the rows shown, page on with
   `--offset`, or take the ids with `--ids`; never stop at the first page.
3. **Check recall with `scan`.** A regex over every matn (`search.py scan "هجرته.*دنيا"`) catches wordings the
   index splits differently. If `scan` finds reports that the searches missed, search again.
3a. **Big hadiths.** A hadith with hundreds of reports is collected by groups, not row by row.
   `search.py groups "…"` shows the same-hadith groups the matches fall into, with their size, Companions and
   best common-link candidate. A group is built around its commonest wording: a report is in it when its matn
   matches that wording itself, by rare roots (grade A or B, as in `similar`) and by meaning (the language
   model behind grade M). Nothing joins through a third report, so a group does not drift from one hadith
   into the next; the price is that a hadith with several distinct wordings is several groups.
   `search.py group ID --ids` gives all of one group, and `--by-book` the counts per book. Read the early
   books in full and a sample of each late group, check the edges of each group (another hadith built on the
   same key phrase can still be in it, and a very different wording is in another group or alone), and say in
   `searches` what was taken by group.
4. **Find the chains without a text of their own.** Compilers often give a second chain and write «مثله»,
   «نحوه» or «بإسناد مالك ومعنى حديثه». Their matn does not contain the wording, so text searches miss them.
   Search by the key narrators (`search.py narrator "…" --text "…"`), or by the CL's name, and read the
   neighbouring reports on the same page (`show`).
5. **Read every candidate** before including it. Same words do not mean same hadith (a later author may quote
   one phrase inside a different report). Record every search with its hit count in `searches`.

---

## 2. Prepare the corpus

Mistakes made here feed straight into the CL analysis, so fix them before interpreting anything.

1. **Complete chains only in the tree.** Partial chains (تابعه فلان، رواه فلان عن فلان، معلق) are kept as
   `P` sigla. They support the analysis but cannot be aligned by generation.
2. **Repeats.** The same chain and wording from the same compiler (two editions of one book, or the author
   repeating himself) is one transmission. `icma.py` marks these `=A3` and leaves them out of the counts.
   Where the database holds two editions of one work, the smaller is marked secondary and left out of
   searches (`--all` brings it back). Two editions under different titles can still slip through; check.
3. **Merge narrator names.** This is the biggest source of error. One person under two names splits his
   students between two nodes, which hides a CL or invents a PCL. `analyse` lists likely pairs under
   "Possibly the same person". Merge them with `selection.json` → `merge` **only after checking** that the
   two are one person (same teachers and students, same generation). Keep homonyms apart: the two Sufyāns,
   the two Ḥammāds and the many Muḥammad b. Ibrāhīms are different people.
   The database has already identified about two thirds of all chain positions with a narrator of Tahdhib
   al-Kamal (by a name only one entry carries, or by the teacher and student next to it in the chain), and
   `analyse` makes all spellings of one identified person one node. Those identifications are made by rule
   and can be wrong; `merge` overrides them. Bare names (سفيان، حماد، هشام) are often left unidentified:
   decide them from the neighbours.
4. **Check the identifications that matter.** `analyse` lists how the Companion, CL and PCL candidates were
   identified (Tahdhib entry, how it was chosen, Taqrib grade and death). For each, run `search.py show ID` on
   a few of its chains and compare the name as written (`written`) with the identification (`full_name`). The
   extraction model sometimes expands a name wrongly, e.g. يسار أبو نجيح for عبد الله بن أبي نجيح, or مسلم بن
   عمران for أبو الضحى مسلم بن صبيح. Copyists also add links. When an identification is wrong, merge the
   wrong name into the right one; when a chain is unusable, `exclude` it and say why.
4a. **Link checks.** `analyse` checks each student → teacher link of the independent chains against Tahdhib
   al-Kamal: a pair that is not in each other's teacher/student lists, a student who died 90+ years after his
   teacher (a dropped link: an apparently mursal or munqaṭiʿ chain), or a teacher who died 40+ years after his
   student (a wrong identification). Dates come from `people` or Taqrib, or roughly from the tabaqa. The
   lists are not complete, so a flag is a reason to read the chain and the Shamela page, not a verdict.
5. **Transmission terms at the critical links.** `show` gives the term (`حدثنا`, `أخبرنا`, `عن`) for each
   link. Note `عن` between the CL and his informant, and for known mudallisūn (al-Aʿmash, Qatāda, Ḥuṣayn, Ibn
   Abī Najīḥ, Ibn ʿUyayna). It does not change the dating method, but it matters in section 5.
6. **Compilers and collector-era branching.** A late collector such as al-Bayhaqī or al-Ḥākim, or his
   teacher, can look like a PCL simply because he gathered many chains. Ignore branching that only appears in
   the generation of the compilers and their teachers. `analyse` only calls a node a PCL when its students
   reach at least two different compilers.
7. **People.** Give every CL, PCL, Companion and compiler an English name, death date and city in
   `selection.json` → `people`. Use the standard dates (Ibn Ḥajar's *Taqrīb*, al-Mizzī's *Tahdhīb al-Kamāl*,
   al-Dhahabī). Write "c. 80" for an approximate year, and leave out a date you do not know instead of
   guessing. `analyse` lists key narrators that still lack a date.

---

## 3. Isnad analysis: find the common links in each bundle

Work **one bundle at a time**, from the top (Companion) down. `analyse` prints each bundle as a tree with
counts.

1. **Expect a single strand** for one or more generations below the Companion, then branching.
2. **Find the CL**: the earliest narrator who has (a) several students, and (b) several of those students are
   themselves PCLs (they branch again into different compilers).
3. **Separate real branching from noise.** Branches carried by one chain each are single attestations: they
   may be real, but they cannot carry a CL by themselves. (In the page, raise "Min. chains per link".)
4. **Dives and spiders.** Chains that reach the Companion by a route that avoids the CL are dives. `analyse`
   lists the single-stranded ones as "dive candidates", with where each joins the bundle, how many years after
   the CL's typical compilers it appears, whether it fans out once without branching again (a spider), and
   whether it passes a narrator who sits *below* the CL in the other chains. That last sign usually means a
   teacher was swapped or a link dropped (in the transmission, the edition or the extraction): open the
   page before calling it a dive. A bundle where everything meets only at the top (a spider) gives no CL and
   cannot be dated by isnad alone.
5. **Second CL or dive?** An alternative route with its own branching is a second bundle with its own CL,
   not a dive. A dive is single-stranded. `analyse` lists routes that avoid the CL and branch again (a student
   of the branching node branches too) as "alternative routes": decide by their dates and wording whether
   they are a second CL or a dive that later spread.
6. **Dives that change the Companion.** The commonest dive replaces the whole trunk, Companion included, so
   it lands in a bundle of its own. `analyse` compares every smaller bundle with each bigger bundle that has a
   CL: the narrators they share (a narrator who is *at or below* the bigger bundle's CL is a strong sign of a
   dive), and for each chain the line of the bigger bundle whose wording it is closest to (Dice coefficient on
   word pairs). A late bundle that shares lower narrators with the big one and copies one of its lines is
   probably a dive with a new Companion; a bundle with no shared narrators and its own wording is independent
   evidence (§6). Name the classical critics' verdicts on such chains where you know them (Abū Ḥātim's
   *ʿIlal*, Ibn ʿAdī, al-Dāraquṭnī), marked as your knowledge.
7. **Record per bundle**: Companion → single strand → CL (death date, city) → PCLs. Put confirmed roles in
   `story.json` → `roles` and confirmed dives (report ids) in `dives`.

---

## 4. Matn analysis: compare versions along the transmission lines

This is what separates ICMA from isnad analysis alone.

1. **Split the matn into elements**, e.g. for «إنما الأعمال بالنيات»: the opening «إنما»; singular or
   plural *niyya*; «لكل امرئ»; hijra to God and His Messenger; hijra for the world; hijra for a woman; a
   sermon frame («يا أيها الناس», «على المنبر»); «سمعت رسول الله». Each element gets a regex on normalized
   text in `selection.json` → `elements` (`"in": "both"` also searches the isnad, where frames like «على
   المنبر» often sit). Choose elements that can vary, not only the shared core.
2. **Read the synoptic table** that `analyse` prints: one row per chain, grouped by the CL's student it runs
   through (its "line"). ✓ present, · absent, ~ no own matn (the compiler refers to another wording).
3. **Test whether variation follows the lines.** Do the chains of each PCL share wording or elements that the
   other PCLs' chains lack? If yes, each PCL had his own version: the transmission is real, and the elements
   common to all PCLs go back to the CL. If the wording is random across lines, or identical everywhere, the
   chains may have been copied from a written source or attached to the text later.
4. **Watch for the opposite pattern.** A late chain whose wording matches a different line's version exactly
   suggests the chain was borrowed: the typical signature of a dive.
5. **Separate compiler-level changes.** When one compiler's text differs from his own teacher's text as given
   by another compiler (e.g. al-Bukhārī vs al-Ḥumaydī's *Musnad*), the change happened at the compiler, not
   at the CL.
6. **Combined chains.** «حدثنا فلان وفلان، كلاهما عن…» gives one text for two chains. Count it as one
   witness for the matn.

The regex marks are a first pass. Read the matns themselves (Sources table, or `show`) before drawing
conclusions, and fix element patterns that miss obvious wordings.

---

## 4a. Raising (rafʿ) and backward growth

Schacht argued that isnads "grew backwards": a Successor's opinion (maqṭūʿ) was later ascribed to a Companion
(mawqūf) and then to the Prophet (marfūʿ), and a mursal (a Successor quoting the Prophet directly) acquired a
Companion (Schacht, *Origins*, 1950, esp. pp. 163–175; chart_rules.md [1]). Juynboll reads the same growth into many bundles; Motzki holds that it
must be shown case by case. ICMA tests it along the lines, like any matn element.

1. **Collect the short versions.** Search without `--marfu` and keep mawqūf, maqṭūʿ and mursal versions of the
   text; they are often in the *muṣannaf*s (ʿAbd al-Razzāq, Ibn Abī Shayba) and in the *ʿilal* books.
2. **Short chains are put in the bundle.** A group whose earliest narrator has a teacher in a bigger bundle's
   chains is the same transmission stopping short or skipping a link, so `analyse` puts it in that bundle
   (unless it has a CL of its own, or is named in `selection.separate`) and marks it: *mursal* when it reaches
   the Prophet without the link above, otherwise *mawqūf* / *maqṭūʿ*. A mursal in this sense can also be a
   link dropped by a later copyist, an edition or the extraction: check the page.
3. **Read the raising test.** `analyse` counts the form of each chain (marfūʿ, mursal, mawqūf, maqṭūʿ) per line
   below the CL and states the pattern:
   - marfūʿ in several independent lines: the attribution to the Prophet goes back at least to the CL;
   - marfūʿ in one line only, the others stopping at a Companion or Successor: the raising probably happened in
     that line, at its PCL or later;
   - whole lines without marfūʿ: the CL may have given both forms (as an opinion and as a report), or the
     marfūʿ lines raised it; compare the dates and places of the lines;
   - isolated short chains inside marfūʿ lines: one narrator or compiler shortened or raised it, or a link was
     dropped. They do not date the raising.
4. **Above the CL.** The test dates the attribution only back to the CL. Whether the CL's own informant gave it
   as marfūʿ cannot be tested from a single strand (Juynboll); evidence for it is the same as in §6.
5. **Mawqūf in another bundle.** If a different Companion's bundle carries the text as his own saying, compare
   it with the marfūʿ bundle as in §3.6: shared narrators and copied wording point to borrowing; an independent
   bundle with its own wording points to a saying that circulated in both forms.
6. **Report it.** Say which form the CL's version had, which lines raised or stopped it, and give both the
   Juynboll and the Motzki readings when the evidence allows both.

## 5. Reconstruct and date the CL's version

1. **Reconstruct.** The CL's version is the set of elements and wording found in the matns of **several
   independent PCLs**. Elements found in only one line belong to that line's PCL, or to someone after him.
2. **Date.** The reconstructed version existed by the CL's lifetime, i.e. no later than his death and
   normally within his active teaching period.
3. **Locate.** Note where the CL and his PCLs worked (Medina, Kufa, Basra, Mecca, Egypt, Syria). Regional
   clustering of a version is itself evidence about where it spread.

## 6. Beyond the common link

Juynboll holds that the CL is normally the originator (or first spreader) of the version, and that the single
strand above him cannot be verified. Motzki, Schoeler and Görke accept that a CL can be a genuine collector who
received the material from his named informant, when there is evidence for it. Evidence that the transmission
goes back further than the CL:

- **Independent bundles converge.** If two or more bundles with different Companions, different CLs and no
  shared narrators each have a reconstructed core containing the same elements, that core is older than both
  CLs. Check first that they really are independent: the same narrator in two bundles is a warning sign.
- **Two CLs in one bundle.** If the same Companion has two separate routes, each with its own CL, and their
  reconstructed versions agree, the shared core goes back to the point where the routes meet.
- **Typical differences.** Genuine independent transmission produces different wording around a stable core.
  Identical wording across "independent" bundles points to borrowing.
- **External context**: a Qurʾānic verse the report explains, early legal or exegetical debates, datable
  events mentioned in the text.

Give both readings (Juynboll and Motzki/Görke) when the evidence does not decide between them.

## 7. Eyewitness claims and other matn content

**Do not filter the corpus by matn content before the isnad analysis.** Treat a claim inside the matn (e.g.
"we were with the Prophet ﷺ", "I heard him say") as an element and test it like any other: which lines carry
it? Report the result as "the formulation goes back to X (CL/PCL), or is limited to the line of Y".

## 8. Write-up

For each bundle give the CL, its date and place, the reconstructed version, and the elements added later and
by whom; then the cross-bundle conclusion. Every claim cites sigla (A3, B1) or report ids. State the coverage
(works by authors who died up to the database's limit, and the build date) and what a work outside it could
change.

## 9. Pitfalls

- **Extraction errors.** Model-made chains contain misreadings, merged narrators and missed links. Check every
  chain your conclusion depends on with `show`, and the Shamela page via its link.
- **Name splits and merges** inflate or hide branching. Merge before counting.
- **Coverage.** Every page of every book in al-Maktaba al-Shāmila by authors who died up to 460 AH was
  screened, from the Muwaṭṭaʾ to al-Bayhaqī, and the books with chains by authors who died 461–500 AH
  (al-Khaṭīb al-Baghdādī, Ibn ʿAbd al-Barr, al-Wāḥidī, al-Ḥumaydī …); `search.py stats` gives the limits and any
  wave still incomplete. Not covered: works by later authors (Ibn ʿAsākir, al-Ḍiyāʾ al-Maqdisī, al-Mizzī), who
  still quote early chains, some from sources now lost; early works, recensions and parts missing from
  Shāmila; and chains the extraction missed. Any of these can add a PCL. Because the covered books were read
  in full, a missing line within them is some evidence, but not proof, that it did not exist by then.
- **Dating by the written witness.** A report is dated by the person who put it in writing. Usually that is
  the author of the book, but some books were compiled or written down by someone later (al-Mudawwana by
  Saḥnūn; the Masāʾil of Aḥmad by his students; Tafsīr Mujāhid through Ādam b. Abī Iyās), and some ordinary
  books carry additions by a later transmitter (ʿAbd Allāh b. Aḥmad's additions to the Musnad and his chains
  in Muqātil's Tafsīr). The database dates those by the compiler or the later transmitter (`recorded`), and
  `analyse` shows the transmitter as the compiler. Modern collections of an early scholar's sayings (al-Jāmiʿ
  li-ʿulūm al-Imām Aḥmad, Tafsīr al-Imām al-Shāfiʿī) are left out of searches.
- **Late collections** create apparent branching in late generations. Only the early branching dates the
  tradition.
- **Counting editions.** One transmission printed in three editions is one data point.
- **Heuristic roles.** The automatic CL/PCL labels are a starting point for judgement, not a result.
- **The ascription label** (marfūʿ / mawqūf / maqṭūʿ) comes from the extraction. Check the chains your raising
  conclusion depends on: a chain the model labelled mawqūf may only quote the Companion's frame story.
- **Heuristic checks.** The dive, alternative-route, raising and other-Companion checks point at chains to
  read. They are not verdicts.

## References

- Juynboll, G.H.A. *Encyclopedia of Canonical Ḥadīth*. Leiden: Brill, 2007. Introduction on the common link,
  partial common links, dives and spiders.
- Motzki, H. "Dating Muslim Traditions: A Survey." *Arabica* 52 (2005): 204–253.
- Motzki, H. (ed.). *The Biography of Muḥammad: The Issue of the Sources*. Leiden: Brill, 2000.
- Görke, A. "Eschatology, History, and the Common Link: A Study in Methodology." In H. Berg (ed.), *Method and
  Theory in the Study of Islamic Origins*. Leiden: Brill, 2003, 179–208.
- Schoeler, G. *Charakter und Authentie der muslimischen Überlieferung über das Leben Mohammeds*. Berlin: de
  Gruyter, 1996.
- Cook, M. "Eschatology and the Dating of Traditions." *Princeton Papers in Near Eastern Studies* 1 (1992):
  23–47.
- Pavlovitch, P. *The Formation of the Islamic Understanding of Kalāla in the Second Century AH*. Leiden:
  Brill, 2016.
