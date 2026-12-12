"""Search the screened hadith database. Read-only, offline, no API.

  python search.py text "إنما الأعمال بالنيات"          phrase in the matn; prefixes ignored (بالنيات = النيات = نيات)
  python search.py text "إنما الأعمال بالنيات" --exact  the words exactly as written
  python search.py text "الاعمال NEAR/3 النيات" --fts     raw FTS5 query (AND, OR, NOT, NEAR, prefix*)
  python search.py text "..." --in all                     search matn, isnad and narrator names
  python search.py contains "نيات"                         a string anywhere in the matn, inside words too (fast)
  python search.py scan "هجرته.*دنيا"                      regular expression over every matn
  python search.py groups "إنما الأعمال بالنيات"         the same-hadith groups the matches fall into
  python search.py group 12345                             every report of one same-hadith group
  python search.py narrator "يحيى بن سعيد الأنصاري" --text "النيات"
  python search.py narrator --person 2538                  every chain through one Tahdhib person
  python search.py show 15975 1341                         full record(s): isnad, matn, every narrator
  python search.py books "البخاري"                         books in the database
  python search.py stats                                   coverage by wave

Common options: --limit N (default 300)  --offset N (page through long results)  --marfu  --full (complete
                chains only)  --max-death N  --ids (only report ids)  --json  --by-book (counts per book of
                ALL matches)  --groups (same-hadith groups of ALL matches)  --all (also modern collections and
                secondary editions, left out by default)
Every result ends with the total number of matches, however many rows were shown.
Output rows: id | compiler (d.) | book vol/page #no | full/PART ascription | g<same-hadith group> | chain,
Companion first | matn start
"""
import argparse
import json
import re
import sys
from collections import Counter

from icmalib import connect, light_words, normalize, normalize_words

ROW_SQL = """SELECT r.report_id, r.book_id, r.page_id, r.part, r.page_no, r.hadith_number, r.report_type,
                    r.ascription, r.narrators, r.matn, r.matn_reference, r.isnad, r.author_comment, r.c2,
                    r.recorded, r.recorded_by, r.depends_on, r.repeat_of,
                    b.title, b.author, b.death, b.kind, b.kind_by
             FROM report r JOIN book b USING (book_id)"""
ORDER = "ORDER BY coalesce(r.recorded, b.death), r.book_id, r.page_id, r.ord"
HIDDEN = "(coalesce(b.kind, '') = 'modern' OR coalesce(r.secondary, 0) = 1)"


def fts_query(con, text: str, raw: bool, where: str, exact: bool) -> str:
    """The FTS5 query. A matn search goes to the light column (prefixes stripped) unless exact."""
    col = "light" if where == "matn" and not exact else where
    if raw:
        q = normalize(text)
        if col == "light":   # map the Arabic words of the query, keep its operators and quotes
            q = re.sub(r"[ء-ي]+", lambda m: light_words(con, m.group(0)), q)
    else:
        words = normalize_words(text)
        if col == "light":
            words = light_words(con, words)
        if not words.split():
            sys.exit("empty query")
        q = '"' + words + '"'
    return q if where == "all" else f"{col}: ({q})"


def filters(a) -> tuple[str, list]:
    cond, args = [], []
    if a.marfu:
        cond.append("r.ascription = 'marfu'")
    if a.full:
        cond.append("r.report_type = 'full_isnad'")
    if a.max_death:
        cond.append("coalesce(r.recorded, b.death) <= ?")
        args.append(a.max_death)
    if not a.all:
        cond.append(f"NOT {HIDDEN}")
    return ("".join(f" AND {c}" for c in cond)), args


def short_chain(narrators: str, keep: int = 6) -> str:
    names = [n.strip() for n in (narrators or "").split(">") if n.strip()]
    names.reverse()  # Companion side first
    if len(names) > keep:
        names = names[:keep - 1] + ["…", names[-1]]
    return " ← ".join(names)  # read: Companion ← Successor ← … ← compiler's informant


