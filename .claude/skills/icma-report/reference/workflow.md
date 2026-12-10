# Commands and files

All scripts are in `scripts/`, use only the Python standard library (3.9+), and run offline. Run them from any
folder. In the commands below, `python` means Python 3 and `S` is the skill's `scripts/` folder.

## The database

`python S/setup_db.py` downloads `hadith_icma.sqlite` once (≈100 MB download, ≈700 MB unpacked) and prints
the coverage. It is saved to `<repo>/data/` (or the path in the `ICMA_DB` environment variable).
It then runs `check_updates.py`, which compares the skill's `VERSION` with the one on GitHub's main branch
and the database's `meta.version` (`db-YYYY-MM-DD`) with the latest release tag, and prints the changelog
entries that are newer than this copy. `--force` downloads the newest database again; `--no-check` skips the
check. `meta.schema` is the table layout; the scripts stop with a message if it is older than `DB_SCHEMA` in
`icmalib.py`.

| Table | Contents |
|---|---|
| `book` | Shamela book id, title, author, author's death (AH), wave, pages screened |
| `report` | one row per report: book and page (`https://shamela.ws/book/<book_id>/<page_id>`), volume/page, hadith number, `report_type` (`full_isnad` / `partial_isnad`), `ascription` (`marfu` / `mawquf` / `maqtu` / `other`), `isnad`, `matn`, `matn_reference` (مثله، نحوه…), `author_comment`, `narrators` ("informant > … > Companion") |
| `narrator` | one row per link: `pos` (1 = the compiler's informant … last = the Companion), `written` (as in the text), `full_name` (identification), `term` (حدثنا / عن…), `name_norm` |
| `report_fts` | full-text index on normalized matn, isnad and narrator names |
| `wave`, `meta` | coverage and build date |

Everything in `report` and `narrator` was extracted automatically page by page. The text of `isnad` and
`matn` is cut from the printed page; identifications in `full_name` are the model's and can be wrong.

## search.py

```
python S/search.py text "إنما الأعمال بالنيات"                  phrase in the matn
python S/search.py text "بالنية OR بالنيات OR بالنيه" --fts      FTS5 syntax: OR, AND, NOT, NEAR/n, prefix*
python S/search.py text "…" --in all                            matn + isnad + narrator names
python S/search.py scan "هجرته.*دنيا"                            regex over all matns (≈30 s; best recall)
python S/search.py narrator "يحيى بن سعيد الانصاري" --text "النيات"
python S/search.py show 15975 228669                            full records with every narrator link
python S/search.py books "مسند"                                  books and their coverage
python S/search.py stats                                        database coverage
```

Options: `--limit N` (default 300), `--marfu`, `--full` (complete chains only), `--max-death N`,
`--by-book` (counts per book), `--ids` (ids only, for copying into `include`), `--json`, `--width N`.
Output rows: `id | compiler (d.) | book vol/page #no | full/PART ascription | chain, Companion first | matn`.

## icma.py

```
python S/icma.py new SLUG                 creates <repo>/reports/SLUG/selection.json and story.json
python S/icma.py analyse SLUG             prints bundles, trees, CL/PCL candidates, dive candidates and
                                          alternative routes, the raising test, other-Companion bundles
                                          compared with the bigger ones, name-variant suspects, synoptic
                                          table; writes analysis.json
python S/icma.py render SLUG              analyses again and writes reports/SLUG/index.html
```

`SLUG` can also be a path to the report folder. `--max-lines N` shows more of each tree.

### selection.json (the data decisions)

| Field | Meaning |
|---|---|
| `title_en`, `title_ar` | title of the report |
| `definition` | what counts as this hadith (shared core of matn elements) |
| `searches` | list of strings: each search run and its hit count (shown in the page's Method section) |
| `include` | report ids to use (full and partial) |
| `exclude` | report ids to drop even if in `include` (say why in the write-up) |
| `merge` | `{"canonical name": ["variant", …]}`: one person under several names, or a wrong identification merged into the right one |
| `people` | `{"name": {"en": "Yaḥyā b. Saʿīd al-Anṣārī", "d": 144, "place": "Medina", "note": "…"}}` for narrators *and* compilers (use the compiler name as the database gives it, e.g. "البخاري"). `d` can be a number or text like "c. 80" |
| `elements` | `[{"key": "plural", "en": "«niyyāt» (plural)", "pattern": "بالنيات", "in": "matn"}]`. `pattern` is a regex on normalized text (no diacritics, ا for أإآ, ي for ى, ه for ة). `in`: `matn` (default), `isnad` or `both` |
| `versions` | optional: `{"V1": {"en": "short version", "ids": [ … ]}}`; colours the compiler boxes by version |
| `separate` | optional: names of earliest authorities to keep as bundles of their own. By default a group whose earliest narrator has a teacher in a bigger bundle's chains, and no CL of its own, is put into that bundle as short chains (mawqūf/maqṭūʿ, or mursal when it reaches the Prophet) |

### story.json (the write-up)

| Field | Meaning |
|---|---|
| `subtitle` | one line under the title |
| `verdict` | the summary paragraph (Markdown) |
| `key_facts` | `[["label", "value"], …]`: the fact cards; if empty, counts are generated |
| `sections` | `[{"title": "…", "body": "Markdown"}]`: the analysis (Markdown supports **bold**, *italic*, lists, tables, `> quotes`, links) |
| `slides` | the presentation, see below; if empty, a basic tour is generated |
| `roles` | final roles: `{"name": "CL" / "seeming CL" / "PCL" / "dive" / "collector" / "companion" / ""}`; overrides the automatic labels |
| `dives` | report ids of chains judged to be dives (drawn dashed) |
| `caveats` | Markdown list of limits and uncertainties |

### Slides

Each slide: `{"title", "body" (Markdown), "bundle", "reveal", "focus", "trace", "zoom", "min"}`.

- `bundle`: `"A"`, `"A,B"` or `"all"`. Use one bundle to tell its story, `"all"` for the whole picture or a dive.
- `reveal`: a number (0 = Prophet, 1 = Companion, …) or a narrator's name: show only the generations down to
  that row. This lays the chart out again for the rows shown, so early generations are drawn large. Use it to
  build the story generation by generation.
- `focus`: names to highlight; everything else is dimmed. `"prophet"` = the Prophet.
- `trace`: names whose chains are highlighted from top to bottom (e.g. a PCL and all his lines).
- `zoom`: `true` to zoom on the highlighted part.
- `min`: hide links carried by fewer chains (for crowded bundles).

Names are matched after normalization against the chart's names (the canonical name from `merge`, or
`full_name`), or against the English name in `people`. `render` warns about names it cannot find.

A good presentation for "how the hadith came to be" usually runs:
1. the saying (`reveal: 1`);
2. the single strand down to the CL (`reveal: "<CL>"`, `zoom: true`);
3. the CL branching (`reveal: "<a student of the CL>"`, `trace: ["<CL>"]`);
4. the PCLs (`focus` on them);
5. one slide per important line or matn feature (`trace` on the PCL);
6. the compilers (no reveal);
7. dives and other bundles (`bundle: "all"`, `trace` on the dive's Companion);
8. what can be dated.

## The page

`index.html` is a single file with no external dependencies: open it in any browser, or send it to someone.
Sections: Overview, How it came to be (the presentation), ICMA chart (bundle selector, minimum chains,
English names, zoom, click a box for its chains), Analysis, Matn comparison, Sources (every report with the
Shamela link), Method & coverage.

Link parameters: `?slide=3` opens the presentation at slide 3; `&present` opens it full screen; `?static`
turns off animation (it is also off when the system asks for reduced motion). Keys in the presentation:
→ / Space next, ← back, F full screen, Esc leave full screen.
