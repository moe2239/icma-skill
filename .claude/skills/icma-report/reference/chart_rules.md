# How to read and draw an ICMA chart

A guide to the isnad-cum-matn analysis (ICMA) chart: what the method is, how to identify bundles, common
links (CL), partial common links (PCL), dives and spiders, and the rules to follow when you draw a chart for
someone else to check.

This guide covers the concepts and charting rules. For the step-by-step method see
[`methodology.md`](methodology.md); for the skill's commands and files see [`workflow.md`](workflow.md).
Numbers in square brackets, e.g. [3], refer to the references at the end. `icma.py render` already follows
the drawing rules of section 4; the analyst's job is to supply what the program cannot know (merged names,
death dates, the final roles, dives, the matn elements).

---

## 1. The method in one paragraph

A hadith or report (khabar) comes in two parts: the **isnad** (the chain of people who passed it on) and
the **matn** (the text). Collect every version of one report that has a chain. Overlay the chains to see
where they converge. Then check whether the differences between the texts follow those same lines of
transmission. If they do, the transmission is probably real, and the shared core of the text can be dated
to the narrator at whom the lines converge [6, 7, 9]. Isnad analysis on its own was developed by Schacht and
Juynboll [1, 2, 3]. ICMA, which tests the isnad against the matn, was developed by Motzki, Schoeler and Görke
[5, 6, 7, 10, 11].

