"""Search the screened hadith database. Read-only, offline, no API.

  python search.py text "إنما الأعمال بالنيات"          phrase in the matn (letters/diacritics normalized)
  python search.py text "الاعمال NEAR/3 النيات" --fts     raw FTS5 query (AND, OR, NOT, NEAR, prefix*)
  python search.py text "..." --in all                     search matn, isnad and narrator names
  python search.py scan "هجرته.*دنيا"                      regex over every normalized matn (slow, best recall)
  python search.py narrator "يحيى بن سعيد الأنصاري" --text "النيات"
  python search.py show 15975 1341                         full record(s): isnad, matn, every narrator
  python search.py books "البخاري"                         books in the database (id, author, death, reports)
  python search.py stats                                   coverage by wave

Common options: --limit N (default 300)  --marfu  --full (complete chains only)  --max-death N
                --ids (print only report ids)  --json  --by-book (counts per book instead of rows)
Output rows: id | compiler (d.) | book vol/page #no | type asc | chain, Companion first | matn start
"""
import argparse
import json
import re
import sys
from collections import Counter

from icmalib import connect, normalize, normalize_words

ROW_SQL = """SELECT r.report_id, r.book_id, r.page_id, r.part, r.page_no, r.hadith_number, r.report_type,
                    r.ascription, r.narrators, r.matn, r.matn_reference, r.isnad, r.author_comment,
                    b.title, b.author, b.death
             FROM report r JOIN book b USING (book_id)"""


def fts_query(text: str, raw: bool, where: str) -> str:
    if raw:
        q = normalize(text)
    else:
        words = normalize_words(text).split()
        if not words:
            sys.exit("empty query")
        q = '"' + " ".join(words) + '"'
    return q if where == "all" else f"{where}: ({q})"


def filters(a) -> tuple[str, list]:
    cond, args = [], []
    if a.marfu:
        cond.append("r.ascription = 'marfu'")
    if a.full:
        cond.append("r.report_type = 'full_isnad'")
    if a.max_death:
        cond.append("b.death <= ?")
        args.append(a.max_death)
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


def emit(rows, a) -> None:
    rows = list(rows)
    if a.ids:
        print(" ".join(str(r["report_id"]) for r in rows))
        return
    if a.json:
        print(json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=1))
        return
    if a.by_book:
        c = Counter((r["death"] or 0, r["author"], r["title"], r["book_id"]) for r in rows)
        for (d, au, t, bid), n in sorted(c.items()):
            print(f"{n:5}  d.{d:<4} {au} — {t} [{bid}]")
        print(f"{len(rows)} reports in {len(c)} books")
        return
    for r in rows:
        matn = normalize_words(r["matn"]) or f"[{r['matn_reference'] or 'no matn located'}]"
        print(f"{r['report_id']} | {r['author']} (d.{r['death']}) | {r['title'][:40]} {ref(r)} | "
              f"{'full' if r['report_type'] == 'full_isnad' else 'PART'} {r['ascription']} | "
              f"{short_chain(r['narrators'])} | {matn[:a.width]}")
    print(f"-- {len(rows)} reports in {len({r['book_id'] for r in rows})} books"
          + (f" (limit {a.limit} reached: raise --limit)" if len(rows) >= a.limit else ""))


def cmd_text(con, a) -> None:
    f, args = filters(a)
    q = fts_query(a.query, a.fts, a.where)
    rows = con.execute(f"""{ROW_SQL} WHERE r.report_id IN (SELECT rowid FROM report_fts WHERE report_fts MATCH ?)
                           {f} ORDER BY b.death, r.book_id, r.page_id, r.ord LIMIT ?""", [q, *args, a.limit])
    emit(rows, a)


def cmd_scan(con, a) -> None:
    pat = re.compile(normalize(a.pattern))
    f, args = filters(a)
    hits = []
    for rid, m in con.execute(f"SELECT r.report_id, r.matn FROM report r JOIN book b USING (book_id) WHERE 1 {f}",
                              args):
        if m and pat.search(normalize_words(m)):
            hits.append(rid)
            if len(hits) >= a.limit:
                break
    rows = con.execute(f"{ROW_SQL} WHERE r.report_id IN ({','.join(map(str, hits)) or 0}) "
                       "ORDER BY b.death, r.book_id, r.page_id, r.ord")
    emit(rows, a)


