"""Search the screened hadith database. Read-only, offline, no API.

  python search.py text "إنما الأعمال بالنيات"          phrase in the matn; prefixes ignored (بالنيات = النيات = نيات)
  python search.py text "إنما الأعمال بالنيات" --exact  the words exactly as written
  python search.py text "ينوي العمل" --root               the words by their roots (نوى، نية، النيات = ينوي)
  python search.py text "الاعمال NEAR/3 النيات" --fts     raw FTS5 query (AND, OR, NOT, NEAR, prefix*)
  python search.py text "..." --in all                     search matn, isnad and narrator names
  python search.py contains "نيات"                         a string anywhere in the matn, inside words too (fast)
  python search.py scan "هجرته.*دنيا"                      regular expression over every matn
  python search.py groups "إنما الأعمال بالنيات"         the same-hadith groups the matches fall into
  python search.py group 12345                             every report of one same-hadith group
  python search.py similar 15975                           reports that carry the same hadith as this one, ranked,
                                                           also when reworded, abridged or in another group; and
                                                           the reports a language model puts near it in meaning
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
import math
import re
import struct
import sys
from collections import Counter

from icmalib import connect, has_near, light_words, need_roots, normalize, normalize_words, root_words

ROW_SQL = """SELECT r.report_id, r.book_id, r.page_id, r.part, r.page_no, r.hadith_number, r.report_type,
                    r.ascription, r.narrators, r.matn, r.matn_reference, r.isnad, r.author_comment, r.c2,
                    r.recorded, r.recorded_by, r.depends_on, r.repeat_of,
                    b.title, b.author, b.death, b.kind, b.kind_by
             FROM report r JOIN book b USING (book_id)"""
ORDER = "ORDER BY coalesce(r.recorded, b.death), r.book_id, r.page_id, r.ord"
HIDDEN = "(coalesce(b.kind, '') = 'modern' OR coalesce(r.secondary, 0) = 1)"


def fts_query(con, text: str, raw: bool, where: str, exact: bool, root: bool = False) -> str:
    """The FTS5 query. A matn search goes to the light column (prefixes stripped) unless exact, or to the root
    column with root."""
    col = "root" if root and where == "matn" else "light" if where == "matn" and not exact else where
    conv = root_words if col == "root" else light_words
    if col == "root":
        need_roots(con)
    if raw:
        q = normalize(text)
        if col in ("light", "root"):   # map the Arabic words of the query, keep its operators and quotes
            q = re.sub(r"[ء-ي]+", lambda m: conv(con, m.group(0)), q)
    else:
        words = normalize_words(text)
        if col in ("light", "root"):
            words = conv(con, words)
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
    kind = con.execute("SELECT v FROM meta WHERE k = 'groups'").fetchone()
    print(f"-- {total:,} matches in {len(hits):,} groups"
          + (f" ({hits[None]} without a group)" if hits.get(None) else "")
          + (". A group gathers the reports whose matn matches its commonest wording, so a hadith with several "
             "wordings is several groups" if kind and "c3" in kind[0]       # databases from db-2026-12-17.2 on
             else ". A group gathers versions of one hadith by shared wording")
          + "; list one with: group ID (--ids for its ids)")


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
    q = fts_query(con, a.query, a.fts, a.where, a.exact, a.root)
    run_ids_query(con, a, "r.report_id IN (SELECT rowid FROM report_fts WHERE report_fts MATCH ?)", [q])
    if a.root and a.where == "matn" and not a.fts and not (a.ids or a.json):
        print(f"   (by root: searched «{root_words(con, normalize_words(a.query))}»)")
    elif not a.exact and a.where == "matn" and not a.fts and not (a.ids or a.json):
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
        params.append(fts_query(con, a.text, a.fts, "matn", a.exact, a.root))
    run_ids_query(con, a, where, params)


# ---- similar: the same hadith in other words --------------------------------------------------------------------

_FORMULA = re.compile(r"صلي الله عليه (?:وعلي اله )?وسلم|عليه(?:ما)? السلام|عليه الصلاه والسلام|"
                      r"رضي الله (?:تعالي )?عن(?:هما|هم|ها|ه)|رحمه الله|عز وجل|تبارك وتعالي|ﷺ")
MAX_DF = 0.08        # roots found in more than this share of the matns carry no weight (قال، الله، من …)
FEW = 3              # a text with fewer rare roots than this is compared by all its words, common ones included
SEEDS = 24           # the rarest roots of the text fetch the candidates
POOL = 800           # candidates read
SCORED = 250         # of them, the best by shared roots are compared in order


class Roots:
    """Root sequences of matns and the weight of each root (rare roots count more)."""

    def __init__(self, con):
        need_roots(con)
        self.con, self.root, self.w, self.f = con, {}, {}, {}
        self.n = con.execute("SELECT count(*) FROM report").fetchone()[0]

    def _df(self, r: str) -> int:
        row = self.con.execute("SELECT df FROM root_df WHERE root = ?", (r,)).fetchone()
        return row[0] if row else 1

    def weight(self, r: str) -> float:
        if r not in self.w:
            df = self._df(r)
            self.w[r] = 0.0 if df > MAX_DF * self.n else max(0.0, math.log(self.n / (1 + df)))
        return self.w[r]

    def full(self, r: str) -> float:
        """The weight with no root left out: a common root counts a little, a rare one as in weight()."""
        if r not in self.f:
            self.f[r] = max(0.05, math.log(self.n / (1 + self._df(r))))
        return self.f[r]

    def seq(self, matn: str, full: bool = False) -> list[str]:
        """The matn as roots, formulae left out; and the weightless roots too, unless full."""
        out = []
        for w in _FORMULA.sub(" ", normalize_words(matn or "")).split():
            if w not in self.root:
                row = self.con.execute("SELECT root FROM root_map WHERE word = ?", (w,)).fetchone()
                self.root[w] = row[0] if row else w
            r = self.root[w]
            if full or self.weight(r) > 0:
                out.append(r)
        return out


def wlcs(a: list[str], b: list[str], w) -> float:
    """Weight of the heaviest common subsequence: what the two texts share in the same order."""
    if len(a) > len(b):
        a, b = b, a
    prev = [0.0] * (len(b) + 1)
    for x in a:
        wx, cur, best = w(x), [0.0] * (len(b) + 1), 0.0
        for j, y in enumerate(b):
            v = prev[j] + wx if x == y else prev[j + 1]
            if v > best:
                best = v
            cur[j + 1] = best
        prev = cur
    return prev[-1]


def grade(s_ord: float, jac: float, shared: int, nmin: int) -> str:
    """A: same wording. B: same hadith, reworded, abridged or an excerpt. ?: possibly; read it.
    s_ord: share of the shorter text (by weight) found in the other in the same order. jac: weighted overlap of
    the two whole texts. shared: narrators the two chains have in common. nmin: weighted words of the shorter
    text. The thresholds were set by reading random pairs from each band."""
    if s_ord >= 0.80 and jac >= 0.50:
        return "A"
    if nmin < 6:      # a short text proves nothing by being contained in a long one
        if (shared >= 2 and s_ord >= 0.60 and jac >= 0.30) or (shared >= 1 and s_ord >= 0.80 and jac >= 0.30):
            return "B"
        if (s_ord >= 0.60 and jac >= 0.40) or (shared >= 1 and s_ord >= 0.60):
            return "?"
        return ""
    if ((shared >= 2 and s_ord >= 0.30 and jac >= 0.20) or (shared >= 2 and s_ord >= 0.45 and jac >= 0.10)
            or (shared >= 1 and s_ord >= 0.45 and jac >= 0.15)
            or (s_ord >= 0.72 and jac >= 0.20) or (s_ord >= 0.62 and jac >= 0.40)
            or (s_ord >= 0.90 and nmin >= 8)):
        return "B"
    if (s_ord >= 0.40 and jac >= 0.10) or (shared >= 1 and s_ord >= 0.30 and jac >= 0.05) or s_ord >= 0.62:
        return "?"
    return ""


def chain_keys(con, ids: list[int]) -> dict[int, set]:
    out: dict[int, set] = {}
    for i in range(0, len(ids), 900):
        ch = ids[i:i + 900]
        for rid, pid, name in con.execute(
                f"SELECT report_id, person_id, name_norm FROM narrator WHERE role = 'narrator' AND report_id IN "
                f"({','.join('?' * len(ch))})", ch):
            out.setdefault(rid, set()).add(f"p{pid}" if pid else name)
    return out


def _sides(rt: Roots, text: str, a: list, af: list | None, matn: str):
    """How the text and another matn are compared: (roots of the text, roots of the other, the weight of a root,
    rare roots of the shorter). By rare roots; by all roots when one of the two has fewer than FEW rare ones."""
    b = rt.seq(matn)
    if af is None and len(b) >= FEW:
        return a, b, rt.weight, min(len(a), len(b))
    x = af if af is not None else rt.seq(text, full=True)
    y = rt.seq(matn, full=True)
    return (x, y, rt.full, min(len(a), len(b))) if len(set(y)) >= 2 and len(set(x)) >= 2 else None


def _overlap(x: list, y: list, w) -> tuple[float, float]:
    """By weight: the share of the lighter text's roots that the other has, and the overlap of the two whole texts."""
    sx, sy = set(x), set(y)
    inter = sum(w(r) for r in sx & sy)
    swx, swy = sum(w(r) for r in sx), sum(w(r) for r in sy)
    return inter / min(swx, swy), inter / (swx + swy - inter)