There is no single official "ICMA standard". What follows is the shared practice of the published studies
(Juynboll's terminology [3, 4], with the matn test of Motzki and Görke [6, 7, 9]). Where scholars disagree,
this guide says so.

---

## 2. Terms

| Term | Short definition | Coined / systematised by |
|---|---|---|
| Isnad bundle | All chains of one report drawn together as one tree | Juynboll [2, 3] |
| Tier (ṭabaqa) | One generation of transmitters, counted from the source of the report | – |
| Single strand (SS) | A stretch of chain with one transmitter per tier and no branching | Juynboll [3] |
| Common link (CL) | The earliest transmitter from whom the report branches to several students who themselves branch | Schacht [1]; refined by Juynboll [2, 3] |
| Partial common link (PCL) | A transmitter below the CL (or in a sub-bundle) who passes the report to two or more students | Juynboll [3] |
| Seeming CL / PCL | A node that looks like a CL or PCL but whose "branches" are only single strands | Juynboll [4, 12] |
| Dive (diving strand) | A chain that bypasses the CL or a PCL and joins the bundle higher up, usually as a single strand | Juynboll [3, 4] |
| Spider | A bundle made only of single strands that meet at one node, with no PCLs | Juynboll [4, 12] |
| Inverted (P)CL | A transmitter who receives from several teachers but passes on to only one student; typically a collector | Juynboll [12] |
| Madār | Classical hadith critics' word for the transmitter on whom the chains of a hadith "turn" | Classical; e.g. Ibn al-Madīnī [14] |

The CL is close to the classical **madār**. The muḥaddithūn already noticed that chains converge on
certain transmitters. The difference lies in the interpretation: for the classical critics the madār is the
person whose reliability decides the hadith; for ICMA he is the earliest datable point of the text.

---

## 3. How to identify each element

Work from the top of the chart (Prophet/Companion side) downwards. Do **one bundle at a time**.

### 3.1 Bundle

1. Define the report. Decide what counts as "the same report": a shared core of matn elements, not identical
   wording. Write the definition down; it decides what goes in the bundle.
2. Group the complete chains by their earliest authority (normally the Companion). Each group is a bundle.
   One report can have several bundles (e.g. Ibn Masʿūd, Anas, Jubayr b. Muṭʿim for the splitting of the
   moon).
3. Keep partial references (تابعه فلان، رواه فلان عن فلان، تعليق) out of the main tree. Draw them in a
   different style, because they cannot be placed on the correct tier with certainty.
4. Count each transmission once. The same chain printed in two editions, or repeated by an author in two
   chapters, is one line in the chart.

### 3.2 Common link (CL)

A narrator **X** is the CL of a bundle when all of these hold:

1. **Single strand above.** Between the Companion (or Prophet) and X there is one transmitter per tier, or
   only dives (3.4).
2. **Several students.** X passes the report to at least two, preferably three or more, students.
3. **Those students branch too.** At least two of X's students are PCLs themselves. The more PCLs, the more
   secure the CL [3, 12]. Some writers call a node with only two PCLs a "(seeming) CL".
4. **Earliest such node.** There is no node above X that satisfies 2 and 3.
5. **The branches are independent.** The PCLs below X must not all be fed by one late compiler. Branching
   that only appears in the generation of al-Bayhaqī's or al-Ḥākim's teachers says nothing about X.

Interpretation varies. For Juynboll the CL is normally the **originator** (or first spreader) of the text,
and the single strand above him is unverifiable [2, 3]. For Motzki, Schoeler and Görke the CL is the
**earliest systematic collector or teacher** of the report. He may well have received it from the person he
names, but that is not proved by the bundle alone [5, 6, 7, 9].

### 3.3 Partial common link (PCL)

A narrator **Y** below the CL is a PCL when:

1. Y has **two or more students** for this report, each leading to a different collection. Three or more is
   stronger; some writers call a two-student node a "(seeming) PCL".
2. Y's students are themselves branching, or end in **independent compilers** (not the same compiler twice).
3. Y is a real person in the right place and generation: check the identification in the rijāl works.

Real PCLs are what give the CL its weight. Each PCL represents a version of the text, which is why the matn
test (section 5) is done **per PCL**.

### 3.4 Dive

A chain is a dive when:

1. It reaches the Companion, or a tier above the CL, **without passing through the CL** (or the PCL it
   imitates).
2. It is usually a **single strand** from top to compiler.
3. It usually appears in a **later** collection than the main bundle.
4. Its matn is very close to the CL's version, or to one particular PCL's version.

Example pattern: the main bundle runs Companion → A → **CL** → PCLs → compilers. A dive runs Companion → B →
C → D → late compiler, never touching the CL, but its text matches one of the CL's lines word for word.

Interpretation: Juynboll treats dives as **later fabrications** that borrowed the CL's text to obtain a
"better" or shorter chain [3, 4]. Motzki and Görke accept that a dive *can* be a genuine independent line, and
decide by the matn: a dive with its own typical wording is evidence of independent transmission, while a dive
that copies one PCL's wording exactly was probably borrowed [6, 7, 9].

**How to tell a dive from a second CL.** If the alternative route branches below its own key transmitter
(it has its own PCLs), it is a **second bundle with its own CL**, not a dive. A dive is single-stranded.

**Dive with a changed Companion.** A dive can replace the whole trunk, so that it reaches a *different*
Companion and forms a small bundle of its own. Signs: it shares a narrator with the big bundle at or below the
CL (often a famous PCL such as Mālik), its wording copies one of the big bundle's lines, and it appears late,
often through one transmitter whom the critics blamed. `icma.py analyse` compares every smaller bundle with
the bigger ones on these points.

### 3.4a Short chains: mursal, mawqūf, maqṭūʿ

A chain that stops at a narrator below the bundle's top (mawqūf or maqṭūʿ), or reaches the Prophet from him
without the link above (mursal), belongs in the same bundle: it is the same transmission, shorter. Draw it in
place, under its narrator, with the missing link visible (a dotted line from the Prophet when it is mursal).
Count its form per line below the CL (the raising test, methodology §4a): an attribution to the Prophet found
in one line only was probably raised in that line.

### 3.5 Spider

A bundle where many single strands meet at one node (or only at the Companion) and none of them branch again.
The central node is a **seeming CL**. A spider cannot be dated by isnad analysis: there are no PCLs whose
versions can be compared. Report it as "no CL" [4, 12].

### 3.6 Seeming CL and inverted CL

- **Seeming CL:** a node with several students, but each student is a single strand. Treat it like a spider.
- **Inverted CL/PCL:** a node with several teachers but one student. This is often a compiler or his
  teacher gathering several routes, as in a "collective isnad". It tells you about the collector, not about
  the early history.

### 3.7 Decision table

| What you see at node N | Classification |
|---|---|
| Single strand above; 3+ students, 2+ of them branch again | CL |
| Single strand above; 2 students who branch, or 3+ students of whom only 1 branches | Seeming CL (weak CL) |
| Several students, none branch further | Spider centre / seeming CL |
| Below the CL; 2+ students, each reaching independent compilers | PCL |
| Below the CL; 2 students ending in the same compiler | Not a PCL (one collector) |
| Chain avoids the CL and joins above it; single strand | Dive |
| Smaller bundle with another Companion; shares a narrator at or below the big bundle's CL, or copies one of its lines | Dive with a changed Companion |
| Chain starts below the bundle's top (stops at a Companion/Successor, or reaches the Prophet without the link above) | Short chain: mawqūf / maqṭūʿ / mursal, in the same bundle |
| Alternative route with its own branching | Second bundle with its own CL |
| Several teachers, one student, near the compiler tier | Inverted (P)CL / collector |

`icma.py analyse` uses a loose version of this test: **PCL = 2+ students reaching 2+ different compilers;
CL = the earliest PCL with 2+ students that are themselves PCLs** (else "seeming CL"). Use it to find
candidates, then apply the table above yourself and record the result in `story.json` → `roles`.

---

## 4. Rules for drawing the chart

These are the conventions a reader of an ICMA study expects. Following them lets someone else check your
conclusions from the chart alone.

### 4.1 Orientation and layout

1. **Time runs top to bottom.** Prophet (or the earliest authority) at the top, compilers at the bottom. This
   is the layout used by Juynboll, Motzki and Görke [3, 6, 7]. If you must reverse it, say so in the caption.
2. **Align by generation.** Put transmitters of the same tier on the same horizontal row, or place them by
   death date on a vertical time axis (AH, with CE in brackets). Do not let a long chain squeeze a late
   narrator up into an early row.
3. **One chart per report.** Several bundles (Companions) for the same report can go on one chart. If they
   share narrators, they must. A very large bundle can get its own sub-chart, cross-referenced to the main one.
4. **Minimise crossing lines.** Group each PCL's students under him.

### 4.2 Nodes

5. **One node = one historical person.** Merge spelling variants (ʿAbd Allāh b. Sakhbara = Abū Maʿmar) and
   split homonyms (the two Sufyāns, the two Ḥammāds). Record how you identified ambiguous names (rijāl work,
   teacher/student lists).
6. **Label each node** with the short name, death date (AH/CE) and, where it matters, the city. Example:
   `al-Aʿmash (d. 148/765), Kufa`.
7. **Compilers are terminal nodes**, drawn in a distinct shape (e.g. a box), each with a precise source
   reference: work, volume:page, hadith number, edition.

### 4.3 Lines

8. **One line = one teacher-to-student transmission**, with an arrow pointing from teacher to student.
9. **Count independent attestations**, not printings. Write the count on the line, or vary its thickness by
   count.
10. **Mark the transmission term** (`ḥaddathanā`, `akhbaranā`, `samiʿtu`, `ʿan`) on lines where it
    matters: between the CL and his informant, and for known mudallisūn.
11. **Distinguish line types** with a legend:
    - solid: complete chain;
    - dashed: dive (single strand bypassing the CL);
    - dotted, from the Prophet: mursal (reaches the Prophet without the link above);
    - dotted: partial chain (mutābaʿa, taʿlīq, "rawāhu fulān"), not aligned with certainty;
    - grey or thin: single attestation that cannot carry a CL or PCL by itself.

### 4.4 Highlighting

12. **Highlight the CL** (bold or coloured) and **mark each PCL** in a second colour. Label seeming CLs
    and spiders explicitly; do not leave the reader to infer them.
13. **Do not highlight collector-era branching** (the compilers and their teachers) as PCLs.

### 4.5 Completeness and honesty

14. **Include every chain you found**, including weak, odd and late ones. Do not filter by the classical
    grading (ṣaḥīḥ/ḍaʿīf) or by matn content before drawing. Filtering removes PCLs and can create or hide a CL.
15. **State the coverage**: which collections and editions were searched, and the search method. A missing
    collection can hide a PCL; the reader needs to know what was not searched.
16. **Show the uncertain identifications** (e.g. with a "?" on the node) instead of guessing silently.

### 4.6 Linking chart and matn

17. **Give each terminal line a siglum** (A1, A2, B1...) and use the same siglum in the matn table.
18. **Draw a synoptic matn table** next to the chart: one row per version (by siglum), one column per matn
    element, grouped by PCL. The chart is only half of an ICMA; the matn table is the other half [6, 7, 9].
19. **Mark on the chart which version each PCL carries**, e.g. a colour per version group, so that the
    reader can see whether variation follows the lines.

### 4.7 Caption

20. Every chart needs a caption that states: the report, the bundles shown, the CL(s) with dates, the
    coverage, the legend, and the date of the analysis.

---

## 5. The matn test (what the chart is for)

The chart is drawn to answer one question: **does the variation in the text follow the branches of the
tree?** [6, 7, 9]

1. For each PCL, collect the matns of all his students.
2. Split each matn into elements and fill the synoptic table (rule 18).
3. If each PCL's students share wording or elements that the other PCLs' students lack, each PCL had his own
   version, and the elements common to **all** PCLs go back to the CL. Date that core to the CL's lifetime.
4. If the wording is identical everywhere, or the variation is random across the lines, the chains may have
   been attached to a text taken from a written source. In that case the CL cannot be confirmed.
5. Test each dive the same way: compare its wording with each PCL's version.
5a. Test the attribution the same way (the raising test): count marfūʿ, mursal, mawqūf and maqṭūʿ chains per
   line. The form found in several independent lines goes back to the CL.
6. If two **independent** bundles (different Companions, different CLs, no shared narrators) yield the same
   core, the core is older than both CLs [7, 9, 10].

---

## 6. Checklist before you publish a chart

- [ ] The report and the inclusion criteria are defined in writing.
- [ ] Repeats and editions have been merged, so one transmission is one line.
- [ ] Name variants are merged, homonyms split, and uncertain identifications marked.
- [ ] Time runs top to bottom, and generations are aligned.
- [ ] Every compiler node carries an exact source reference and siglum.
- [ ] The CL, PCLs, dives, spiders and seeming CLs are marked and explained in a legend.
- [ ] Partial chains are distinguished from complete chains.
- [ ] Collector-era branching is not counted as PCLs.
- [ ] Line counts are independent attestations.
- [ ] A synoptic matn table, keyed to the sigla, accompanies the chart.
- [ ] The caption states the coverage and the interpretation used (Juynboll or Motzki/Görke).

---

## 7. Main criticisms to keep in mind

- **Spread of isnads.** Cook argued that chains were "spread" (new routes created, old ones raised) on a
  large scale. If so, a CL can be an artefact of later fabrication, not a real early teacher [8, 13].
- **Argument from silence.** Juynboll's reading of dives and single strands as fabrications assumes that
  the collectors preserved everything that existed. Motzki rejects this assumption [6].
- **The classical critics' view.** Azami and Brown argue that the convergence of chains, the madār, was
  already the object of classical criticism (the madār [14]), and that the CL need not mark the origin of a
  text [15, 16].

Your chart should make it possible to apply either reading. That is why the full data, the counts and the
coverage matter more than your conclusion.

---

## References

**Founding works on the common link**

1. Schacht, Joseph. *The Origins of Muhammadan Jurisprudence*. Oxford: Clarendon Press, 1950. Esp. pp.
   163–175 (the "common link" and the "spread of isnads").
2. Juynboll, G.H.A. *Muslim Tradition: Studies in Chronology, Provenance and Authorship of Early Ḥadīth*.
   Cambridge: Cambridge University Press, 1983. Esp. pp. 206–217.
3. Juynboll, G.H.A. "Some Isnād-Analytical Methods Illustrated on the Basis of Several Woman-Demeaning
   Sayings from Ḥadīth Literature." *al-Qanṭara* 10 (1989): 343–384. Introduces the PCL and the diving
   strand, with diagrams.
4. Juynboll, G.H.A. "Nāfiʿ, the Mawlā of Ibn ʿUmar, and His Position in Muslim Ḥadīth Literature." *Der
   Islam* 70 (1993): 207–244. Spiders and the seeming CL.

**ICMA (isnad-cum-matn analysis)**

5. Motzki, Harald. "The *Muṣannaf* of ʿAbd al-Razzāq al-Ṣanʿānī as a Source of Authentic *Aḥādīth* of the
   First Century A.H." *Journal of Near Eastern Studies* 50 (1991): 1–21.
6. Motzki, Harald. "Quo vadis Ḥadīṯ-Forschung? Eine kritische Untersuchung von G.H.A. Juynboll: 'Nāfiʿ the
   Mawlā of Ibn ʿUmar…'." *Der Islam* 73 (1996): 40–80 and 193–231. English translation in [11].
7. Motzki, Harald. "The Murder of Ibn Abī l-Ḥuqayq: On the Origin and Reliability of Some Maghāzī-Reports."
   In H. Motzki (ed.), *The Biography of Muḥammad: The Issue of the Sources*, Leiden: Brill, 2000, 170–239.
   The standard worked example of ICMA, with charts.
8. Cook, Michael. "Eschatology and the Dating of Traditions." *Princeton Papers in Near Eastern Studies* 1
   (1992): 23–47.
9. Görke, Andreas. "Eschatology, History, and the Common Link: A Study in Methodology." In H. Berg (ed.),
   *Method and Theory in the Study of Islamic Origins*, Leiden: Brill, 2003, 179–208. A reply to Cook [8],
   and a clear statement of the ICMA steps.
10. Görke, Andreas, and Gregor Schoeler. "Reconstructing the Earliest *sīra* Texts: The Hiǧra in the Corpus
    of ʿUrwa b. al-Zubayr." *Der Islam* 82 (2005): 209–220. See also their *Die ältesten Berichte über das
    Leben Muḥammads: Das Korpus ʿUrwa ibn az-Zubair*, Princeton: Darwin Press, 2008.
11. Motzki, Harald, with Nicolet Boekhoff-van der Voort and Sean W. Anthony. *Analysing Muslim Traditions:
    Studies in Legal, Exegetical and Maghāzī Ḥadīth*. Leiden: Brill, 2010. Several full ICMA studies.

**Reference works and surveys**

12. Juynboll, G.H.A. *Encyclopedia of Canonical Ḥadīth*. Leiden: Brill, 2007. The introduction is the
    fullest statement of his terms (CL, PCL, SS, dive, spider, seeming and inverted CL) and diagram
    conventions.
13. Motzki, Harald. "Dating Muslim Traditions: A Survey." *Arabica* 52 (2005): 204–253. The best single
    overview of the dating methods and the debate.
14. ʿAlī b. al-Madīnī (d. 234/849). *al-ʿIlal*. Opens with the transmitters on whom the isnads "turn"
    (madār), an early classical counterpart to the CL.
15. Brown, Jonathan A.C. *Hadith: Muhammad's Legacy in the Medieval and Modern World*. Oxford: Oneworld,
    2009 (2nd ed. 2017). The chapter on Western debates gives an accessible survey of the common-link
    theory and Muslim responses to it.
16. Azami, M.M. *On Schacht's Origins of Muhammadan Jurisprudence*. Riyadh: King Saud University / New
    York: Wiley, 1985. A critique of the common-link theory.

**Further worked examples**

- Schoeler, Gregor. *Charakter und Authentie der muslimischen Überlieferung über das Leben Mohammeds*.
  Berlin: de Gruyter, 1996. English: *The Biography of Muhammad: Nature and Authenticity*, Routledge, 2011.
- Görke, Andreas. "The Historical Tradition about al-Ḥudaybiya: A Study of ʿUrwa b. al-Zubayr's Account." In
  Motzki (ed.), *The Biography of Muḥammad*, 2000, 240–275.
- Pavlovitch, Pavel. *The Formation of the Islamic Understanding of Kalāla in the Second Century AH*.
  Leiden: Brill, 2016. A detailed modern ICMA with careful charts.
