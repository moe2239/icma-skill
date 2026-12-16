"""Build an ICMA report from report ids chosen with search.py. Offline, standard library only.

  python icma.py new SLUG                 create reports/SLUG/selection.json (and story.json) to fill in
  python icma.py analyse reports/SLUG     bundles, transmission tree, CL/PCL candidates, dives, name-variant
                                          suspects, synoptic matn table -> analysis.json + printed summary
  python icma.py render reports/SLUG      analyse again, then write reports/SLUG/index.html (chart +
                                          presentation + matn table + sources), using story.json

selection.json holds the data decisions (which reports, name merges, people, matn elements);
story.json holds the write-up (summary, sections, presentation slides, final roles, dives).
See ../reference/workflow.md for every field.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from icmalib import SKILL_DIR, connect, is_prophet, normalize, normalize_words, reports_dir

PROPHET = "@prophet"
INHERITED = ("مثله", "نحوه", "بنحوه", "بمثله", "مثل ذلك", "نحو ذلك", "بمعناه", "معناه", "بهذا", "بذلك")

SELECTION_TEMPLATE = {
    "title_en": "",
    "title_ar": "",
    "definition": "Which reports count as this hadith: the shared core of matn elements used to include them.",
    "searches": [],
    "include": [],
    "exclude": [],
    "merge": {},
    "people": {},
    "elements": [],
    "versions": {},
}
STORY_TEMPLATE = {
    "subtitle": "",
    "verdict": "",
    "key_facts": [],
    "sections": [],
    "slides": [],
    "roles": {},
    "dives": [],
    "caveats": "",
}


def load_json(path: Path, default: dict) -> dict:
    if not path.exists():
        return dict(default)
    try:
        return {**default, **json.loads(path.read_text(encoding="utf-8"))}
    except json.JSONDecodeError as e:
        sys.exit(f"{path}: invalid JSON ({e})")


def resolve_dir(arg: str) -> Path:
    p = Path(arg)
    if not p.exists() and (reports_dir() / arg).exists():
        p = reports_dir() / arg
    if not (p / "selection.json").exists():
        sys.exit(f"{p / 'selection.json'} not found; run: python icma.py new SLUG")
    return p


# --- building the narrations -----------------------------------------------------------------------------

class Names:
    """One key per person. A chain name is keyed by its Tahdhib al-Kamal person when the database identified it
    (person_id), so spelling variants of one narrator are one node; otherwise by the normalized name.
    selection.merge always wins: it joins names the database kept apart, and it separates a name the database
    joined wrongly (merge it into a label of its own). selection.people adds English names, dates and places."""

    def __init__(self, merge: dict, people: dict):
        self.alias, self.label, self.info, self.aka = {}, {}, {}, defaultdict(set)
        self.merged = set()
        for canon, variants in merge.items():
            k = normalize_words(canon)
            self.label[k] = canon
            for v in [canon, *variants]:
                self.alias[normalize_words(v)] = k
                self.merged.add(normalize_words(v))
        self.people = {normalize_words(n): info for n, info in people.items()}
        self.name_pids = defaultdict(set)   # normalized spelling -> person ids the database gave it
        self.node_pids = defaultdict(set)   # node -> person ids of all its rows

    def key(self, name: str) -> str:
        n = normalize_words(name)
        return self.alias.get(n, n)

    def add(self, name: str, person: int | None = None) -> str:
        n = normalize_words(name)
        self.name_pids[n].add(person)
        if n in self.merged or not person:
            k = self.alias.get(n, n)
        else:
            k = f"p{person}"
            self.alias.setdefault(n, k)
        self.label.setdefault(k, name.strip())
        self.aka[k].add(name.strip())
        self.node_pids[k].add(person)
        if k not in self.info:
            info = self.people.get(n) or self.people.get(k)
            if info:
                self.info[k] = info
        return k

    def identity(self, k: str) -> int | None:
        """The Tahdhib person a node stands for. A node keyed by person is that person. A node made by
        selection.merge keeps a person only when its own (canonical) spelling was identified as that person and no
        row of it was identified as anyone else: merging «مالك بن أنس الأصبحي» into «مالك بن أنس» keeps Malik, but
        moving a wrongly identified spelling under a new label drops the identification."""
        if k.startswith("p") and k[1:].isdigit():
            return int(k[1:])
        own = self.name_pids.get(k, set()) - {None}
        if len(own) == 1 and self.node_pids[k] - {None} <= own:
            return next(iter(own))
        return None

    def info_of(self, k: str) -> dict:
        """selection.people for this node, under any of its names."""
        if k in self.info:
            return self.info[k]
        for a in self.aka.get(k, ()):
            info = self.people.get(normalize_words(a))
            if info:
                self.info[k] = info
                return info
        return {}


REFERS = re.compile(r"\b(باسناد|بهذا الاسناد|بهذا الحديث|معني حديث|بمعناه|بمثله|مثله|بنحوه|نحوه|نحو حديث|مثل حديث|فذكر)\b")


def own_matn(matn: str, mref: str) -> bool:
    """False when the compiler gives no text of his own but refers to an earlier wording (مثله، نحوه، بإسناد مالك)."""
    m = normalize_words(matn or "")
    if len(m) < 15:
        return False
    if m.startswith(tuple(normalize_words(x) for x in INHERITED)) and len(m) <= 60:
        return False
    return not ((mref or REFERS.search(m)) and len(m) < 90)


def ref_text(part, page_no, number) -> str:
    vol = f"{part}/" if part and str(part).strip() not in ("", "0", "الكتاب") else ""
    return f"{vol}{page_no}" + (f", no. {number}" if number else "")


def build(sel: dict) -> dict:
    con = connect()
    meta = {k: json.loads(v) for k, v in con.execute("SELECT k, v FROM meta")}
    ids = [int(i) for i in dict.fromkeys(sel["include"]) if int(i) not in set(map(int, sel["exclude"]))]
    if not ids:
        sys.exit("selection.json: 'include' is empty. Add report ids found with search.py.")
    rows = {r["report_id"]: r for r in con.execute(
        f"""SELECT r.*, b.title, b.author, b.death, b.dated, b.kind, b.kind_by, b.kind_note
            FROM report r JOIN book b USING (book_id) WHERE r.report_id IN ({','.join(map(str, ids))})""")}
    missing = [i for i in ids if i not in rows]
    chains = defaultdict(list)
    for n in con.execute(f"""SELECT n.report_id, n.pos, n.written, n.full_name, n.term, n.role, n.person_id,
                                    n.person_how, n.link, p.death AS p_death, p.tabaqa, p.grade, p.name AS p_name,
                                    p.entry_no
                             FROM narrator n LEFT JOIN person p USING (person_id)
                             WHERE n.report_id IN ({','.join(map(str, ids))}) ORDER BY n.report_id, n.pos DESC"""):
        chains[n["report_id"]].append(n)

    names = Names(sel["merge"], sel["people"])
    names.label[PROPHET] = "النبي ﷺ"
    persons = {}
    elements = [{**e, "re": re.compile(normalize(e["pattern"]))} for e in sel["elements"] if e.get("pattern")]
    version_of = {int(i): v for v, spec in sel["versions"].items() for i in spec.get("ids", [])}

    # every chain name is registered before any compiler, so that a compiler who is also a narrator in other
    # chains gets that narrator's key whatever the order of the reports
    for rid in ids:
        for n in chains[rid]:
            nm = (n["full_name"] or n["written"] or "").strip()
            if nm and n["role"] not in ("author", "transmitter", "prophet") and not is_prophet(nm):
                names.add(nm, n["person_id"])

    narrations = []
    for rid in ids:
        r = rows.get(rid)
        if r is None:
            continue
        chain, terms, links, prophet = [], [], [], False
        for n in chains[rid]:  # top-down: Companion side first
            nm = (n["full_name"] or n["written"] or "").strip()
            if not nm or n["role"] in ("author", "transmitter"):  # the book's author and the copy's transmitters
                continue
            if n["role"] == "prophet" or is_prophet(nm):
                prophet = True
                continue
            k = names.add(nm, n["person_id"])
            if n["person_id"]:
                persons[(k, n["person_id"])] = n
            if chain and chain[-1] == k:
                continue
            chain.append(k)
            terms.append(n["term"] or "")
            links.append(n["link"] or "")
        # who wrote it down: the author; the compiler or recording student of books listed in corpus/book_kinds.py;
        # or a later transmitter whose chain is in the book (report.recorded_by), who then is the compiler
        date_ = r["recorded"] or r["dated"] or r["death"]
        writer = r["author"] or r["title"]
        added = ""
        if r["recorded_by"] and chain and normalize_words(r["recorded_by"]) in \
                {normalize_words(x) for x in names.aka.get(chain[-1], ())}:
            added = r["recorded_by"]
            writer = r["recorded_by"]
            chain.pop(), terms.pop(), links.pop()
        elif r["kind"] in ("compiled", "recorded") and r["kind_by"]:
            writer = r["kind_by"]
        comp = names.add(writer)
        comp_key = "@" + comp
        names.label[comp_key] = names.label[comp] if not added else f"{names.label[comp]} (in {r['author']})"
        if names.info_of(comp):
            names.info[comp_key] = names.info_of(comp)
        marfu = r["ascription"] == "marfu" or prophet
        m = r["matn"] or ""
        own = own_matn(m, r["matn_reference"])
        nm_matn = normalize_words(m)
        narrations.append({
            "id": rid, "chain": ([PROPHET] if marfu else []) + chain, "terms": terms, "compiler": comp_key,
            "full": r["report_type"] == "full_isnad" and bool(chain), "asc": r["ascription"] or "",
            "book": r["title"], "book_id": r["book_id"], "author": r["author"], "death": date_,
            "author_death": r["death"], "added_by": added or (r["recorded_by"] or ""), "kind": r["kind"] or "",
            "kind_note": r["kind_note"] or "", "links": links, "c2": r["c2"],
            "depends_on": r["depends_on"], "repeat_of": r["repeat_of"],
            "ref": ref_text(r["part"], r["page_no"], r["hadith_number"]),
            "url": f"https://shamela.ws/book/{r['book_id']}/{r['page_id']}",
            "isnad": r["isnad"] or "", "matn": m, "mref": r["matn_reference"] or "", "own": own,
            "note": r["author_comment"] or "",
            "el": [e["key"] for e in elements if element_found(e, own, nm_matn, normalize_words(r["isnad"] or ""))],
            "version": version_of.get(rid, ""),
        })

    # an author is the same person as that author named in other books' chains: Mālik's report in the Muwaṭṭaʾ
    # belongs on Mālik's node, with the book as one more branch below him. Without this the author's own book
    # would hang beside him, a separate line under his teacher, and count for nothing in his branching.
    in_chains = {k for n in narrations for k in n["chain"]}
    for n in narrations:
        x = n["compiler"][1:]
        if x in in_chains and n["chain"] and x not in n["chain"]:
            n["chain"].append(x)
            n["terms"].append("")
            n["links"].append("")
            n["own_book"] = True

    # one transmission = one line: same compiler, same chain, same opening words
    narrations.sort(key=lambda n: (n["death"] or 9999, n["book_id"], n["id"]))
    seen = {}
    for n in narrations:
        k = (n["compiler"], tuple(n["chain"]), normalize_words(n["matn"])[:40])
        if n["chain"] and k in seen:
            n["dup_of"] = seen[k]["id"]
        else:
            seen.setdefault(k, n)

    # bundles: by the earliest authority below the Prophet
    groups = defaultdict(list)
    for n in narrations:
        if n["full"] and not n.get("dup_of"):
            top = next((k for k in n["chain"] if k != PROPHET), None)
            if top:
                groups[top].append(n)
    attach_short(groups, {names.key(x) for x in sel.get("separate", [])})
    order = sorted(groups, key=lambda k: -len(groups[k]))
    bundles = []
    for i, top in enumerate(order):
        bid = letters(i)
        for j, n in enumerate(sorted(groups[top], key=lambda n: (n["death"] or 9999, n["book_id"], n["id"])), 1):
            n["bundle"], n["sig"] = bid, f"{bid}{j}"
        bundles.append(analyse_bundle(bid, top, groups[top]))
    for n in narrations:
        n["form"] = form_of(n)
    for b in bundles:
        b["forms"] = forms_by_line(groups[b["top"]])
    by_id = {n["id"]: n for n in narrations}
    p = 0
    for n in narrations:
        if n.get("dup_of"):
            n["sig"] = "=" + by_id[n["dup_of"]].get("sig", str(n["dup_of"]))
        elif not n.get("sig"):
            p += 1
            n["sig"], n["bundle"] = f"P{p}", ""

    nodes = {}
    for n in narrations:
        for k in n["chain"] + [n["compiler"]]:
            info = names.info_of(k)
            pr = persons.get((k, names.identity(k)))
            nodes[k] = {"ar": names.label.get(k, k), "en": info.get("en", ""),
                        "d": info.get("d") or (pr["p_death"] if pr else None),
                        "d_src": "selection" if info.get("d") else "Taqrib" if pr and pr["p_death"] else "",
                        "place": info.get("place", ""), "note": info.get("note", ""),
                        "aka": sorted(names.aka.get(k, ())),
                        "person": ({"id": pr["person_id"], "entry": pr["entry_no"], "name": pr["p_name"],
                                    "grade": pr["grade"], "tabaqa": pr["tabaqa"], "how": pr["person_how"]}
                                   if pr else None),
                        "kind": "prophet" if k == PROPHET else "compiler" if k.startswith("@") else "narrator"}
        nodes[n["compiler"]]["d"] = nodes[n["compiler"]]["d"] or n["death"]

    return {"built": date.today().isoformat(), "db": meta, "missing": missing,
            "title_en": sel["title_en"], "title_ar": sel["title_ar"], "definition": sel["definition"],
            "searches": sel["searches"],
            "elements": [{k: v for k, v in e.items() if k != "re"} for e in elements],
            "versions": {v: {k: x for k, x in s.items() if k != "ids"} for v, s in sel["versions"].items()},
            "nodes": nodes, "narrations": narrations, "bundles": bundles,
            "swaps": companion_swaps(bundles, groups),
            "suspects": suspects(narrations, nodes),
            "checks": link_checks(narrations, nodes)}


# --- raising (rafʿ) and short chains ---------------------------------------------------------------------

FORMS = {"marfu": "marfūʿ", "mursal": "mursal", "mawquf": "mawqūf", "maqtu": "maqṭūʿ", "other": "other"}


def path_of(n: dict) -> list[str]:
    return [k for k in n["chain"] if k != PROPHET] + [n["compiler"]]


def attach_short(groups: dict, separate: set) -> None:
    """A group whose earliest authority X has a teacher in a bigger group's chains is the same transmission
    stopping short at X (mawqūf / maqṭūʿ) or reaching the Prophet from X without the link above him (mursal).
    Put it in that bundle, marked n["short"] = X, so the raising test can compare it with the full chains. A
    group with its own common link stays a bundle of its own, as do the names in selection.separate."""
    order = sorted(groups, key=lambda k: -len(groups[k]))
    hosts = {}
    for t in order:
        if t in separate:
            continue
        below = Counter(h for h in order[:order.index(t)] for n in groups[h] if t in path_of(n)[1:-1])
        if not below:
            continue
        for n in groups[t]:
            n["sig"] = str(n["id"])
        if analyse_bundle("?", t, groups[t])["cl_kind"] == "CL":
            continue
        h = below.most_common(1)[0][0]
        hosts[t] = hosts.get(h, h)
    for t, h in hosts.items():
        for n in groups.pop(t):
            n["short"] = t
            groups[h].append(n)


def form_of(n: dict) -> str:
    marfu = bool(n["chain"]) and n["chain"][0] == PROPHET
    if n.get("short") and marfu:
        return "mursal"
    if marfu:
        return "marfu"
    return n["asc"] if n["asc"] in FORMS and n["asc"] != "marfu" else "other"


def forms_by_line(ns: list[dict]) -> dict:
    out = defaultdict(Counter)
    for n in ns:
        out[n.get("line", "")][n["form"]] += 1
    return {k: dict(v) for k, v in out.items()}


def bigrams(s: str) -> set:
    w = normalize_words(s).split()
    return {" ".join(w[i:i + 2]) for i in range(len(w) - 1)} or set(w)


def dice(a: set, b: set) -> float:
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0


def companion_swaps(bundles: list[dict], groups: dict) -> list[dict]:
    """Compare each smaller bundle with each bigger bundle that has a common link: narrators they share and,
    per chain, the line of the bigger bundle whose wording it is closest to. A bundle with another Companion
    that shares narrators below the CL, or copies one line's wording, may be a dive that changed the Companion."""
    out = []
    for i, b in enumerate(bundles):
        for h in bundles[:i]:
            if not h["cl"]:
                continue
            hn = groups[h["top"]]
            below = {k: n["line"] for n in hn if n.get("line") not in ("", "(avoids CL)", "(CL)")
                     for k in path_of(n)[path_of(n).index(h["cl"]) + 1:-1] if h["cl"] in path_of(n)}
            above = {k for n in hn if h["cl"] in path_of(n) for k in path_of(n)[:path_of(n).index(h["cl"])]}
            shared = []
            for k in dict.fromkeys(k for n in groups[b["top"]] for k in path_of(n)[1:-1]):
                if k == h["cl"]:
                    shared.append([k, "CL", ""])
                elif k in below:
                    shared.append([k, "below CL", below[k]])
                elif k in above:
                    shared.append([k, "above CL", ""])
            lines = defaultdict(list)
            for n in hn:
                if n["own"] and n.get("line") not in ("", "(avoids CL)", "(CL)"):
                    lines[n["line"]].append(bigrams(n["matn"]))
            chains = []
            for n in groups[b["top"]]:
                if not n["own"] or not lines:
                    continue
                g = bigrams(n["matn"])
                sc = sorted(((max(dice(g, x) for x in v), k) for k, v in lines.items()), reverse=True)
                chains.append([n["sig"], sc[0][1], round(sc[0][0], 2)] +
                              ([sc[1][1], round(sc[1][0], 2)] if len(sc) > 1 else ["", 0]))
            out.append({"bundle": b["id"], "host": h["id"], "shared": shared, "chains": chains})
    return out