def _ordered(x: list, y: list, w) -> float:
    """The share of the shorter text found in the other in the same order, by weight."""
    return wlcs(x, y, w) / min(sum(w(r) for r in x), sum(w(r) for r in y))


def similar(con, rt: Roots, text: str, own_chain: set, skip: int | None = None) -> list[tuple]:
    """Reports that carry the text's hadith: (grade, s_ord, jac, shared narrators, report_id), best first.

    Two matns are compared by their rare roots. When one of the two has fewer than FEW of them (a short text made
    of common words: «إذا أقيمت الصلاة فلا صلاة إلا المكتوبة»), the two are compared by all their roots instead,
    each at its real weight, and graded by the rules for short texts."""
    def quoted(r: str) -> str:
        return '"' + r.replace('"', '""') + '"'

    a = rt.seq(text)
    af = rt.seq(text, full=True) if len(a) < FEW else None
    if af is None:
        seeds = sorted(set(a), key=lambda r: -rt.weight(r))[:SEEDS]
        q = "root: (" + " OR ".join(quoted(r) for r in seeds) + ")"
    else:                 # a candidate must have two of the text's three heaviest roots
        top = sorted(set(af), key=lambda r: -rt.full(r))[:3]
        if len(top) < 2:
            return []
        q = "root: (" + " OR ".join(f"({quoted(x)} AND {quoted(y)})"
                                    for i, x in enumerate(top) for y in top[i + 1:]) + ")"
    ids = [r[0] for r in con.execute("SELECT rowid FROM report_fts WHERE report_fts MATCH ? ORDER BY rank LIMIT ?",
                                     (q, POOL)) if r[0] != skip]
    cands, few = [], []       # few: candidates with fewer than FEW rare roots, when the text itself has enough
    for i in range(0, len(ids), 900):
        ch = ids[i:i + 900]
        for rid, matn in con.execute(f"SELECT report_id, matn FROM report WHERE report_id IN "
                                     f"({','.join('?' * len(ch))})", ch):
            sides = _sides(rt, text, a, af, matn)
            if sides is None:
                continue
            x, y, w, nmin = sides
            share, jac = _overlap(x, y, w)
            if share >= 0.30:
                (few if af is None and nmin < FEW else cands).append((share, jac, rid, x, y, w, nmin))
    # the best by shared roots are compared in order; a short text sits whole inside many long ones, so short
    # candidates are ranked apart, by the overlap of the two whole texts, and do not push the others out
    cands.sort(key=(lambda c: -c[0]) if af is None else (lambda c: (-c[0], -c[1])))
    few.sort(key=lambda c: -c[1])
    cands = cands[:SCORED] + few[:SCORED // 5]
    chains = chain_keys(con, [c[2] for c in cands])
    out = []
    for _, jac, rid, x, y, w, nmin in cands:
        s_ord = _ordered(x, y, w)
        shared = len(own_chain & chains.get(rid, set()))
        g = grade(s_ord, jac, shared, nmin)
        if g:
            out.append((g, s_ord, jac, shared, rid))
    out.sort(key=lambda x: ("AB?".index(x[0]), -x[1]))
    return out


# ---- near in meaning: neighbours from a general language model, stored in the database ----------------------------

NEAR = 0.915         # how close two matns' vectors must be (cosine) for a report to be listed as near in meaning


def near_reports(con, rid: int, least: float = NEAR) -> dict[int, float]:
    """Reports whose matn a general meaning model puts close to this report's: {report_id: cosine}, closest
    first. The neighbours were worked out when the database was built (table near); nothing is sent anywhere."""
    row = con.execute("SELECT wording FROM report WHERE report_id = ?", (rid,)).fetchone()
    blob = None if not row or row[0] is None else con.execute("SELECT list FROM near WHERE wording = ?",
                                                              (row[0],)).fetchone()
    if not blob:
        return {}
    k = len(blob[0]) // 6
    vals = struct.unpack(f"<{k}I{k}H", blob[0])              # k wordings, then their k cosines in ten-thousandths
    out = {}
    for wording, c in zip(vals[:k], vals[k:]):
        if c < round(least * 10000):
            break
        for (r,) in con.execute("SELECT report_id FROM report WHERE wording = ?", (wording,)):
            out[r] = c / 10000
    return out


def same_words(hits: list[tuple]) -> int | None:
    """Of similar()'s rows, a report that has the very words of the start text, if there is one."""
    return next((h[4] for h in hits if h[0] == "A" and h[1] > 0.99 and h[2] > 0.99), None)


def with_near(con, rt: Roots, text: str, own_chain: set, skip: int | None, hits: list[tuple], start: int | None,
              least: float = NEAR) -> list[tuple]:
    """similar()'s rows joined with the reports the meaning model puts close to the report `start`:
    (grade, s_ord, jac, shared narrators, report_id, cosine or None), best first.
    A report the roots grade A or B keeps its grade. One that only the model brings, or that the roots grade ?,
    is graded M: near in meaning. That is the same hadith in other words, or another hadith on the same point."""
    vec = near_reports(con, start, least) if start is not None and has_near(con) else {}
    vec.pop(skip, None)
    out = [("M" if h[0] == "?" and h[4] in vec else h[0],) + h[1:] + (vec.get(h[4]),) for h in hits]
    new = sorted(set(vec) - {h[4] for h in hits})
    if new:
        a = rt.seq(text)
        af = rt.seq(text, full=True) if len(a) < FEW else None
        chains = chain_keys(con, new)
        for i in range(0, len(new), 900):
            ch = new[i:i + 900]
            for rid, matn in con.execute(f"SELECT report_id, matn FROM report WHERE report_id IN "
                                         f"({','.join('?' * len(ch))})", ch):
                sides, s_ord, jac = _sides(rt, text, a, af, matn), 0.0, 0.0
                if sides and set(sides[0]) & set(sides[1]):
                    s_ord, jac = _ordered(*sides[:3]), _overlap(*sides[:3])[1]
                out.append(("M", s_ord, jac, len(own_chain & chains.get(rid, set())), rid, vec[rid]))
    out.sort(key=lambda h: ("ABM?".index(h[0]), -(h[5] if h[0] == "M" else h[1])))
    return out


def similar_all(con, rt: Roots, text: str, own_chain: set, skip: int | None = None, start: int | None = None,
                least: float = NEAR) -> list[tuple]:
    """similar() and with_near() in one call. start: the report the text is the matn of, when it is one."""
    hits = similar(con, rt, text, own_chain, skip)
    return with_near(con, rt, text, own_chain, skip, hits, start if start is not None else same_words(hits), least)


def cmd_similar(con, a) -> None:
    rt = Roots(con)
    if a.text:
        text, own, skip = a.text, set(), None
    else:
        if a.id is None:
            sys.exit("give a report id or --text")
        row = con.execute("SELECT matn FROM report WHERE report_id = ?", (a.id,)).fetchone()
        if not row:
            sys.exit(f"{a.id}: not found")
        text, own, skip = row[0], chain_keys(con, [a.id]).get(a.id, set()), a.id
    hits = similar(con, rt, text, own, skip)
    if not hits and len(set(rt.seq(text, full=True))) < 2:
        sys.exit("The text is too short to compare (fewer than two different words).")
    start = a.id if a.id is not None else same_words(hits)
    hits = with_near(con, rt, text, own, skip, hits, start)
    keep = {"A": "A", "B": "AB", "M": "ABM", "?": "ABM?"}[a.min]
    hits = [h for h in hits if h[0] in keep]
    con.execute("CREATE TEMP TABLE IF NOT EXISTS hits (id INTEGER PRIMARY KEY)")
    con.execute("DELETE FROM temp.hits")
    con.executemany("INSERT INTO temp.hits VALUES (?)", [(h[4],) for h in hits])
    f, fargs = filters(a)
    rows = {r["report_id"]: r for r in con.execute(
        f"{ROW_SQL} WHERE r.report_id IN (SELECT id FROM temp.hits) {f}", fargs)}
    hidden = len(hits) - len(rows) if not (a.marfu or a.full or a.max_death) else 0
    hits = [h for h in hits if h[4] in rows]
    page = hits[a.offset:a.offset + a.limit]
    if a.ids:
        print(" ".join(str(h[4]) for h in page))
        if len(hits) > a.offset + len(page):
            print(f"-- {len(page)} of {len(hits):,} ids (next page: --offset {a.offset + len(page)})")
        return
    if a.json:
        print(json.dumps({"total": len(hits), "offset": a.offset, "rows": [
            {"grade": g, "ordered": round(so, 2), "overlap": round(j, 2), "shared_narrators": sh,
             "meaning": None if cos is None else round(cos, 3), **dict(rows[rid])}
            for g, so, j, sh, rid, cos in page]}, ensure_ascii=False, indent=1))
        return
    print("grade ordered/overlap shared-narrators meaning | id | compiler | book | ascription | group | chain | matn")
    for g, so, j, sh, rid, cos in page:
        r = rows[rid]
        matn = normalize_words(r["matn"])
        print(f"{g} {so:.2f}/{j:.2f} n{sh}{'' if cos is None else f' m{cos:.2f}'} | {rid} | {who(r)} | "
              f"{r['title'][:40]} {ref(r)} | "
              f"{'full' if r['report_type'] == 'full_isnad' else 'PART'} {r['ascription']} | g{r['c2'] or '-'} | "
              f"{short_chain(r['narrators'])} | {matn[:a.width]}")
    n = Counter(h[0] for h in hits)
    groups = Counter(rows[h[4]]["c2"] for h in hits if h[0] in "AB")
    top = ", ".join(f"g{c} ({k})" for c, k in groups.most_common(12) if c)
    msg = (f"-- {a.offset + 1 if page else 0}–{a.offset + len(page)} of {len(hits):,}: {n['A']} same wording (A), "
           f"{n['B']} same hadith reworded or abridged (B)"
           + (f", {n['M']} near in meaning (M)" if "M" in keep and has_near(con) else "")
           + (f", {n['?']} possible (?)" if "?" in keep else ""))
    if len(hits) > a.offset + len(page):
        msg += f" (next page: --offset {a.offset + len(page)})"
    if hidden:
        msg += f"; {hidden:,} more in modern collections or secondary editions (--all)"
    print(msg)
    if top:
        print(f"   A and B fall into {len(groups)} same-hadith groups: {top}" + (" …" if len(groups) > 12 else ""))
    print("   ordered: share of the shorter matn found in the other in the same order, by rare roots; overlap: of "
          "both whole matns. The grade is a pointer, not a verdict: read "
          f"{'B, M and ?' if has_near(con) else 'B and ?'} before you use them.")
    if has_near(con):
        if start is None:
            print("   No report has exactly these words, so reports near in meaning (M) are not listed: start "
                  "from a report id to see them.")
        else:
            print("   m: how close a general language model puts the two matns (1.00 = the same). M: close by the "
                  "model, not by the roots: the same hadith in other words, or another hadith on the same point.")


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
        p.add_argument("--root", action="store_true", help="match the words by their roots (matn only)")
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
    p.add_argument("--root", action="store_true")
    common(sub.add_parser("group")).add_argument("c2", type=int)
    p = common(sub.add_parser("similar"))
    p.add_argument("id", nargs="?", type=int, help="the report to start from")
    p.add_argument("--text", help="start from this matn instead of a report")
    p.add_argument("--min", choices=["A", "B", "M", "?"], default="?",
                   help="weakest grade to list: A same wording, B same hadith reworded, M near in meaning, "
                        "? possible (default: all)")
    p = sub.add_parser("show")
    p.add_argument("ids_", nargs="+", type=int, metavar="ID")
    sub.add_parser("books").add_argument("query")
    sub.add_parser("stats")
    a = ap.parse_args()
    if a.cmd == "groups":
        a.groups = True
    con = connect()
    {"text": cmd_text, "groups": cmd_text, "contains": cmd_contains, "scan": cmd_scan, "narrator": cmd_narrator,
     "group": cmd_group, "similar": cmd_similar, "show": cmd_show, "books": cmd_books, "stats": cmd_stats}[a.cmd](con, a)


if __name__ == "__main__":
    main()