def ref(r) -> str:
    vol = f"{r['part']}/" if r["part"] and str(r["part"]).strip() not in ("", "0", "الكتاب") else ""
    no = f" #{r['hadith_number']}" if r["hadith_number"] else ""
    return f"{vol}{r['page_no']}{no}"


def who(r) -> str:
    """'أحمد بن حنبل (d.241)', or with the year the report was really written down."""
    s = f"{r['author']} (d.{r['death']}"
    if r["recorded_by"]:
        s += f"; added by {r['recorded_by']} d.{r['recorded']}"
    elif r["kind"] in ("compiled", "recorded") and r["kind_by"]:
        s += f"; written down by {r['kind_by']}" + (f" d.{r['recorded']}" if r["recorded"] else "")
    elif r["kind"] in ("modern", "attributed"):
        s += f"; {r['kind'].upper()}"
    return s + ")"


def footer(n_rows: int, a, total: int, hidden: int) -> None:
    first = a.offset + 1 if n_rows else 0
    msg = f"-- {first}–{a.offset + n_rows} of {total:,} reports"
    if total > a.offset + n_rows:
        msg += f" (next page: --offset {a.offset + n_rows}; --by-book or --groups for an overview of all)"
    if hidden:
        msg += f"; {hidden:,} more in modern collections or secondary editions (--all)"
    print(msg)


def emit(rows, a, total: int, hidden: int) -> None:
    rows = list(rows)
    if a.ids:
        print(" ".join(str(r["report_id"]) for r in rows))
        if total > a.offset + len(rows):
            print(f"-- {len(rows)} of {total:,} ids (next page: --offset {a.offset + len(rows)})")
        return
    if a.json:
        print(json.dumps({"total": total, "offset": a.offset, "rows": [dict(r) for r in rows]},
                         ensure_ascii=False, indent=1))
        return
    for r in rows:
        matn = normalize_words(r["matn"]) or f"[{r['matn_reference'] or 'no matn located'}]"
        print(f"{r['report_id']} | {who(r)} | {r['title'][:40]} {ref(r)} | "
              f"{'full' if r['report_type'] == 'full_isnad' else 'PART'} {r['ascription']} | "
              f"g{r['c2'] or '-'} | {short_chain(r['narrators'])} | {matn[:a.width]}")
    footer(len(rows), a, total, hidden)


def by_book(con, where_ids: str, params: list, f: str, fargs: list, hidden: int) -> None:
    rows = con.execute(f"""SELECT min(coalesce(r.recorded, b.death)) d, b.author, b.title, b.book_id, count(*) n
                           FROM report r JOIN book b USING (book_id) WHERE {where_ids} {f}
                           GROUP BY b.book_id ORDER BY d, b.book_id""", [*params, *fargs]).fetchall()
    for d, au, t, bid, n in rows:
        print(f"{n:5}  d.{d or 0:<4} {au} — {t} [{bid}]")
    print(f"-- {sum(r[4] for r in rows):,} reports in {len(rows)} books"
          + (f"; {hidden:,} more in modern collections or secondary editions (--all)" if hidden else ""))


def groups_of(con, where_ids: str, params: list, f: str, fargs: list, a) -> None:
    """The same-hadith groups (report.c2) of all the matches: how many matched, how big the group is."""
    hits = Counter(c for (c,) in con.execute(f"SELECT r.c2 FROM report r JOIN book b USING (book_id) "
                                             f"WHERE {where_ids} {f}", [*params, *fargs]))
    total = sum(hits.values())
    print("group | matched / in group | books | Companions | best CL candidate | sample")
    shown = 0
    for c2, n in hits.most_common():
        if c2 is None:
            continue
        if shown >= a.limit:
            break
        g = con.execute("SELECT * FROM hadith_group WHERE c2 = ?", (c2,)).fetchone()
        if g is None:
            print(f"g{c2} | {n} / 1 | | | | (a single report)")
        else:
            print(f"g{c2} | {n} / {g['reports']} | {g['books']} | {(g['companions'] or '')[:70]} | "
                  f"{g['top_cl'] or '-'} | {normalize_words(g['sample_matn'])[:a.width]}")
        shown += 1
    print(f"-- {total:,} matches in {len(hits):,} groups"
          + (f" ({hits[None]} without a group)" if hits.get(None) else "")
          + ". A group gathers versions of one hadith by shared wording; list one with: group ID (--ids for its ids)")


