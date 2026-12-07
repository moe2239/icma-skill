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
    """Maps written/full names to one key per person, using selection.merge and selection.people."""

    def __init__(self, merge: dict, people: dict):
        self.alias, self.label, self.info = {}, {}, {}
        for canon, variants in merge.items():
            k = normalize_words(canon)
            self.label[k] = canon
            for v in [canon, *variants]:
                self.alias[normalize_words(v)] = k
        for name, info in people.items():
            k = self.key(name)
            self.label.setdefault(k, name)
            self.info[k] = info

    def key(self, name: str) -> str:
        n = normalize_words(name)
        return self.alias.get(n, n)

    def add(self, name: str) -> str:
        k = self.key(name)
        self.label.setdefault(k, name.strip())
        return k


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
        f"""SELECT r.*, b.title, b.author, b.death FROM report r JOIN book b USING (book_id)
            WHERE r.report_id IN ({','.join(map(str, ids))})""")}
    missing = [i for i in ids if i not in rows]
    chains = defaultdict(list)
    for n in con.execute(f"""SELECT report_id, pos, written, full_name, term FROM narrator
                             WHERE report_id IN ({','.join(map(str, ids))}) ORDER BY report_id, pos DESC"""):
        chains[n["report_id"]].append(n)

    names = Names(sel["merge"], sel["people"])
    names.label[PROPHET] = "النبي ﷺ"
    elements = [{**e, "re": re.compile(normalize(e["pattern"]))} for e in sel["elements"] if e.get("pattern")]
    version_of = {int(i): v for v, spec in sel["versions"].items() for i in spec.get("ids", [])}

    narrations = []
    for rid in ids:
        r = rows.get(rid)
        if r is None:
            continue
        chain, terms, prophet = [], [], False
        for n in chains[rid]:  # top-down: Companion side first
            nm = (n["full_name"] or n["written"] or "").strip()
            if not nm:
                continue
            if is_prophet(nm):
                prophet = True
                continue
            k = names.add(nm)
            if chain and chain[-1] == k:
                continue
            chain.append(k)
            terms.append(n["term"] or "")
        comp = names.add(r["author"] or r["title"])
        comp_key = "@" + comp
        names.label[comp_key] = names.label[comp]
        if comp in names.info:
            names.info[comp_key] = names.info[comp]
        marfu = r["ascription"] == "marfu" or prophet
        m = r["matn"] or ""
        own = own_matn(m, r["matn_reference"])
        nm_matn = normalize_words(m)
        narrations.append({
            "id": rid, "chain": ([PROPHET] if marfu else []) + chain, "terms": terms, "compiler": comp_key,
            "full": r["report_type"] == "full_isnad" and bool(chain), "asc": r["ascription"] or "",
            "book": r["title"], "book_id": r["book_id"], "author": r["author"], "death": r["death"],
            "ref": ref_text(r["part"], r["page_no"], r["hadith_number"]),
            "url": f"https://shamela.ws/book/{r['book_id']}/{r['page_id']}",
            "isnad": r["isnad"] or "", "matn": m, "mref": r["matn_reference"] or "", "own": own,
            "note": r["author_comment"] or "",
            "el": [e["key"] for e in elements if element_found(e, own, nm_matn, normalize_words(r["isnad"] or ""))],
            "version": version_of.get(rid, ""),
        })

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
    order = sorted(groups, key=lambda k: -len(groups[k]))
    bundles = []
    for i, top in enumerate(order):
        bid = letters(i)
        for j, n in enumerate(sorted(groups[top], key=lambda n: (n["death"] or 9999, n["book_id"], n["id"])), 1):
            n["bundle"], n["sig"] = bid, f"{bid}{j}"
        bundles.append(analyse_bundle(bid, top, groups[top]))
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
            info = names.info.get(k, {})
            nodes[k] = {"ar": names.label.get(k, k), "en": info.get("en", ""), "d": info.get("d"),
                        "place": info.get("place", ""), "note": info.get("note", ""),
                        "kind": "prophet" if k == PROPHET else "compiler" if k.startswith("@") else "narrator"}
        nodes[n["compiler"]]["d"] = nodes[n["compiler"]]["d"] or n["death"]

    return {"built": date.today().isoformat(), "db": meta, "missing": missing,
            "title_en": sel["title_en"], "title_ar": sel["title_ar"], "definition": sel["definition"],
            "searches": sel["searches"],
            "elements": [{k: v for k, v in e.items() if k != "re"} for e in elements],
            "versions": {v: {k: x for k, x in s.items() if k != "ids"} for v, s in sel["versions"].items()},
            "nodes": nodes, "narrations": narrations, "bundles": bundles,
            "suspects": suspects(narrations, nodes)}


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
    for n in ns:
        path = [k for k in n["chain"] if k != PROPHET] + [n["compiler"]]
        for i, k in enumerate(path):
            s = st[k]
            s["chains"].add(n["sig"])
            s["compilers"].add(n["compiler"])
            s["pos"].append(i)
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
    dives = [n["sig"] for n in ns if cl and cl not in n["chain"] and n["compiler"] != cl]
    return {"id": bid, "top": top, "chains": len(ns), "compilers": len({n["compiler"] for n in ns}),
            "cl": cl, "cl_kind": kind, "roles": roles, "stats": stats, "dives": dives}