def cmd_narrator(con, a) -> None:
    name = normalize_words(a.name)
    f, args = filters(a)
    cond = "n.name_norm = ?" if a.exact else "n.name_norm LIKE ?"
    sql = f"""{ROW_SQL} WHERE r.report_id IN (SELECT n.report_id FROM narrator n WHERE {cond}) {f}"""
    params = [name if a.exact else f"%{name}%", *args]
    if a.text:
        sql += " AND r.report_id IN (SELECT rowid FROM report_fts WHERE report_fts MATCH ?)"
        params.append(fts_query(a.text, a.fts, "matn"))
    if not a.ids and not a.json:
        names = con.execute(f"SELECT full_name, count(*) n FROM narrator n WHERE {cond} GROUP BY 1 "
                            "ORDER BY n DESC LIMIT 15", [params[0]]).fetchall()
        print("names matched: " + "; ".join(f"{x['full_name']} ({x['n']})" for x in names))
    rows = con.execute(sql + " ORDER BY b.death, r.book_id, r.page_id LIMIT ?", [*params, a.limit])
    emit(rows, a)


def cmd_show(con, a) -> None:
    for rid in a.ids_:
        r = con.execute(f"{ROW_SQL} WHERE r.report_id = ?", (rid,)).fetchone()
        if not r:
            print(f"{rid}: not found\n")
            continue
        print(f"=== {rid}  {r['author']} (d.{r['death']}), {r['title']} {ref(r)}")
        print(f"    https://shamela.ws/book/{r['book_id']}/{r['page_id']}   {r['report_type']} {r['ascription']}")
        print(f"ISNAD: {r['isnad']}")
        print(f"MATN:  {r['matn'] or '-'}")
        if r["matn_reference"]:
            print(f"REF:   {r['matn_reference']}")
        if r["author_comment"]:
            print(f"NOTE:  {r['author_comment']}")
        for n in con.execute("SELECT pos, written, full_name, term FROM narrator WHERE report_id=? ORDER BY pos",
                             (rid,)):
            print(f"   {n['pos']:>2}. {n['term'] or '':<12} {n['written']}  =>  {n['full_name']}")
        print()


def cmd_books(con, a) -> None:
    q = f"%{normalize_words(a.query)}%"
    for b in con.execute("SELECT * FROM book WHERE reports > 0 ORDER BY death, book_id"):
        if normalize_words(f"{b['title']} {b['author']}").find(q.strip('%')) >= 0:
            print(f"[{b['book_id']}] d.{b['death']} {b['author']} — {b['title']}  "
                  f"(wave {b['wave']}, {b['reports']:,} reports, {b['pages_done']}/{b['pages']} pages screened)")


def cmd_stats(con, a) -> None:
    meta = {k: json.loads(v) for k, v in con.execute("SELECT k, v FROM meta")}
    print(json.dumps(meta, ensure_ascii=False, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--limit", type=int, default=300)
        p.add_argument("--marfu", action="store_true")
        p.add_argument("--full", action="store_true")
        p.add_argument("--max-death", type=int)
        p.add_argument("--ids", action="store_true")
        p.add_argument("--json", action="store_true")
        p.add_argument("--by-book", action="store_true")
        p.add_argument("--width", type=int, default=110, help="matn characters shown per row")
        return p

    p = common(sub.add_parser("text"))
    p.add_argument("query")
    p.add_argument("--fts", action="store_true", help="treat the query as FTS5 syntax")
    p.add_argument("--in", dest="where", choices=["matn", "isnad", "narrators", "all"], default="matn")
    p = common(sub.add_parser("scan"))
    p.add_argument("pattern")
    p = common(sub.add_parser("narrator"))
    p.add_argument("name")
    p.add_argument("--exact", action="store_true")
    p.add_argument("--text", help="also require this phrase in the matn")
    p.add_argument("--fts", action="store_true")
    p = sub.add_parser("show")
    p.add_argument("ids_", nargs="+", type=int, metavar="ID")
    p = sub.add_parser("books")
    p.add_argument("query")
    sub.add_parser("stats")
    a = ap.parse_args()
    con = connect()
    {"text": cmd_text, "scan": cmd_scan, "narrator": cmd_narrator, "show": cmd_show, "books": cmd_books,
     "stats": cmd_stats}[a.cmd](con, a)


if __name__ == "__main__":
    main()