def run_ids_query(con, a, where_ids: str, params: list) -> None:
    """Shared by every search: the total, then a page of rows, the counts per book, or the groups."""
    f, fargs = filters(a)
    hidden = 0 if a.all else con.execute(
        f"SELECT count(*) FROM report r JOIN book b USING (book_id) WHERE {where_ids} AND {HIDDEN}",
        params).fetchone()[0]
    if a.by_book:
        return by_book(con, where_ids, params, f, fargs, hidden)
    if a.groups:
        return groups_of(con, where_ids, params, f, fargs, a)
    total = con.execute(f"SELECT count(*) FROM report r JOIN book b USING (book_id) WHERE {where_ids} {f}",
                        [*params, *fargs]).fetchone()[0]
    rows = con.execute(f"{ROW_SQL} WHERE {where_ids} {f} {ORDER} LIMIT ? OFFSET ?",
                       [*params, *fargs, a.limit, a.offset])
    emit(rows, a, total, hidden)


def cmd_text(con, a) -> None:
    q = fts_query(con, a.query, a.fts, a.where, a.exact)
    run_ids_query(con, a, "r.report_id IN (SELECT rowid FROM report_fts WHERE report_fts MATCH ?)", [q])
    if not a.exact and a.where == "matn" and not a.fts and not (a.ids or a.json):
        lw, nw = light_words(con, normalize_words(a.query)), normalize_words(a.query)
        if lw != nw:
            print(f"   (prefixes ignored: searched «{lw}»; --exact for «{nw}» only)")


def cmd_contains(con, a) -> None:
    s = normalize_words(a.text)
    if len(s) < 3:
        sys.exit("contains needs at least 3 letters")
    run_ids_query(con, a, "r.report_id IN (SELECT rowid FROM matn_tri WHERE matn_tri MATCH ?)",
                  ['"' + s.replace('"', '""') + '"'])


def required_literal(pattern: str) -> str:
    """The longest run of plain characters every match must contain (top level of the regex), used to narrow
    the scan with the trigram index; '' when there is none of 3+ letters (then every matn is read)."""
    try:
        import re._parser as sre  # Python 3.11+
        from re import _constants as C
    except ImportError:  # pragma: no cover  (Python < 3.11)
        import sre_parse as sre
        import sre_constants as C
    try:
        parsed = sre.parse(pattern)
    except re.error:
        return ""
    if any(op == C.BRANCH for op, _ in parsed):
        return ""
    best, run = "", ""
    for op, av in parsed:
        if op == C.LITERAL:
            run += chr(av)
            continue
        best = max(best, run, key=len)
        run = ""
    best = max(best, run, key=len).strip()
    return best if len(best) >= 3 else ""


def cmd_scan(con, a) -> None:
    pat = re.compile(normalize(a.pattern))
    lit = normalize_words(required_literal(normalize(a.pattern)))
    if len(lit) >= 3:
        cur = con.execute("SELECT r.report_id, r.matn FROM report r WHERE r.report_id IN "
                          "(SELECT rowid FROM matn_tri WHERE matn_tri MATCH ?)", ['"' + lit.replace('"', '""') + '"'])
    else:
        cur = con.execute("SELECT r.report_id, r.matn FROM report r")
    hits = [rid for rid, m in cur if m and pat.search(normalize_words(m))]
    con.execute("CREATE TEMP TABLE IF NOT EXISTS hits (id INTEGER PRIMARY KEY)")
    con.execute("DELETE FROM temp.hits")
    con.executemany("INSERT INTO temp.hits VALUES (?)", [(h,) for h in hits])
    run_ids_query(con, a, "r.report_id IN (SELECT id FROM temp.hits)", [])


