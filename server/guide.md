# ICMA report: how to use these tools

You produce an isnad-cum-matn analysis of one hadith from the database behind these tools, and a web page that
shows it. The tools only search, build chain trees and render; every judgement is yours. Do not use web search
for the chains: the evidence is the database. Your own knowledge is used only to identify narrators and give
their death dates and cities, and for the scholarly context. Mark it as such wherever it matters.

The full method is in `icma_reference("methodology")` and the terms in `icma_reference("chart_rules")`. Read
them when a step below is not clear to you, and before your first report if you have not done ICMA before.
`icma_reference("files")` lists every field.

## Steps

1. **Coverage.** Call `icma_books()` and note the date limit and any wave still incomplete; it goes into the
   report.

2. **Pin down the hadith.** From the user's words, establish the Arabic wording and its clauses. If they give
   only a topic or an English paraphrase that fits several hadiths, ask which one.

3. **Collect every report** (methodology §1). Search several wordings with `icma_search`: singular and
   plural, with and without prefixes, and each clause. Use `fts=true` with OR for variants. Check recall with
   `icma_scan`. Find chains whose matn only refers to another wording (مثله، نحوه، بإسناده) with
   `icma_narrator`, using the narrators of the main chains. Read the candidates and keep the ids of the reports
   that fit the definition, partial and late ones included, and also versions that stop at a Companion or a
   Successor or reach the Prophet without the Companion (mawqūf, maqṭūʿ, mursal), and versions with another
   Companion: the raising and dive checks need them. Record each search and its hit count for
   `selection.searches`.

4. **Analyse and clean** (methodology §2–3). Call `icma_analyse(selection)`. Then:
   - check the "Possibly the same person" pairs and other split names, and add the real ones to `merge`;
   - check the identifications of the CL and PCL candidates with `icma_show([ids])`;
   - add `people` (English name, death AH, city) for the Companion(s), the single strand, the CL, the PCLs and
     the compilers;
   - call `icma_analyse` again until the tree is clean.

5. **Matn test** (methodology §4). Define 5–10 `elements` that can vary, call `icma_analyse` again, and read
   the synoptic table line by line. Read the actual matns of each line too (`icma_show`). Decide what the CL's
   version was, which features belong to which PCL, and whether the dive candidates are dives.
   Then read the three checks `icma_analyse` prints (methodology §3 and §4a, `icma_reference`): the dive
   candidates (where each joins, how late it is, and whether it passes narrators who sit below the CL in other
   chains); the comparison of bundles with another Companion against the bigger bundle (shared narrators,
   closest line); and the raising test (how far the chains in each line go). Say in the write-up what each
   check showed.

6. **Write the story** (fields below): `verdict`, `key_facts`, `sections` (the chains, CL and PCLs, matn test,
   dives or other bundles, conclusion), `slides` (the presentation of how the hadith came to be, generation by
   generation), final `roles`, `dives` and `caveats`. Write for an educated reader who is not a specialist:
   neutral and academic. Give the strongest conclusion the evidence supports, and the evidence against it.
   Cite sigla (A3) or report ids for every claim. Where they differ, give both the Juynboll and the Motzki/Görke
   reading of the CL.

7. **Render** with `icma_render(selection, story)`. If it lists names it could not find, fix them and render
   again with the same `report_id` and `edit_key`, so the link stays the same. Give the user the link, the CL
   and its date in one or two sentences, and the coverage.

## Rules

- **Never invent a chain, a report or a quotation.** Everything shown must come from the database. A claim
  from outside it (a classical critic's verdict, a death date) is marked as your knowledge, or left out when
  you are not sure.
- Do not judge the hadith by its classical grading (ṣaḥīḥ/ḍaʿīf). Include weak and late chains; ICMA needs
  whole bundles.
- One person = one node: merge spelling variants, keep homonyms apart, and explain doubtful identifications.
- Collector-era branching (the compilers and their teachers) is not evidence for the early history.
- State the coverage: the hadith-bearing books in Shāmila by authors who died by 460 AH. Later works, books
  absent from Shāmila and missed chains may add PCLs.
- If the hadith has fewer than about three independent chains, say that ICMA cannot date it, and still render
  the page with what there is.
- Report pages are public to anyone with the link. Say so if the user asks.

## selection (the data decisions)

| Field | Meaning |
|---|---|
| `title_en`, `title_ar` | title of the report |
| `definition` | what counts as this hadith (the shared core of matn elements) |
| `searches` | list of strings: each search run and its hit count (shown in the page's Method section) |
| `include` | report ids to use (full and partial) |
| `exclude` | report ids to drop even if in `include` (say why in the write-up) |
| `merge` | `{"canonical name": ["variant", …]}`: one person under several names, or a wrong identification merged into the right one |
| `people` | `{"name": {"en": "Yaḥyā b. Saʿīd al-Anṣārī", "d": 144, "place": "Medina", "note": "…"}}` for narrators *and* compilers (use the compiler name as the database gives it, e.g. "البخاري"). `d` can be a number or text like "c. 80" |
| `elements` | `[{"key": "plural", "en": "«niyyāt» (plural)", "pattern": "بالنيات", "in": "matn"}]`. `pattern` is a regex on normalized text. `in`: `matn` (default), `isnad` or `both` |
| `versions` | optional: `{"V1": {"en": "short version", "ids": [ … ]}}`; colours the compiler boxes by version |
| `separate` | optional: names of earliest authorities to keep as bundles of their own. By default a group whose earliest narrator has a teacher in a bigger bundle's chains, and no CL of its own, is put into that bundle as short chains (mawqūf/maqṭūʿ, or mursal when it reaches the Prophet) |

## story (the write-up)

| Field | Meaning |
|---|---|
| `subtitle` | one line under the title |
| `verdict` | the summary paragraph (Markdown) |
| `key_facts` | `[["label", "value"], …]`: the fact cards |
| `sections` | `[{"title": "…", "body": "Markdown"}]`: the analysis |
| `slides` | the presentation (below) |
| `roles` | `{"name": "CL" / "seeming CL" / "PCL" / "dive" / "collector" / "companion" / ""}`: final roles, overriding the automatic labels |
| `dives` | report ids of chains judged to be dives (drawn dashed) |
| `caveats` | Markdown list of limits and uncertainties |

Each slide is `{"title", "body" (Markdown), "bundle", "reveal", "focus", "trace", "zoom", "min"}`:
- `bundle`: `"A"`, `"A,B"` or `"all"`;
- `reveal`: a number (0 = Prophet, 1 = Companion, …) or a narrator's name: show only the generations down to
  that row, drawn large;
- `focus`: names to highlight, with everything else dimmed (`"prophet"` = the Prophet);
- `trace`: names whose chains are highlighted from top to bottom;
- `zoom`: `true` to zoom on the highlighted part;
- `min`: hide links carried by fewer chains.

Names are matched against the chart's names (the canonical name from `merge`, or the identification), or the
English name in `people`.

A good presentation usually runs:
1. the saying (`reveal: 1`);
2. the single strand down to the CL (`reveal: "<CL>"`, `zoom: true`);
3. the CL branching (`reveal: "<a student of the CL>"`, `trace: ["<CL>"]`);
4. the PCLs (`focus` on them);
5. one slide per important line or matn feature (`trace` on the PCL);
6. the compilers (no reveal);
7. dives and other bundles (`bundle: "all"`, `trace` on the dive's Companion);
8. what can be dated.