def suspects(narrations: list[dict], nodes: dict) -> list[list[str]]:
    """Name pairs that are probably one person: one name's words contained in the other's, sharing a teacher
    or a student in the chains (e.g. عبد الله بن سخبرة / أبو معمر عبد الله بن سخبرة)."""
    nbr = defaultdict(set)
    for n in narrations:
        c = n["chain"] + [n["compiler"]]
        for a, b in zip(c, c[1:]):
            nbr[a].add(("s", b))
            nbr[b].add(("t", a))
    keys = [k for k in nodes if nodes[k]["kind"] == "narrator"]
    out = []
    for i, a in enumerate(keys):
        wa = set(a.split())
        for b in keys[i + 1:]:
            wb = set(b.split())
            small, big = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
            if len(small) >= 2 and small <= big and nbr[a] & nbr[b]:
                out.append([nodes[a]["ar"], nodes[b]["ar"]])
            elif len(small) == 1 and small <= big and len(nbr[a] & nbr[b]) >= 2:
                out.append([nodes[a]["ar"], nodes[b]["ar"]])
    return out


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
    for b in a["bundles"]:
        sub = [n for n in full if n["bundle"] == b["id"]]
        print(f"\n## Bundle {b['id']}: {label(nodes, b['top'])} — {b['chains']} chains, {b['compilers']} compilers")
        if b["cl"]:
            s = b["stats"][b["cl"]]
            print(f"   earliest branching: {label(nodes, b['cl'])} → {b['cl_kind']} "
                  f"({s['students']} students, {s['pcl_students']} of them branch again, {s['compilers']} compilers)")
        else:
            print("   no branching node: single strand(s) only")
        if b["dives"]:
            print(f"   chains avoiding it (dive candidates): {', '.join(b['dives'])}")
        print_trie(sub, nodes, b, max_lines)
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


def line_of(n: dict, b: dict) -> str:
    """The CL's student (and next branching node) this chain runs through: the unit of the matn test."""
    chain = [k for k in n["chain"] if k != PROPHET] + [n["compiler"]]
    cl = b["cl"]
    if not cl or cl not in chain:
        return "(avoids CL)"
    i = chain.index(cl)
    return chain[i + 1] if i + 1 < len(chain) else "(CL)"


def print_synoptic(a: dict) -> None:
    els = a["elements"]
    nodes = a["nodes"]
    print("\n## Synoptic matn table (✓ element present, · absent, ~ no own matn)")
    print("   " + "  ".join(f"{e['key']}={e.get('en', '')}" for e in els))
    bmap = {b["id"]: b for b in a["bundles"]}
    rows = [n for n in a["narrations"] if not n.get("dup_of")]
    for bid in [b["id"] for b in a["bundles"]] + [""]:
        sub = [n for n in rows if n.get("bundle", "") == bid]
        if not sub:
            continue
        print(f"-- {'Bundle ' + bid if bid else 'Partial'}")
        if bid:
            sub.sort(key=lambda n: (line_of(n, bmap[bid]), n["sig"]))
        for n in sub:
            marks = "".join("✓" if e["key"] in n["el"] else "·" if n["own"] or e.get("in", "matn") != "matn" else "~"
                            for e in els)
            line = nodes.get(line_of(n, bmap[bid]), {}).get("ar", line_of(n, bmap[bid])) if bid else ""
            print(f"   {n['sig']:<5} {marks}  {line[:28]:<28} {nodes[n['compiler']]['ar'][:24]}")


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
    known = set(a["nodes"]) | {normalize_words(n["ar"]) for n in a["nodes"].values()}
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