def cmd_narrator(con, a) -> None:
    if a.person:
        where, params = "r.report_id IN (SELECT n.report_id FROM narrator n WHERE n.person_id = ?)", [a.person]
        p = con.execute("SELECT * FROM person WHERE person_id = ?", (a.person,)).fetchone()
        if p and not (a.ids or a.json):
            print(f"person {a.person}: {p['name']} (Tahdhib no. {p['entry_no']}; {p['grade'] or '-'}; d. "
                  f"{p['death'] or '?'})")
            names = con.execute("SELECT full_name, count(*) n FROM narrator WHERE person_id = ? GROUP BY 1 "
                                "ORDER BY n DESC LIMIT 15", (a.person,)).fetchall()
            print("written as: " + "; ".join(f"{x['full_name']} ({x['n']})" for x in names))
    else:
        if not a.name:
            sys.exit("give a name or --person ID")
        name = normalize_words(a.name)
        cond = "n.name_norm = ?" if a.exact else "n.name_norm LIKE ?"
        arg = name if a.exact else f"%{name}%"
        where, params = f"r.report_id IN (SELECT n.report_id FROM narrator n WHERE {cond})", [arg]
        if not a.ids and not a.json:
            names = con.execute(f"SELECT n.full_name, n.person_id, count(*) c FROM narrator n WHERE {cond} "
                                "GROUP BY 1, 2 ORDER BY c DESC LIMIT 15", [arg]).fetchall()
            print("names matched: " + "; ".join(
                f"{x['full_name']}{' [person ' + str(x['person_id']) + ']' if x['person_id'] else ''} ({x['c']})"
                for x in names))
    if a.text:
        where += " AND r.report_id IN (SELECT rowid FROM report_fts WHERE report_fts MATCH ?)"
        params.append(fts_query(con, a.text, a.fts, "matn", a.exact))
    run_ids_query(con, a, where, params)


def cmd_group(con, a) -> None:
    g = con.execute("SELECT * FROM hadith_group WHERE c2 = ?", (a.c2,)).fetchone()
    if g and not (a.ids or a.json):
        print(f"group g{a.c2}: {g['reports']} reports in {g['books']} books; Companions: {g['companions']}; "
              f"best CL candidate: {g['top_cl'] or '-'}")
    run_ids_query(con, a, "r.c2 = ?", [a.c2])


def cmd_show(con, a) -> None:
    for rid in a.ids_:
        r = con.execute(f"{ROW_SQL} WHERE r.report_id = ?", (rid,)).fetchone()
        if not r:
            print(f"{rid}: not found\n")
            continue
        print(f"=== {rid}  {who(r)}, {r['title']} {ref(r)}")
        print(f"    https://shamela.ws/book/{r['book_id']}/{r['page_id']}   {r['report_type']} {r['ascription']}"
              f"   group g{r['c2'] or '-'}")
        if r["depends_on"]:
            print(f"    quoted from an earlier book of the database: report {r['depends_on']}")
        if r["repeat_of"]:
            print(f"    the same hadith with the same chain earlier in this book: report {r['repeat_of']}")
        print(f"ISNAD: {r['isnad']}")
        print(f"MATN:  {r['matn'] or '-'}")
        if r["matn_reference"]:
            print(f"REF:   {r['matn_reference']}")
        if r["author_comment"]:
            print(f"NOTE:  {r['author_comment']}")
        for n in con.execute("""SELECT n.pos, n.written, n.full_name, n.term, n.role, n.person_id, n.person_how,
                                       n.link, p.entry_no, p.death, p.grade FROM narrator n
                                LEFT JOIN person p USING (person_id) WHERE n.report_id = ? ORDER BY n.pos""", (rid,)):
            tag = ""
            if n["role"] and n["role"] != "narrator":
                tag = f"  ({n['role']}: not part of the chain)"
            elif n["person_id"]:
                tag = (f"  [person {n['person_id']}: Tahdhib no. {n['entry_no']}, d. {n['death'] or '?'}, "
                       f"{n['grade'] or '-'}; {n['person_how']}]")
            link = "  ⚠ not in Tahdhib's lists with the next narrator" if n["link"] == "unlisted" else ""
            print(f"   {n['pos']:>2}. {n['term'] or '':<12} {n['written']}  =>  {n['full_name']}{tag}{link}")
        print()