def element_found(e: dict, own: bool, matn: str, isnad: str) -> bool:
    """An element is looked for in the matn (default), the isnad ("in": "isnad") or both ("in": "both")."""
    where = e.get("in", "matn")
    if where in ("isnad", "both") and e["re"].search(isnad):
        return True
    if where == "both":
        return bool(e["re"].search(matn))
    return where == "matn" and own and bool(e["re"].search(matn))


def letters(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def analyse_bundle(bid: str, top: str, ns: list[dict]) -> dict:
    """Juynboll/Motzki roles from the branching of the bundle's independent chains (duplicates excluded)."""
    st = defaultdict(lambda: {"chains": set(), "students": defaultdict(set), "teachers": set(),
                              "compilers": set(), "pos": []})
    base = defaultdict(list)  # generation of each narrator in the full-length chains, to place short ones
    for n in ns:
        if not n.get("short"):
            for i, k in enumerate(path_of(n)):
                base[k].append(i)
    for n in ns:
        path = path_of(n)
        off = sorted(base[path[0]])[len(base[path[0]]) // 2] if n.get("short") and base.get(path[0]) else 0
        for i, k in enumerate(path):
            s = st[k]
            s["chains"].add(n["sig"])
            s["compilers"].add(n["compiler"])
            s["pos"].append(i + off)
            if i:
                s["teachers"].add(path[i - 1])
            if i + 1 < len(path):
                s["students"][path[i + 1]].add(n["sig"])

    def branches(k):
        s = st[k]
        return not k.startswith("@") and len(s["students"]) >= 2 and len(s["compilers"]) >= 2

    stats, roles = {}, {}
    for k, s in st.items():
        pcl_students = [x for x in s["students"] if branches(x)]
        pos = sorted(s["pos"])
        stats[k] = {"chains": len(s["chains"]), "students": len(s["students"]), "pcl_students": len(pcl_students),
                    "teachers": len(s["teachers"]), "compilers": len(s["compilers"]), "tier": pos[len(pos) // 2],
                    "student_list": {x: len(c) for x, c in sorted(s["students"].items(), key=lambda x: -len(x[1]))}}
        if k.startswith("@"):
            roles[k] = "compiler"
        elif branches(k):
            roles[k] = "PCL"
        elif len(s["teachers"]) >= 3 and len(s["students"]) == 1:
            roles[k] = "collector"
    # the CL: earliest branching node with >= 2 branching students; else earliest branching node (seeming CL)
    cands = sorted((k for k in st if roles.get(k) == "PCL"), key=lambda k: (stats[k]["tier"], -stats[k]["chains"]))
    strong = [k for k in cands if stats[k]["pcl_students"] >= 2]
    cl, kind = None, "single strands only"
    if strong:
        cl, kind = strong[0], "CL"
    elif cands:
        cl = cands[0]
        kind = "spider / seeming CL" if stats[cl]["pcl_students"] == 0 else "seeming CL"
    if cl:
        roles[cl] = kind if kind != "spider / seeming CL" else "seeming CL"

    # the line of each chain: the CL's student it runs through (the unit of the matn and raising tests). A short
    # chain that stops below the CL belongs to the line its earliest narrator sits on in the full chains.
    node_line = defaultdict(Counter)
    for n in ns:
        p = path_of(n)
        n["line"] = ""
        if cl and cl in p:
            i = p.index(cl)
            n["line"] = p[i + 1] if i + 1 < len(p) else "(CL)"
            for k in p[i + 1:-1]:
                node_line[k][n["line"]] += 1
    for n in ns:
        if cl and not n["line"]:
            p0 = path_of(n)[0]
            n["line"] = node_line[p0].most_common(1)[0][0] if n.get("short") and node_line[p0] else "(avoids CL)"

    # chains that avoid the CL: single strands are dive candidates; chains that branch again among themselves are
    # an alternative route (a second CL?)
    avoid = [n for n in ns if n.get("line") == "(avoids CL)" and n["compiler"] != cl]
    via_cl = [n for n in ns if cl and cl in path_of(n)]
    upper = {k for n in via_cl for k in path_of(n)[:path_of(n).index(cl)]}  # the trunk above the CL
    deaths = sorted(n["death"] for n in via_cl if n["death"])
    ast = defaultdict(lambda: (set(), set()))
    for n in avoid:
        p = path_of(n)
        for i, k in enumerate(p[1:-1], 1):
            if k not in upper:
                ast[k][0].add(p[i + 1])
                ast[k][1].add(n["compiler"])
    fans = {k for k, (s, c) in ast.items() if len(s) >= 2 and len(c) >= 2}
    hubs = {k for k in fans if ast[k][0] & fans}  # a student branches again: the route has its own PCL
    routes, dives, dive_info = defaultdict(list), [], {}
    for n in avoid:
        p = path_of(n)
        hub = next((k for k in p[1:-1] if k in hubs), None)
        if hub:
            routes[hub].append(n["sig"])
            continue
        dives.append(n["sig"])
        dive_info[n["sig"]] = {"joins": next((k for k in reversed(p[:-1]) if k in upper), p[0]),
                               "fans": next((k for k in p[1:-1] if k in fans), None),
                               "shares": [k for k in p[1:-1] if k in node_line], "death": n["death"]}
    return {"id": bid, "top": top, "chains": len(ns), "compilers": len({n["compiler"] for n in ns}),
            "cl": cl, "cl_kind": kind, "roles": roles, "stats": stats, "dives": dives, "dive_info": dive_info,
            "routes": dict(routes), "cl_median_death": deaths[len(deaths) // 2] if deaths else None}


def suspects(narrations: list[dict], nodes: dict) -> list[list[str]]:
    """Name pairs that are probably one person: one name's words contained in the other's, sharing a teacher
    or a student in the chains (e.g. عبد الله بن سخبرة / أبو معمر عبد الله بن سخبرة). Two names the database
    identified as two different Tahdhib persons are not listed."""
    nbr = defaultdict(set)
    for n in narrations:
        c = n["chain"] + [n["compiler"]]
        for a, b in zip(c, c[1:]):
            nbr[a].add(("s", b))
            nbr[b].add(("t", a))
    keys = [k for k in nodes if nodes[k]["kind"] == "narrator"]
    words = {k: set(normalize_words(nodes[k]["ar"]).split()) for k in keys}
    out = []
    for i, a in enumerate(keys):
        wa = words[a]
        for b in keys[i + 1:]:
            if nodes[a].get("person") and nodes[b].get("person"):
                continue
            wb = words[b]
            small, big = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
            if len(small) >= 2 and small <= big and nbr[a] & nbr[b]:
                out.append([nodes[a]["ar"], nodes[b]["ar"]])
            elif len(small) == 1 and small <= big and len(nbr[a] & nbr[b]) >= 2:
                out.append([nodes[a]["ar"], nodes[b]["ar"]])
    return out


GAP_YEARS = 90        # student died this much later than his teacher: probably a dropped link
LATE_TEACHER = 40     # teacher died this much later than his student: probably a misidentification
SLACK = 25            # added to both when a year is only estimated from the tabaqa
# rough death year of each Taqrib tabaqa (Ibn Hajar: 1-2 first century, 3-8 second, 9-12 third)
TABAQA_YEAR = {1: 40, 2: 85, 3: 105, 4: 120, 5: 135, 6: 145, 7: 165, 8: 185, 9: 205, 10: 235, 11: 255, 12: 275}


def death_of(node: dict) -> tuple[int | None, bool]:
    """(year, exact): selection.people or Taqrib's year; otherwise a rough year from the tabaqa."""
    if isinstance(node.get("d"), int):
        return node["d"], True
    p = node.get("person") or {}
    return TABAQA_YEAR.get(p.get("tabaqa")), False


def link_checks(narrations: list[dict], nodes: dict) -> list[dict]:
    """Each student -> teacher link in the independent chains, checked against Tahdhib al-Kamal:
    - unlisted: both are Tahdhib persons and neither's list names the other (a dropped link, a wrong
      identification, or a gap in the lists, which are not complete);
    - gap: the student died GAP_YEARS or more after the teacher (a dropped link, or a mursal-like jump);
    - late teacher: the teacher died LATE_TEACHER or more years after the student (a misidentification).
    Death years come from selection.people or Taqrib."""
    found = defaultdict(lambda: {"sigs": [], "kinds": set(), "years": None})
    for n in narrations:
        if n.get("dup_of") or not n.get("sig") or n["sig"].startswith("P"):
            continue
        ch = [k for k in n["chain"] if k != PROPHET]
        links = n.get("links") or [""] * len(ch)
        for i in range(1, len(ch)):
            teacher, student = ch[i - 1], ch[i]
            kinds = set()
            # the database computed 'unlisted' for the Tahdhib persons it identified; it holds only while both
            # nodes are still those persons (selection.merge can override an identification, see Names.identity)
            if (i < len(links) and links[i] == "unlisted" and nodes[teacher].get("person")
                    and nodes[student].get("person")):
                kinds.add("unlisted")
            (dt, et), (ds, es) = death_of(nodes[teacher]), death_of(nodes[student])
            years = None
            if dt and ds:
                years = ds - dt
                slack = 0 if et and es else SLACK
                if years >= GAP_YEARS + slack:
                    kinds.add("gap" if et and es else "gap (from tabaqa)")
                elif -years >= LATE_TEACHER + slack:
                    kinds.add("late teacher" if et and es else "late teacher (from tabaqa)")
            if kinds:
                f = found[(student, teacher)]
                f["sigs"].append(n["sig"])
                f["kinds"] |= kinds
                f["years"] = years
    return [{"student": s, "teacher": t, "kinds": sorted(v["kinds"]), "years": v["years"], "sigs": v["sigs"]}
            for (s, t), v in sorted(found.items(), key=lambda kv: -len(kv[1]["sigs"]))]


# --- printed summary for Claude ---------------------------------------------------------------------------

def label(nodes, k):
    n = nodes[k]
    extra = ", ".join(x for x in [f"d.{n['d']}" if n["d"] else "", n["place"]] if x)
    return n["ar"] + (f" ({extra})" if extra else "")


def print_summary(a: dict, max_lines: int) -> None:
    nodes, ns = a["nodes"], a["narrations"]
    full = [n for n in ns if n["full"] and not n.get("dup_of")]
    dups = [n for n in ns if n.get("dup_of")]
    part = [n for n in ns if n["sig"].startswith("P")]
    print(f"# {a['title_en']}  {a['title_ar']}")
    print(f"{len(ns)} reports selected: {len(full)} independent complete chains in {len(a['bundles'])} bundles, "
          f"{len(part)} partial/unplaced, {len(dups)} repeats of the same transmission (not counted).")
    if a["missing"]:
        print(f"!! ids not in the database: {a['missing']}")
    added = [n for n in ns if n.get("added_by")]
    if added:
        print("Dated by a later transmitter who added them to the book (report.recorded): " + ", ".join(
            f"{n['id']} {n['added_by']} in {n['author']} → {n['death']}" for n in added[:12]) +
              (f" … +{len(added) - 12}" if len(added) > 12 else ""))
    kinds = Counter((n["kind"], n["book"], n["kind_note"]) for n in ns if n.get("kind") and n["kind"] != "recension")
    for (kind, book, note), c in kinds.items():
        print(f"!! {c} report(s) from {book}: {note} ({kind}){' — leave them out' if kind == 'modern' else ''}")
    for b in a["bundles"]:
        sub = [n for n in full if n["bundle"] == b["id"]]
        print(f"\n## Bundle {b['id']}: {label(nodes, b['top'])} — {b['chains']} chains, {b['compilers']} compilers")
        if b["cl"]:
            s = b["stats"][b["cl"]]
            print(f"   earliest branching: {label(nodes, b['cl'])} → {b['cl_kind']} "
                  f"({s['students']} students, {s['pcl_students']} of them branch again, {s['compilers']} compilers)")
        else:
            print("   no branching node: single strand(s) only")
        short = [n for n in sub if n.get("short")]
        if short:
            print(f"   short chains attached here (stop at, or reach the Prophet directly from, a narrator who has a "
                  f"teacher in the other chains): " + ", ".join(f"{n['sig']} {FORMS[n['form']]} from "
                                                              f"{nodes[n['short']]['ar']}" for n in short))
        if b["dives"]:
            med = b["cl_median_death"]
            print(f"   dive candidates (avoid the CL, single strand; the CL's chains reach compilers who died "
                  f"around {med or '?'} AH):")
            for sig in b["dives"]:
                d = b["dive_info"][sig]
                n = next(x for x in sub if x["sig"] == sig)
                late = f", {d['death'] - med} years later" if d["death"] and med and d["death"] > med else ""
                print(f"     {sig} {nodes[n['compiler']]['ar']} (d. {d['death'] or '?'}{late}); joins at "
                      f"{nodes[d['joins']]['ar']}" +
                      (f"; fans out at {nodes[d['fans']]['ar']} (no further branching: a spider)" if d["fans"] else "") +
                      (f"; also passes {', '.join(nodes[k]['ar'] for k in d['shares'])}, below the CL in the other "
                       f"chains" if d["shares"] else ""))
        for hub, sigs in b["routes"].items():
            rd = sorted(n["death"] for n in sub if n["sig"] in sigs and n["death"])
            print(f"   alternative route avoiding the CL, branching again at {label(nodes, hub)}: {', '.join(sigs)} "
                  f"(compilers d. {rd[0] if rd else '?'}–{rd[-1] if rd else '?'}). A second CL if its branches are "
                  f"independent and its wording has its own features; a dive that spread if it is late and copies a line.")
        print_trie(sub, nodes, b, max_lines)
    print_raising(a)
    print_swaps(a)
    print_identifications(a)
    print_checks(a)
    if a["suspects"]:
        print("\n## Possibly the same person (check, then add to selection.merge):")
        for x, y in a["suspects"]:
            print(f"   {x}  ~  {y}")
    if part:
        print("\n## Partial / unplaced (kept out of the tree): " +
              ", ".join(f"{n['sig']}={n['id']}" for n in part))
    if a["elements"]:
        print_synoptic(a)
    no_dates = [nodes[k]["ar"] for b in a["bundles"] for k, r in b["roles"].items()
                if r not in ("compiler",) and not nodes[k]["d"]]
    if no_dates:
        print("\n## Key narrators without a death date in selection.people: " + "، ".join(dict.fromkeys(no_dates)))


def print_identifications(a: dict) -> None:
    """How the narrators who matter (Companion, CL, PCLs, dive joins) were identified."""
    nodes = a["nodes"]
    keys = []
    for b in a["bundles"]:
        keys += [b["top"]] + [k for k, r in b["roles"].items() if r in ("CL", "seeming CL", "PCL", "collector")]
    keys = [k for k in dict.fromkeys(keys) if k in nodes and k != PROPHET]
    if not keys:
        return
    print("\n## Identifications of the key narrators (check doubtful ones with icma_show / search.py show)")
    for k in keys:
        nd = nodes[k]
        p = nd.get("person")
        spell = f"; {len(nd['aka'])} spellings: " + " / ".join(nd["aka"][:4]) if len(nd.get("aka", [])) > 1 else ""
        if p:
            how = {"unique": "only Tahdhib person with this name",
                   "neighbours": "chosen by teacher/student",
                   "written": "from the name written in the chain, confirmed by teacher/student"}.get(p["how"], p["how"] or "")
            print(f"   {nd['ar']}: Tahdhib al-Kamal no. {p['entry']}, {how}; Taqrib: {p['grade'] or '-'}, tabaqa "
                  f"{p['tabaqa'] or '-'}, d. {nd['d'] or '?'}{spell}")
        else:
            short = len(normalize_words(nd["ar"]).split()) <= 2
            print(f"   {nd['ar']}: not identified in Tahdhib al-Kamal{' (a short name: check which person it is)' if short else ''}"
                  f"{spell}")


def print_checks(a: dict) -> None:
    checks = a.get("checks") or []
    if not checks:
        return
    nodes = a["nodes"]
    print("\n## Link checks (Tahdhib al-Kamal lists and death years): possible dropped links or wrong identifications")
    what = {"unlisted": "not in each other's teacher/student lists",
            "gap": "student died {y} years after the teacher",
            "gap (from tabaqa)": "student about {y} years later than the teacher (by tabaqa)",
            "late teacher": "teacher died {y} years after the student",
            "late teacher (from tabaqa)": "teacher about {y} years later than the student (by tabaqa)"}
    for c in checks[:25]:
        y = abs(c["years"]) if c["years"] is not None else "?"
        print(f"   {nodes[c['student']]['ar']} ← {nodes[c['teacher']]['ar']}: "
              + "; ".join(what[k].format(y=y) for k in c["kinds"]) + f"  [{', '.join(c['sigs'][:8])}"
              + (f", +{len(c['sigs']) - 8}" if len(c["sigs"]) > 8 else "") + "]")
    if len(checks) > 25:
        print(f"   … {len(checks) - 25} more in analysis.json (checks)")


def print_trie(ns: list[dict], nodes: dict, b: dict, max_lines: int) -> None:
    trie = {}
    for n in ns:
        t = trie
        for k in [k for k in n["chain"] if k != PROPHET] + [n["compiler"]]:
            t = t.setdefault(k, {"_": []})
        t["_"].append(n["sig"])

    def count(t):
        return len(t["_"]) + sum(count(v) for k, v in t.items() if k != "_")

    lines = []

    def walk(t, depth, prefix):
        kids = [(k, v) for k, v in t.items() if k != "_"]
        kids.sort(key=lambda kv: -count(kv[1]))
        for i, (k, v) in enumerate(kids):
            last = i == len(kids) - 1
            role = b["roles"].get(k, "")
            role = f"  ◆ {role}" if role and role != "compiler" else ""
            sig = f"  [{', '.join(v['_'])}]" if v["_"] else ""
            lines.append(f"{prefix}{'└─ ' if last else '├─ '}{label(nodes, k)} ({count(v)}){role}{sig}")
            walk(v, depth + 1, prefix + ("   " if last else "│  "))

    walk(trie, 0, "   ")
    for l in lines[:max_lines]:
        print(l)
    if len(lines) > max_lines:
        print(f"   … {len(lines) - max_lines} more lines (use --max-lines)")


FORM_ORDER = ["marfu", "mursal", "mawquf", "maqtu", "other"]
FORM_MARK = {"marfu": "M", "mursal": "R", "mawquf": "Q", "maqtu": "T", "other": "?"}


def print_raising(a: dict) -> None:
    """Raising test: does the attribution (to the Prophet, a Companion, a Successor) follow the lines?"""
    nodes = a["nodes"]
    found = {n["form"] for n in a["narrations"] if not n.get("dup_of")}
    print("\n## Raising test (rafʿ): the form of attribution in each line below the CL")
    if found <= {"marfu"}:
        print("   every chain is marfūʿ; nothing to test. (Search for mawqūf/maqṭūʿ/mursal versions of the text "
              "before concluding that it was always attributed to the Prophet.)")
        return
    print("   " + "  ".join(f"{FORMS[f]:>7}" for f in FORM_ORDER) + "   line")
    for b in a["bundles"]:
        if not b["cl"]:
            continue
        print(f"-- Bundle {b['id']} (CL {nodes[b['cl']]['ar']})")
        for line, c in sorted(b["forms"].items(), key=lambda x: -sum(x[1].values())):
            name = nodes[line]["ar"] if line in nodes else line
            print("   " + "  ".join(f"{c.get(f, 0) or '·':>7}" for f in FORM_ORDER) + f"   {name}")
        odd = [n for n in a["narrations"] if n.get("bundle") == b["id"] and not n.get("dup_of") and n["form"] != "marfu"]
        if odd:
            print("   not marfūʿ: " + ", ".join(f"{n['sig']} {FORMS[n['form']]}" +
                                               (f" from {nodes[n['short']]['ar']}" if n.get("short") else "") +
                                               f" ({nodes[n['compiler']]['ar']})" for n in odd))
        real = {k: v for k, v in b["forms"].items() if k in nodes}
        with_m = [k for k, v in real.items() if v.get("marfu")]
        without = [k for k, v in real.items() if not v.get("marfu")]
        big_without = [k for k in without if sum(real[k].values()) >= 2]
        if len(with_m) >= 2 and not odd:
            print("   → every line is marfūʿ: the attribution to the Prophet goes back at least to the CL.")
        elif len(with_m) == 1 and without:
            print(f"   → marfūʿ only in the line of {nodes[with_m[0]]['ar']}: the raising probably happened in that "
                  f"line (at the PCL or later), unless the other lines dropped it.")
        elif len(with_m) >= 2 and not big_without:
            print("   → marfūʿ in several independent lines, so the attribution goes back at least to the CL; the "
                  "chains above are isolated exceptions (one narrator or compiler shortened or raised the chain, or "
                  "the source dropped a link). Read them before deciding.")
        elif with_m and big_without:
            print("   → the lines differ: " + "، ".join(nodes[k]["ar"] for k in big_without) + " have no marfūʿ "
                  "chain. The CL may have given both forms, or the raising happened in the marfūʿ lines. Compare "
                  "the dates and places of the lines.")
        elif not with_m:
            print("   → no line is marfūʿ: the CL's version did not name the Prophet.")


def print_swaps(a: dict) -> None:
    nodes = a["nodes"]
    if not a.get("swaps"):
        return
    bmap = {b["id"]: b for b in a["bundles"]}
    print("\n## Bundles with another earliest authority, compared with the bigger bundles (a changed Companion?)")
    for s in a["swaps"]:
        b, h = bmap[s["bundle"]], bmap[s["host"]]
        print(f"-- Bundle {b['id']} ({nodes[b['top']]['ar']}, {b['chains']} chains) vs bundle {h['id']} "
              f"({nodes[h['top']]['ar']}, CL {nodes[h['cl']]['ar']})")
        if s["shared"]:
            print("   shared narrators: " + "; ".join(
                f"{nodes[k]['ar']} ({where}{', line ' + nodes[ln]['ar'] if ln in nodes else ''})"
                for k, where, ln in s["shared"]))
        else:
            print("   shared narrators: none")
        if s["chains"]:
            print("   closest wording among bundle " + h["id"] + "'s lines (Dice on word pairs, 1 = identical): " +
                  "; ".join(f"{sig} → {nodes[l1]['ar']} {s1:.2f}" + (f" (next {nodes[l2]['ar']} {s2:.2f})" if l2 else "")
                            for sig, l1, s1, l2, s2 in s["chains"][:12]) +
                  (f"; … {len(s['chains']) - 12} more" if len(s["chains"]) > 12 else ""))
        below = [x for x in s["shared"] if x[1] in ("CL", "below CL")]
        close = [c for c in s["chains"] if c[2] >= 0.7 and c[2] - c[4] >= 0.15]
        if below or close:
            print("   → possible dive with a changed Companion: " +
                  ("it shares narrators at or below the CL" if below else "") +
                  (" and " if below and close else "") +
                  (f"{len(close)} chain(s) follow one line's wording closely" if close else "") + ".")
        elif not s["shared"]:
            print("   → no shared narrators: if the reconstructed cores agree, this is independent support "
                  "(methodology §6).")


def print_synoptic(a: dict) -> None:
    els = a["elements"]
    nodes = a["nodes"]
    print("\n## Synoptic matn table (✓ element present, · absent, ~ no own matn; form: M marfūʿ, R mursal, "
          "Q mawqūf, T maqṭūʿ, ? other)")
    print("   " + "  ".join(f"{e['key']}={e.get('en', '')}" for e in els))
    rows = [n for n in a["narrations"] if not n.get("dup_of")]
    for bid in [b["id"] for b in a["bundles"]] + [""]:
        sub = [n for n in rows if n.get("bundle", "") == bid]
        if not sub:
            continue
        print(f"-- {'Bundle ' + bid if bid else 'Partial'}")
        if bid:
            sub.sort(key=lambda n: (n.get("line", ""), [int(x) if x.isdigit() else x
                                                         for x in re.findall(r"\d+|\D+", n["sig"])]))
        for n in sub:
            marks = "".join("✓" if e["key"] in n["el"] else "·" if n["own"] or e.get("in", "matn") != "matn" else "~"
                            for e in els)
            ln = n.get("line", "")
            line = nodes.get(ln, {}).get("ar", ln) if bid else ""
            print(f"   {n['sig']:<5} {FORM_MARK[n['form']]} {marks}  {line[:28]:<28} {nodes[n['compiler']]['ar'][:24]}")


# --- commands ---------------------------------------------------------------------------------------------

def cmd_new(slug: str) -> None:
    d = reports_dir() / slug
    d.mkdir(parents=True, exist_ok=True)
    for name, tpl in (("selection.json", SELECTION_TEMPLATE), ("story.json", STORY_TEMPLATE)):
        p = d / name
        if not p.exists():
            p.write_text(json.dumps(tpl, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"created {d}  (fill selection.json, then: python icma.py analyse {d})")


def analyse(d: Path) -> dict:
    sel = load_json(d / "selection.json", SELECTION_TEMPLATE)
    a = build(sel)
    (d / "analysis.json").write_text(json.dumps(a, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    return a


def cmd_render(d: Path) -> None:
    a = analyse(d)
    story = load_json(d / "story.json", STORY_TEMPLATE)
    wanted = {normalize_words(x) for s in story["slides"] for x in s.get("focus", [])}
    wanted |= {normalize_words(x) for x in story["roles"]}
    known = set(a["nodes"]) | {normalize_words(x) for n in a["nodes"].values() for x in [n["ar"], *n.get("aka", [])]}
    unknown = [x for x in wanted if x not in known and x not in ("prophet", "@prophet")]
    if unknown:
        print("!! names in story.json not found among the chart's narrators: " + "، ".join(unknown))
    tpl = (SKILL_DIR / "scripts" / "template.html").read_text(encoding="utf-8")
    payload = json.dumps({"a": a, "story": story}, ensure_ascii=False, default=list).replace("</", "<\\/")
    title = a["title_en"] or a["title_ar"] or d.name
    out = d / "index.html"
    out.write_text(tpl.replace("/*__DATA__*/null", payload).replace("__TITLE__", escape(title)), encoding="utf-8")
    print(f"wrote {out}")


def escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[1] not in ("new", "analyse", "analyze", "render"):
        sys.exit(__doc__)
    cmd, arg = sys.argv[1], sys.argv[2]
    if cmd == "new":
        cmd_new(arg)
    elif cmd in ("analyse", "analyze"):
        ml = int(sys.argv[sys.argv.index("--max-lines") + 1]) if "--max-lines" in sys.argv else 120
        print_summary(analyse(resolve_dir(arg)), ml)
    else:
        cmd_render(resolve_dir(arg))


if __name__ == "__main__":
    main()