def cmd_books(con, a) -> None:
    q = normalize_words(a.query)
    for b in con.execute("SELECT * FROM book WHERE reports > 0 ORDER BY death, book_id"):
        if normalize_words(f"{b['title']} {b['author']}").find(q) >= 0:
            extra = f"; {b['kind']}: {b['kind_note']}" if b["kind"] else ""
            if b["edition_of"]:
                extra += f"; secondary edition of [{b['edition_of']}]"
            print(f"[{b['book_id']}] d.{b['death']} {b['author']} — {b['title']}  "
                  f"(wave {b['wave']}, {b['reports']:,} reports, {b['pages_done']}/{b['pages']} pages screened"
                  f"{extra})")


def cmd_stats(con, a) -> None:
    meta = {k: json.loads(v) for k, v in con.execute("SELECT k, v FROM meta")}
    print(json.dumps(meta, ensure_ascii=False, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--limit", type=int, default=300)
        p.add_argument("--offset", type=int, default=0)
        p.add_argument("--marfu", action="store_true")
        p.add_argument("--full", action="store_true")
        p.add_argument("--max-death", type=int)
        p.add_argument("--ids", action="store_true")
        p.add_argument("--json", action="store_true")
        p.add_argument("--by-book", action="store_true")
        p.add_argument("--groups", action="store_true", help="summarize the same-hadith groups of all matches")
        p.add_argument("--all", action="store_true", help="include modern collections and secondary editions")
        p.add_argument("--width", type=int, default=110, help="matn characters shown per row")
        return p

    def textual(p):
        p.add_argument("query")
        p.add_argument("--fts", action="store_true", help="treat the query as FTS5 syntax")
        p.add_argument("--exact", action="store_true", help="match the words exactly, prefixes included")
        p.add_argument("--in", dest="where", choices=["matn", "isnad", "narrators", "all"], default="matn")

    textual(common(sub.add_parser("text")))
    textual(common(sub.add_parser("groups")))
    common(sub.add_parser("contains")).add_argument("text")
    common(sub.add_parser("scan")).add_argument("pattern")
    p = common(sub.add_parser("narrator"))
    p.add_argument("name", nargs="?")
    p.add_argument("--person", type=int, help="a Tahdhib person id (shown by show and analyse)")
    p.add_argument("--exact", action="store_true")
    p.add_argument("--text", help="also require this phrase in the matn")
    p.add_argument("--fts", action="store_true")
    common(sub.add_parser("group")).add_argument("c2", type=int)
    p = sub.add_parser("show")
    p.add_argument("ids_", nargs="+", type=int, metavar="ID")
    sub.add_parser("books").add_argument("query")
    sub.add_parser("stats")
    a = ap.parse_args()
    if a.cmd == "groups":
        a.groups = True
    con = connect()
    {"text": cmd_text, "groups": cmd_text, "contains": cmd_contains, "scan": cmd_scan, "narrator": cmd_narrator,
     "group": cmd_group, "show": cmd_show, "books": cmd_books, "stats": cmd_stats}[a.cmd](con, a)


if __name__ == "__main__":
    main()
