"""The public web pages of the ICMA connector: the homepage (statistics and a picture of the database) and the
table of books. Everything is computed from the database once, when the server starts, and kept in memory; the
server is restarted after each database update (icma-update db).
"""
from __future__ import annotations

import csv
import functools
import html
import io
import json
import re
import sqlite3
from pathlib import Path

ASCRIPTION = {  # key in the database -> (label, explanation)
    "marfu": ("Marfūʿ · Prophet", "attributed to the Prophet ﷺ"),
    "mawquf": ("Mawqūf · Companions", "a Companion's saying or deed"),
    "maqtu": ("Maqṭūʿ · Successors", "a Successor's or later authority's saying"),
    "other": ("Other", "not classified"),
}


@functools.lru_cache(maxsize=1)
def load(db: str) -> dict:
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    meta = {k: json.loads(v) for k, v in con.execute("SELECT k, v FROM meta")}
    # reports by the author's death, in 20-year bins ending on the wave limits (181–200, 201–220, …)
    bins = [{"lo": lo, "hi": lo + 19, "reports": r, "books": b} for lo, r, b in con.execute(
        "SELECT ((death - 1) / 20) * 20 + 1 AS lo, SUM(reports), SUM(reports > 0) FROM book "
        "WHERE death > 0 AND reports > 0 GROUP BY lo ORDER BY lo")]
    undated = con.execute("SELECT COALESCE(SUM(reports), 0) FROM book WHERE death IS NULL").fetchone()[0]
    pre_hijra = con.execute("SELECT COALESCE(SUM(reports), 0) FROM book WHERE death <= 0").fetchone()[0]
    asc = dict(con.execute("SELECT COALESCE(ascription, 'other'), COUNT(*) FROM report GROUP BY 1"))
    ascription = [{"key": k, "label": ASCRIPTION[k][0], "note": ASCRIPTION[k][1], "n": asc.get(k, 0)}
                  for k in ASCRIPTION]
    ascription.append({"key": "rest", "label": "Other", "note": "other labels",
                       "n": sum(v for k, v in asc.items() if k not in ASCRIPTION)}) if any(
        k not in ASCRIPTION for k in asc) else None
    ascription = sorted([a for a in ascription if a["n"]], key=lambda a: -a["n"])
    books = [dict(zip(("id", "title", "author", "death", "category", "wave", "pages", "done", "reports"), row))
             for row in con.execute("SELECT book_id, title, author, death, category, wave, pages, pages_done, reports "
                                    "FROM book ORDER BY wave, death, title")]
    con.close()
    return {"meta": meta, "bins": bins, "undated": undated, "pre_hijra": pre_hijra, "ascription": ascription, "books": books}


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


STYLE = """
:root{color-scheme:light only;--bg:#f5f7f5;--surface:#ffffff;--ink:#17231c;--ink2:#56645b;--ink3:#7b877f;--line:#e2e8e4;
 --brand:#1f4d3a;--brand-ink:#ffffff;--accent:#1d8558;--track:#d3ebdd;--hover:#eef5f0;--code:#eef3f0;--shadow:0 1px 2px rgba(0,0,0,.05)}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent)}a:hover{text-decoration-thickness:2px}
.wrap{max-width:1080px;margin:0 auto;padding:0 20px}
header.top{background:var(--brand);color:var(--brand-ink)}
header.top .wrap{display:flex;align-items:center;gap:20px;padding-top:14px;padding-bottom:14px;flex-wrap:wrap}
header.top .name{font-weight:650;font-size:17px;color:inherit;text-decoration:none}
header.top nav{display:flex;gap:18px;margin-left:auto;flex-wrap:wrap}
header.top nav a{color:inherit;opacity:.85;text-decoration:none;font-size:15px}header.top nav a:hover{opacity:1;text-decoration:underline}
.card{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:22px 24px;box-shadow:var(--shadow)}
h1{font-size:34px;line-height:1.2;margin:0 0 10px}h2{font-size:21px;margin:0 0 4px}
.sub{color:var(--ink2);margin:0 0 16px}.small{font-size:14px;color:var(--ink2)}
code{background:var(--code);padding:2px 7px;border-radius:6px;font-size:.92em}
.num{font-variant-numeric:tabular-nums}
footer{color:var(--ink3);font-size:14px;padding:34px 0 50px}
#tip{position:fixed;pointer-events:none;z-index:9;background:var(--surface);color:var(--ink);border:1px solid var(--line);
 border-radius:9px;padding:8px 11px;box-shadow:0 6px 20px rgba(0,0,0,.14);font-size:14px;line-height:1.4;opacity:0;transition:opacity .08s;max-width:290px}
#tip b{font-size:16px;display:block}#tip span{color:var(--ink2)}
"""

TIP_JS = """
const tip = document.getElementById("tip");
function showTip(e, strong, rest) {
  tip.replaceChildren();
  const b = document.createElement("b"); b.textContent = strong; tip.append(b);
  for (const r of rest) { const s = document.createElement("span"); s.textContent = r; tip.append(s, document.createElement("br")); }
  let x, y;
  if (e.clientX !== undefined && e.type !== "focus") { x = e.clientX; y = e.clientY; }
  else { const r = e.target.getBoundingClientRect(); x = r.left + r.width / 2; y = r.top; }
  tip.style.opacity = 1;
  const w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.min(innerWidth - w - 8, Math.max(8, x - w / 2)) + "px";
  tip.style.top = Math.max(8, y - h - 14) + "px";
}
function hideTip() { tip.style.opacity = 0; }
const fmt = n => n.toLocaleString("en-US");
const compact = n => n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 0 : 1).replace(/\\.0$/, "") + "M" : n >= 1e4 ? Math.round(n / 1e3) + "K" : fmt(n);
"""


def _header(active: str) -> str:
    links = [("/", "Home"), ("/method", "Method"), ("/books", "Books"), ("/r/niyyat", "Example report"),
             ("/changelog", "What changed"), ("https://github.com/moe2239/icma-skill", "GitHub")]
    nav = "".join(f'<a href="{u}"{" aria-current=page" if u == active else ""}>{t}</a>' for u, t in links)
    return f'<header class="top"><div class="wrap"><a class="name" href="/">ICMA hadith analysis</a><nav>{nav}</nav></div></header>'


FOOTER = """<footer><div class="wrap">Texts from <a href="https://shamela.ws">al-Maktaba al-Shāmila</a> ·
Report pages are public by link · Code MIT, data CC BY 4.0 · <a href="https://github.com/moe2239/icma-skill">GitHub</a> ·
<a href="https://www.youtube.com/@MuhammadfromGOD">YouTube</a></div></footer>"""


# --- homepage --------------------------------------------------------------------------------------------------

HOME = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ICMA hadith analysis for Claude</title>
<meta name="description" content="Isnad-cum-matn analysis of any hadith in Claude, on __REPORTS__ screened hadith reports from the early collections.">
<style>__STYLE__
.hero{padding:40px 0 24px}
.hero .lead{font-size:19px;color:var(--ink2);max-width:760px;margin:0 0 20px}
.connect{display:flex;flex-wrap:wrap;gap:14px;align-items:center}
.endpoint{display:flex;align-items:center;gap:0;border:1px solid var(--line);border-radius:10px;background:var(--surface);overflow:hidden}
.endpoint code{background:none;font-size:16px;padding:10px 14px}
.endpoint button{border:0;border-left:1px solid var(--line);background:var(--hover);color:var(--ink);font:inherit;font-size:14px;padding:10px 14px;cursor:pointer}
.endpoint button:hover{background:var(--track)}
.steps{margin:14px 0 0;color:var(--ink2);font-size:15px}
.news{margin:18px 0 0;padding:10px 14px;border-left:4px solid var(--accent);background:var(--surface);border-radius:0 10px 10px 0;font-size:15px;max-width:860px}
.news b{color:var(--brand)}
.figures{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px;margin:4px 0 10px}
.figures .card{padding:18px 20px;text-align:left}
.figures .value{font-size:30px;font-weight:700;line-height:1.1;white-space:nowrap}
.figures .label{font-size:14px;color:var(--ink2);margin-top:4px;white-space:nowrap}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:18px}
#chart{width:100%;height:auto;display:block;margin-top:12px;overflow:visible}
#chart text{font-size:12px;fill:var(--ink2)}#chart .wave{font-size:12.5px;fill:var(--ink);font-weight:600}
#chart .grid{stroke:var(--line);stroke-width:1}#chart .bar{fill:var(--accent)}
#chart .hit{fill:transparent;cursor:default;outline:none}#chart .hit:hover+.bar,#chart .hit:focus+.bar{filter:brightness(1.15)}
#chart .hit:focus-visible{stroke:var(--ink);stroke-width:1.5}
details{margin-top:12px}summary{cursor:pointer;color:var(--accent);font-size:14px}
table.data{border-collapse:collapse;width:100%;margin-top:10px;font-size:14px}
table.data th,table.data td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}
table.data td.n,table.data th.n{text-align:right;font-variant-numeric:tabular-nums}
.meters{list-style:none;margin:14px 0 0;padding:0}
.meters li{display:grid;grid-template-columns:1fr auto;gap:2px 14px;margin:0 0 16px}
.meters .nm{font-weight:600}.meters .nm span{font-weight:400;color:var(--ink2);font-size:14px}
.meters .fig{font-weight:650;font-size:17px;text-align:right}
.meters .track{grid-column:1/3;height:10px;border-radius:5px;background:var(--track);overflow:hidden}
.meters .fill{height:100%;border-radius:5px;background:var(--accent)}
.hbars{margin-top:14px}
.hbar{display:grid;grid-template-columns:190px 1fr;align-items:center;gap:12px;margin:0 0 12px;outline:none}
.hbar .nm{font-size:15px;line-height:1.25}.hbar .nm span{display:block;font-size:12.5px;color:var(--ink2)}
.hbar .row{display:flex;align-items:center;gap:8px}
.hbar .b{height:20px;background:var(--accent);border-radius:0 4px 4px 0;min-width:2px}
.hbar .v{font-size:14px;font-weight:600;white-space:nowrap}
.hbar:hover .b,.hbar:focus .b{filter:brightness(1.15)}.hbar:focus-visible{outline:2px solid var(--ink);outline-offset:3px;border-radius:4px}
.grid2 h2,section.card>h2{margin-bottom:6px}
.how ol{list-style:none;counter-reset:s;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:18px;padding:0;margin:16px 0 14px}
.how li{counter-increment:s;font-size:14px;color:var(--ink2);line-height:1.45}
.how li::before{content:counter(s);display:grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--track);color:var(--brand);font-weight:700;margin-bottom:8px}
.how li b{display:block;color:var(--ink);font-size:15.5px;margin-bottom:2px}
@media (max-width:980px){.figures{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (max-width:860px){.grid2{grid-template-columns:1fr}h1{font-size:28px}
 .how ol{grid-template-columns:1fr;gap:12px}.how li{display:grid;grid-template-columns:28px 1fr;column-gap:12px}.how li::before{grid-row:1/3;margin:0}}
@media (max-width:560px){.figures{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.figures .card{padding:14px 16px}.figures .value{font-size:24px}.hbar{grid-template-columns:140px 1fr}.endpoint code{font-size:14px;padding:9px 10px}h1{font-size:25px}}
</style></head><body>
__HEADER__
<main class="wrap">
<section class="hero">
  <h1>Trace a hadith back to the person who first spread it</h1>
  <p class="lead">Ask Claude for an ICMA report of any hadith: the chain chart, the common link, and how it came to be.</p>
  <div class="connect">
    <div class="endpoint"><code id="ep">__ENDPOINT__</code><button type="button" id="copy">Copy</button></div>
    <a href="/r/niyyat">Example report →</a>
  </div>
  <p class="steps">Claude Desktop or claude.ai → <b>Settings → Connectors → Add custom connector</b> → paste the address.</p>
  __NEWS__
</section>

<section class="figures" aria-label="The database in numbers">
  <div class="card"><div class="value" id="f-reports"></div><div class="label">Reports</div></div>
  <div class="card"><div class="value" id="f-full"></div><div class="label">Complete chains</div></div>
  <div class="card"><div class="value" id="f-marfu"></div><div class="label">Marfūʿ</div></div>
  <div class="card"><div class="value" id="f-books"></div><div class="label">Books</div></div>
  <div class="card"><div class="value" id="f-links"></div><div class="label">Narrator links</div></div>
</section>
<p class="small">Updated <span id="f-built"></span> · <a href="/books">All books and their coverage →</a></p>

<section class="card" style="margin-top:22px">
  <h2>Reports by the author's death</h2>
  <svg id="chart" role="img" aria-labelledby="chart-desc"><desc id="chart-desc"></desc></svg>
  <details><summary>Show as a table</summary><table class="data" id="bins-table"><thead><tr>
    <th>Authors who died</th><th class="n">Books</th><th class="n">Reports</th></tr></thead><tbody></tbody></table></details>
</section>

<div class="grid2">
  <section class="card">
    <h2>Screening progress</h2>
    <ul class="meters" id="waves"></ul>
  </section>
  <section class="card">
    <h2>Who the reports go back to</h2>
    <div class="hbars" id="asc"></div>
  </section>
</div>

<section class="card how" style="margin-top:18px">
  <h2>How a report is made</h2>
  <ol>
    <li><b>Collect</b>every version of the hadith in the database</li>
    <li><b>Clean</b>identify the narrators, drop repeats, check each link</li>
    <li><b>Find the common link</b>the narrator where the chains first branch out</li>
    <li><b>Compare the wording</b>does the text vary along the same branches?</li>
    <li><b>Date</b>the shared version goes back to the common link's lifetime</li>
  </ol>
  <a href="/method">Read the full method →</a>
</section>
</main>
__FOOTER__
<div id="tip" role="tooltip"></div>
<script>
const D = __DATA__;
__TIP_JS__
const M = D.meta;
document.getElementById("f-reports").textContent = fmt(M.reports);
document.getElementById("f-full").textContent = fmt(M.full_isnad);
document.getElementById("f-marfu").textContent = fmt(M.marfu);
document.getElementById("f-books").textContent = fmt(M.books_with_reports);
document.getElementById("f-links").textContent = fmt(M.narrator_links);
document.getElementById("f-built").textContent = M.built;
document.getElementById("copy").onclick = async e => {
  try { await navigator.clipboard.writeText(document.getElementById("ep").textContent); e.target.textContent = "Copied"; }
  catch { e.target.textContent = "Select and copy"; }
  setTimeout(() => e.target.textContent = "Copy", 1800);
};

/* --- column chart: reports by the author's death, with the four waves marked --- */
(function () {
  const svg = document.getElementById("chart"), NS = "http://www.w3.org/2000/svg";
  const bins = D.bins, waves = M.waves;
  const W = 1000, H = 340, L = 52, R = 10, T = 38, B = 44, pw = W - L - R, ph = H - T - B;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const el = (n, a, parent = svg) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); parent.append(e); return e; };
  const first = bins[0].lo, last = Math.max(bins[bins.length - 1].hi, waves[waves.length - 1].max_death);
  const nb = Math.round((last + 1 - first) / 20), slot = pw / nb, bw = Math.min(24, slot - 6);
  const x = year => L + (year - first) / (last + 1 - first) * pw;
  const max = Math.max(...bins.map(b => b.reports));
  const step = [1e3, 2e3, 5e3, 1e4, 2e4, 25e3, 5e4, 1e5, 2e5, 25e4, 5e5].find(s => max / s <= 5) || 1e6;
  const top = Math.ceil(max / step) * step, y = v => T + ph - v / top * ph;
  for (let v = 0; v <= top; v += step) {
    el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid" });
    el("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end", class: "num" }).textContent = compact(v);
  }
  // wave bands: a hairline at each cut-off and the wave's name above its span
  let start = first;
  for (const w of waves) {
    const x0 = x(start), x1 = x(w.max_death + 1);
    if (start > first) el("line", { x1: x0, x2: x0, y1: T - 22, y2: T + ph, class: "grid" });
    const t = el("text", { x: (x0 + x1) / 2, y: T - 18, "text-anchor": "middle", class: "wave" });
    t.textContent = x1 - x0 > 150 ? `${w.label} · to ${w.max_death} AH` : `${w.label.replace("Wave ", "W")} · ${w.max_death}`;
    start = w.max_death + 1;
  }
  const byLo = Object.fromEntries(bins.map(b => [b.lo, b]));
  for (let i = 0; i < nb; i++) {
    const b0 = first + i * 20, b = byLo[b0] || { lo: b0, hi: b0 + 19, reports: 0, books: 0 };
    const cx = L + (i + .5) * slot;
    if (b.hi % 100 === 0 || b.hi === last) el("text", { x: L + (i + 1) * slot, y: T + ph + 18, "text-anchor": "middle", class: "num" }).textContent = b.hi;
    const hit = el("rect", { x: L + i * slot, y: T, width: slot, height: ph, class: "hit", tabindex: 0,
      "aria-label": `${b.lo}–${b.hi} AH: ${fmt(b.reports)} reports from ${b.books} books` });
    if (b.reports > 0) {
      const h = Math.max(2, y(0) - y(b.reports)), x0 = cx - bw / 2, yb = y(0), r = Math.min(4, h);
      el("path", { class: "bar", d: `M${x0},${yb}V${yb - h + r}Q${x0},${yb - h} ${x0 + r},${yb - h}H${x0 + bw - r}Q${x0 + bw},${yb - h} ${x0 + bw},${yb - h + r}V${yb}Z` });
    } else el("g", {});
    const show = e => showTip(e, `${fmt(b.reports)} reports`, [`authors who died ${b.lo}–${b.hi} AH`, `${b.books} books`]);
    hit.addEventListener("pointermove", show); hit.addEventListener("focus", show);
    hit.addEventListener("pointerleave", hideTip); hit.addEventListener("blur", hideTip);
  }
  el("line", { x1: L, x2: W - R, y1: y(0), y2: y(0), class: "grid" });
  el("text", { x: L + pw / 2, y: H - 4, "text-anchor": "middle" }).textContent = "Author's death (AH)";
  const peak = bins.reduce((a, b) => b.reports > a.reports ? b : a);
  document.getElementById("chart-desc").textContent = `Column chart of reports by the author's death date. The largest period is ${peak.lo}–${peak.hi} AH with ${fmt(peak.reports)} reports.`;
  const tb = document.querySelector("#bins-table tbody");
  for (const b of bins) {
    const tr = document.createElement("tr");
    for (const [v, n] of [[`${b.lo}–${b.hi} AH`, 0], [fmt(b.books), 1], [fmt(b.reports), 1]]) {
      const td = document.createElement("td"); td.textContent = v; if (n) td.className = "n"; tr.append(td);
    }
    tb.append(tr);
  }
  if (D.pre_hijra) { const tr = document.createElement("tr"); tr.innerHTML = "<td>before the Hijra (poets)</td><td class=n></td><td class=n></td>"; tr.lastChild.textContent = fmt(D.pre_hijra); tb.prepend(tr); }
  if (D.undated) { const tr = document.createElement("tr"); tr.innerHTML = "<td>author's death unknown</td><td class=n></td><td class=n></td>"; tr.lastChild.textContent = fmt(D.undated); tb.append(tr); }
})();

/* --- waves: one meter per wave --- */
(function () {
  const ul = document.getElementById("waves");
  let prev = 0;
  for (const w of M.waves) {
    const pct = w.pages ? w.pages_done / w.pages : 0;
    const li = document.createElement("li");
    const nm = document.createElement("div"); nm.className = "nm"; nm.textContent = w.label + " ";
    const sp = document.createElement("span");
    sp.textContent = `to ${w.max_death} AH${M.all_books_until && w.max_death > M.all_books_until ? " (books with chains)" : ""} · ${fmt(w.reports)} reports`;
    nm.append(sp);
    const fig = document.createElement("div"); fig.className = "fig num";
    fig.textContent = w.complete ? "100%" : (pct * 100).toFixed(pct > .995 ? 2 : 1) + "%";
    const tr = document.createElement("div"); tr.className = "track";
    tr.setAttribute("role", "meter"); tr.setAttribute("aria-valuemin", 0); tr.setAttribute("aria-valuemax", 100);
    tr.setAttribute("aria-valuenow", (pct * 100).toFixed(1)); tr.setAttribute("aria-label", `${w.label}: ${fmt(w.pages_done)} of ${fmt(w.pages)} pages screened`);
    const f = document.createElement("div"); f.className = "fill"; f.style.width = (pct * 100) + "%"; tr.append(f);
    li.append(nm, fig, tr); ul.append(li);
    prev = w.max_death;
  }
})();

/* --- ascription: ranked horizontal bars --- */
(function () {
  const box = document.getElementById("asc"), total = D.ascription.reduce((s, a) => s + a.n, 0);
  const max = Math.max(...D.ascription.map(a => a.n));
  for (const a of D.ascription) {
    const row = document.createElement("div"); row.className = "hbar"; row.tabIndex = 0;
    const nm = document.createElement("div"); nm.className = "nm"; nm.textContent = a.label;
    const r = document.createElement("div"); r.className = "row";
    const b = document.createElement("div"); b.className = "b"; b.style.width = `calc((100% - 60px) * ${a.n / max})`;
    const v = document.createElement("div"); v.className = "v num"; v.textContent = Math.round(100 * a.n / total) + "%";
    r.append(b, v); row.append(nm, r); box.append(row);
    row.setAttribute("aria-label", `${a.label}, ${a.note}: ${fmt(a.n)} reports, ${(100 * a.n / total).toFixed(1)}%`);
    const show = e => showTip(e, `${fmt(a.n)} reports`, [`${a.label}: ${a.note}`, `${(100 * a.n / total).toFixed(1)}% of all reports`]);
    row.addEventListener("pointermove", show); row.addEventListener("focus", show);
    row.addEventListener("pointerleave", hideTip); row.addEventListener("blur", hideTip);
  }
})();
</script></body></html>"""


# the newest changes, shown under the connect box; keep it to one line and update it with each release
NEWS = """<p class="news"><b>New in 1.5.0 (12 Dec 2026):</b> books with chains up to 500 AH, Muwaṭṭaʾ recensions
restored, narrators identified from Tahdhīb al-Kamāl with every link checked, reports dated by who wrote them down,
and search that ignores prefixes. <a href="/changelog">What changed →</a></p>"""


def home_page(db: str, endpoint: str) -> str:
    data = load(db)
    slim = {k: v for k, v in data.items() if k != "books"}
    return (HOME.replace("__STYLE__", STYLE).replace("__HEADER__", _header("/")).replace("__FOOTER__", FOOTER)
            .replace("__TIP_JS__", TIP_JS).replace("__ENDPOINT__", html.escape(endpoint))
            .replace("__REPORTS__", f"{data['meta']['reports']:,}").replace("__NEWS__", NEWS)
            .replace("__DATA__", _json(slim)))


# --- method ----------------------------------------------------------------------------------------------------

METHOD = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>The method: isnad-cum-matn analysis</title>
<meta name="description" content="How the ICMA reports date a hadith: collecting every chain, finding the common link and testing the wording against the lines of transmission.">
<style>__STYLE__
.doc{max-width:860px}
.doc h1{margin-top:36px}.doc .lead{font-size:19px;color:var(--ink2);margin:0 0 24px}
.doc h2{font-size:23px;margin:40px 0 10px}
.doc p,.doc li{max-width:760px}
.figure{margin-top:8px}.figure .scroll{overflow-x:auto}
#tree{display:block;width:100%;min-width:560px;height:auto}
#tree text{font-size:15px;fill:var(--ink)}#tree .muted{fill:var(--ink2);font-style:italic}#tree .strong{font-weight:700}
#tree .e{stroke:#b6c3bb;stroke-width:2;fill:none}#tree .dive{stroke:#8a968e;stroke-dasharray:6 5}
#tree .n{fill:var(--ink2)}#tree .cl{fill:var(--accent);stroke:var(--surface);stroke-width:3}
#tree .pcl{fill:var(--surface);stroke:var(--accent);stroke-width:3}#tree .comp{fill:var(--brand)}
#tree .dn{fill:var(--surface);stroke:#8a968e;stroke-width:2}
.figure .cap{font-size:14px;color:var(--ink2);margin:10px 0 0}
dl.terms{display:grid;grid-template-columns:200px 1fr;gap:10px 20px;margin:12px 0 0}
dl.terms dt{font-weight:650}dl.terms dd{margin:0;color:var(--ink2)}
ol.steps{list-style:none;counter-reset:s;padding:0;margin:14px 0 0;display:grid;gap:14px}
ol.steps>li{counter-increment:s;position:relative;padding-left:66px;max-width:none}
ol.steps>li::before{content:counter(s);position:absolute;left:22px;top:22px;display:grid;place-items:center;width:30px;height:30px;
 border-radius:50%;background:var(--track);color:var(--brand);font-weight:700}
ol.steps h3{margin:0 0 6px;font-size:18px}ol.steps p{margin:0 0 8px}ol.steps p:last-child{margin-bottom:0}
ol.steps ul{margin:0;padding-left:20px}ol.steps ul li{margin:4px 0}
.ar{font-size:1.08em}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}.two h3{margin:0 0 6px;font-size:17px}.two p{margin:0}
ul.plain{padding-left:20px}ul.plain li{margin:6px 0}
.refs li{margin:6px 0;color:var(--ink2)}
@media (max-width:700px){dl.terms{grid-template-columns:1fr;gap:2px}dl.terms dd{margin-bottom:10px}.two{grid-template-columns:1fr}
 ol.steps>li{padding-left:20px;padding-top:62px}ol.steps>li::before{left:20px;top:20px}.doc h1{font-size:27px}}
</style></head><body>
__HEADER__
<main class="wrap doc">
<h1>The method: isnad-cum-matn analysis</h1>
<p class="lead">Every report on this site follows the same method. It compares the chains of narrators (<i>isnad</i>)
with the wording of the text (<i>matn</i>) to find who first spread a hadith, and when. It dates the wording. It
cannot show whether the event it describes happened.</p>

<section class="card figure" aria-labelledby="fig-h">
  <h2 id="fig-h" style="margin:0 0 4px;font-size:20px">What a bundle of chains looks like</h2>
  <div class="scroll">
  <svg id="tree" viewBox="0 0 700 395" role="img" aria-labelledby="tree-desc">
    <desc id="tree-desc">A schematic chain tree. The Prophet, a Companion and a Successor form a single strand down to
    the common link. The common link has three students, the partial common links, who pass the report to six
    compilers. A separate dashed single strand, a dive, runs from a seventh compiler up to the Companion, avoiding
    the common link.</desc>
    <path class="e" d="M340 30V210M340 210L190 275M340 210V275M340 210L490 275M190 275L135 345M190 275L245 345M340 275L295 345M340 275L385 345M490 275L450 345M490 275L530 345"/>
    <path class="e dive" d="M660 345V90H352"/>
    <circle class="n" cx="340" cy="30" r="7"/><circle class="n" cx="340" cy="90" r="7"/><circle class="n" cx="340" cy="150" r="7"/>
    <circle class="cl" cx="340" cy="210" r="13"/>
    <circle class="pcl" cx="190" cy="275" r="9"/><circle class="pcl" cx="340" cy="275" r="9"/><circle class="pcl" cx="490" cy="275" r="9"/>
    <circle class="dn" cx="660" cy="150" r="6"/><circle class="dn" cx="660" cy="210" r="6"/><circle class="dn" cx="660" cy="275" r="6"/>
    <g class="comp"><rect x="128" y="338" width="14" height="14" rx="3"/><rect x="238" y="338" width="14" height="14" rx="3"/>
    <rect x="288" y="338" width="14" height="14" rx="3"/><rect x="378" y="338" width="14" height="14" rx="3"/>
    <rect x="443" y="338" width="14" height="14" rx="3"/><rect x="523" y="338" width="14" height="14" rx="3"/>
    <rect x="653" y="338" width="14" height="14" rx="3"/></g>
    <text x="322" y="35" text-anchor="end">The Prophet ﷺ</text>
    <text x="322" y="95" text-anchor="end">Companion</text>
    <text x="322" y="155" text-anchor="end">Successor</text>
    <text x="358" y="125" class="muted">single strand</text>
    <text x="362" y="216" class="strong">Common link</text>
    <text x="172" y="280" text-anchor="end">Partial common links</text>
    <text x="646" y="246" text-anchor="end" class="muted">dive</text>
    <text x="400" y="383" text-anchor="middle">Compilers: the authors of the books</text>
  </svg>
  </div>
  <p class="cap">A schematic, not real data. Each report's own chart is drawn the same way, earliest at the top.</p>
</section>

<h2>The terms</h2>
<dl class="terms">
  <dt>Isnad</dt><dd>The chain of narrators: “A told me, from B, from C …”.</dd>
  <dt>Matn</dt><dd>The text of the report itself.</dd>
  <dt>Bundle</dt><dd>All the chains that go back to one Companion or other earliest authority.</dd>
  <dt>Common link</dt><dd>The earliest narrator from whom the chains branch out to several students, who branch again.</dd>
  <dt>Partial common link</dt><dd>A narrator below the common link who passes the report to two or more students.</dd>
  <dt>Single strand</dt><dd>A stretch of chain with one narrator per generation and no branching. It cannot be checked.</dd>
  <dt>Dive</dt><dd>A chain that reaches the Companion by its own single strand, avoiding the common link.</dd>
  <dt>Raising (<i>rafʿ</i>)</dt><dd>Attributing to the Prophet what other chains give as a Companion's or
  Successor's words, or adding the missing link to a <i>mursal</i>.</dd>
  <dt>Spider</dt><dd>A bundle of single strands that meet only at the top. It has no common link and cannot be dated this way.</dd>
</dl>

<h2>The steps</h2>
<ol class="steps">
  <li class="card"><h3>Collect every version</h3>
    <p>The aim is every report of the hadith in the database, weak, late and partial ones included. Leaving
    reports out because of their grading or wording can create or hide a common link.</p>
    <ul><li>Search many wordings of each clause, singular and plural, with and without prefixes.</li>
    <li>Scan every text with a pattern to catch wordings the search missed.</li>
    <li>Find the chains whose text only says <span class="ar" lang="ar">«مثله»</span> or <span class="ar" lang="ar">«نحوه»</span> (“the same”, “similar”), by searching for their narrators.</li>
    <li>Read every candidate before it is included, and record each search with its number of hits.</li></ul></li>
  <li class="card"><h3>Clean the chains</h3>
    <ul><li>Count one transmission once, even if it is printed in two editions or repeated by its author.</li>
    <li>Merge one person written under two names, but keep different people with the same name apart. A split
    name hides a common link; a wrong merge invents one.</li>
    <li>Check the identifications that the conclusions rest on against the printed page.</li>
    <li>Ignore branching among the compilers and their teachers, which only shows who collected the report.</li></ul></li>
  <li class="card"><h3>Find the common link</h3>
    <p>Each bundle is read from the top down. Usually a single strand comes first, then branching. The common link
    is the earliest narrator with several students who are themselves partial common links. Branches carried by a
    single chain do not count on their own. A bundle that is only a spider is not dated.</p>
    <p><b>Dives</b> are checked in two places. Inside a bundle, a single strand that avoids the common link is
    flagged, with where it joins, how late it appears, and whether it passes a narrator who sits below the
    common link in the other chains (a swapped teacher or a dropped link). Across bundles, a small bundle with
    another Companion is compared with the big one: a shared narrator at or below its common link, or wording
    copied from one of its lines, marks a dive that changed the Companion.</p></li>
  <li class="card"><h3>Compare the wording along the lines</h3>
    <p>This is what separates ICMA from studying the chains alone. The text is split into elements, and a table
    shows which chains carry which element, grouped by the student of the common link they run through.</p>
    <ul><li>If each line has its own wording around a shared core, the transmission is real and the core goes back
    to the common link.</li>
    <li>If the wording is identical everywhere, or random across the lines, the chains may have been copied or
    attached to the text later.</li>
    <li>A late chain whose wording matches another line exactly was probably borrowed: the sign of a dive.</li></ul></li>
  <li class="card"><h3>Test the raising of the chain</h3>
    <p>Chains can grow backwards: a Successor's saying is later given to a Companion, then to the Prophet, and a
    chain that skipped the Companion acquires one (Schacht, Juynboll). Versions that stop at a Companion or
    a Successor (<i>mawqūf</i>, <i>maqṭūʿ</i>) or reach the Prophet without the link above (<i>mursal</i>)
    are put in the same tree, and the form of every chain is counted line by line, like the wording.</p>
    <ul><li>Attribution to the Prophet in several independent lines goes back at least to the common link.</li>
    <li>Attribution to the Prophet in one line only was probably added in that line, by its partial common link
    or later.</li></ul></li>
  <li class="card"><h3>Reconstruct and date</h3>
    <p>The common link's version is what several independent lines share. Elements found in one line belong to
    that line. The reconstructed version existed by the common link's death, and where he and his students
    worked shows where it spread.</p></li>
  <li class="card"><h3>Look beyond the common link</h3>
    <p>Scholars read the common link in two ways, and a report gives both when the evidence does not decide:</p>
    <div class="two"><div><h3>Juynboll</h3><p>The common link usually originated or first spread the wording. The single strand above him cannot be verified.</p></div>
    <div><h3>Motzki, Schoeler, Görke</h3><p>The common link can be a real collector who heard it from the person he names, when evidence supports it.</p></div></div>
    <p style="margin-top:10px">Such evidence: independent bundles with different Companions whose reconstructed cores agree, two
    common links in one bundle, typical rather than identical differences, or outside context such as a Qurʾānic
    verse or an early legal debate.</p></li>
</ol>

<h2>Who does what</h2>
<p>The connector runs no AI. It searches the database, builds the chain trees and draws the page. The judgement
(which reports belong to the hadith, which names are one person, where the common link is, what the wording
shows) is made by Claude following these steps. Every claim in a report cites the chains it rests on, and every
chain links to its page in al-Maktaba al-Shāmila, so a reader can check it.</p>

<h2>Limits</h2>
<ul class="plain">
  <li><b>Coverage.</b> __COVERAGE__ Later works that quote early chains (Ibn ʿAsākir, al-Ḍiyāʾ al-Maqdisī), early
  books, recensions and parts missing from Shāmila, and chains the extraction missed can add a partial common link.
  <a href="/books">Every book and how much of it was screened →</a></li>
  <li><b>Extraction.</b> The chains were split into narrators automatically from the printed books, page by page.
  They contain some misreadings, missing links and wrong name completions, and the marfūʿ / mawqūf labels come
  from the same step. The chains a conclusion depends on are read again, with their Shāmila page.</li>
  <li><b>Identifications.</b> About two thirds of the names in the chains are matched to a narrator of
  al-Mizzī’s <i>Tahdhīb al-Kamāl</i> by rule: by a name only one entry carries, or by the teacher and student next
  to it. All spellings of one matched narrator are one node. Bare names (Sufyān, Ḥammād) are often left open and
  decided in each report. Links whose two narrators are not in each other’s teacher and student lists, or whose
  death years are too far apart, are flagged for checking: a dropped link or a wrong identification.</li>
  <li><b>Who wrote it down.</b> A report is dated by the person who put it in writing. Some books were compiled
  or written down after their author (al-<i>Mudawwana</i> by Saḥnūn, the <i>Masāʾil</i> of Aḥmad by his students),
  and some carry additions by a later transmitter (ʿAbd Allāh b. Aḥmad’s additions to the Musnad). Those reports
  are dated by the compiler or the transmitter. Modern collections of an early scholar’s sayings are left out.</li>
  <li><b>Dates.</b> Narrators’ death years come from Ibn Ḥajar’s <i>Taqrīb</i>, matched to each Tahdhīb entry,
  or from Claude’s knowledge of the biographical works. Check them where an exact year matters.</li>
  <li><b>Few chains.</b> A hadith with fewer than about three independent chains cannot be dated this way; the
  report says so.</li>
  <li><b>What it dates.</b> ICMA dates a wording to a person and a period. It does not prove the event, and on its
  own it does not prove that the common link heard the report from the person he names.</li>
</ul>

<h2>Further reading</h2>
<ul class="refs">
  <li>Juynboll, G.H.A. <i>Encyclopedia of Canonical Ḥadīth</i>. Leiden: Brill, 2007.</li>
  <li>Motzki, H. “Dating Muslim Traditions: A Survey.” <i>Arabica</i> 52 (2005): 204–253.</li>
  <li>Motzki, H. (ed.). <i>The Biography of Muḥammad: The Issue of the Sources</i>. Leiden: Brill, 2000.</li>
  <li>Görke, A. “Eschatology, History, and the Common Link: A Study in Methodology.” In H. Berg (ed.), <i>Method and Theory in the Study of Islamic Origins</i>. Leiden: Brill, 2003, 179–208.</li>
  <li>Schoeler, G. <i>Charakter und Authentie der muslimischen Überlieferung über das Leben Mohammeds</i>. Berlin: de Gruyter, 1996.</li>
  <li>Cook, M. “Eschatology and the Dating of Traditions.” <i>Princeton Papers in Near Eastern Studies</i> 1 (1992): 23–47.</li>
  <li>Pavlovitch, P. <i>The Formation of the Islamic Understanding of Kalāla in the Second Century AH</i>. Leiden: Brill, 2016.</li>
</ul>
<p class="small">The working version of this method, with the commands Claude uses, is
<a href="https://github.com/moe2239/icma-skill/blob/main/.claude/skills/icma-report/reference/methodology.md">methodology.md</a> on GitHub.
<a href="/r/niyyat">See it applied in the example report →</a></p>
</main>
__FOOTER__
</body></html>"""


def method_page(db: str) -> str:
    meta = load(db)["meta"]
    waves = meta.get("waves", [])
    last = max((w["max_death"] for w in waves), default=None)
    open_ = [w for w in waves if not w.get("complete") and w["pages"] and w["pages_done"] < w["pages"]]
    if last is None:
        coverage = "Only the screened books are covered."
    else:
        full = meta.get("all_books_until", last)
        coverage = (f"The database holds {meta['reports']:,} reports from every book of al-Maktaba al-Shāmila by "
                    f"authors who died up to {full} AH" +
                    (f", and the books that transmit with chains by authors who died {full + 1}–{last} AH"
                     if last > full else "") + f" (built {meta.get('built', '?')}).")
        if open_:
            coverage += " Still being screened: " + ", ".join(
                f"{w['label']} ({100 * w['pages_done'] / w['pages']:.1f}% of pages)" for w in open_) + "."
        else:
            coverage += " Every page of those books was screened."
    return (METHOD.replace("__STYLE__", STYLE).replace("__HEADER__", _header("/method")).replace("__FOOTER__", FOOTER)
            .replace("__COVERAGE__", html.escape(coverage)))


# --- books table -----------------------------------------------------------------------------------------------

BOOKS = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Books in the ICMA database</title>
<style>__STYLE__
h1{margin-top:34px}
.filters{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:18px 0 12px}
.filters input,.filters select{font:inherit;font-size:15px;padding:8px 10px;border:1px solid var(--line);border-radius:9px;background:var(--surface);color:var(--ink)}
.filters input{flex:1 1 280px;min-width:200px}
.filters .count{color:var(--ink2);font-size:14px;margin-left:auto}
.tablewrap{background:var(--surface);border:1px solid var(--line);border-radius:14px;overflow:auto;max-height:75vh}
table{border-collapse:separate;border-spacing:0;width:100%;font-size:14.5px}
th,td{padding:8px 12px;border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}
thead th{position:sticky;top:0;background:var(--surface);z-index:1;font-weight:600;white-space:nowrap;cursor:pointer;user-select:none}
thead th[aria-sort=ascending]::after{content:" ▲";font-size:10px}thead th[aria-sort=descending]::after{content:" ▼";font-size:10px}
tbody tr:hover{background:var(--hover)}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
td.t{font-size:15.5px;min-width:240px}td.t a{text-decoration:none}td.t a:hover{text-decoration:underline}
td.a{color:var(--ink2);min-width:160px}
.pg{display:flex;align-items:center;gap:10px;min-width:170px}
.pg .track{flex:1;height:8px;border-radius:4px;background:var(--track);overflow:hidden;min-width:60px}
.pg .fill{height:100%;background:var(--accent);border-radius:4px}
.pg .p{font-variant-numeric:tabular-nums;font-size:13.5px;color:var(--ink2);width:52px;text-align:right}
.st{white-space:nowrap;font-size:13.5px}
.dl{margin-top:12px;font-size:14px;color:var(--ink2)}
</style></head><body>
__HEADER__
<main class="wrap">
<h1>Books in the database</h1>
<p class="sub">Every book in the four waves, with how many of its pages have been read and how many hadith reports
were found. Titles link to the book on al-Maktaba al-Shāmila. Books with no reports were screened but contain no
hadith with a chain.</p>
<div class="filters" role="search">
  <input id="q" type="search" placeholder="Search title or author (Arabic)…" aria-label="Search title or author">
  <select id="wave" aria-label="Wave"><option value="">All waves</option></select>
  <select id="status" aria-label="Status"><option value="">Any status</option><option value="done">Fully screened</option>
    <option value="part">Partly screened</option><option value="none">Not screened yet</option></select>
  <select id="cat" aria-label="Category"><option value="">All categories</option></select>
  <span class="count" id="count" aria-live="polite"></span>
</div>
<div class="tablewrap"><table id="t"><thead><tr>
  <th data-k="title">Title</th><th data-k="author">Author</th><th data-k="death" class="n">Died (AH)</th>
  <th data-k="wave" class="n">Wave</th><th data-k="pct">Pages screened</th><th data-k="reports" class="n">Reports</th>
</tr></thead><tbody></tbody></table></div>
<p class="dl">Download the list: <a href="/books.csv">CSV</a> · <a href="/books.json">JSON</a></p>
</main>
__FOOTER__
<script>
const BOOKS = __DATA__;
const fmt = n => n.toLocaleString("en-US");
const norm = s => (s || "").normalize("NFKD").replace(/[\\u064B-\\u065F\\u0670\\u0640]/g, "").replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه").toLowerCase();
for (const b of BOOKS) { b.pct = b.pages ? b.done / b.pages : 0; b.key = norm(b.title + " " + (b.author || "")); }
const waves = [...new Set(BOOKS.map(b => b.wave))].sort(), cats = [...new Set(BOOKS.map(b => b.category).filter(Boolean))].sort();
for (const w of waves) document.getElementById("wave").append(new Option("Wave " + w, w));
for (const c of cats) document.getElementById("cat").append(new Option(c, c));
let sortK = "death", sortDir = 1;
const tbody = document.querySelector("#t tbody");
function cell(tr, text, cls) { const td = document.createElement("td"); if (cls) td.className = cls; td.textContent = text; tr.append(td); return td; }
function render() {
  const q = norm(document.getElementById("q").value.trim()), w = document.getElementById("wave").value,
        st = document.getElementById("status").value, c = document.getElementById("cat").value;
  const rows = BOOKS.filter(b => (!q || b.key.includes(q)) && (!w || String(b.wave) === w) && (!c || b.category === c) &&
    (!st || (st === "done" ? b.pct >= 1 : st === "none" ? b.done === 0 : b.done > 0 && b.pct < 1)));
  rows.sort((a, b) => { const x = a[sortK] ?? "", y = b[sortK] ?? ""; return (x < y ? -1 : x > y ? 1 : 0) * sortDir || a.id - b.id; });
  tbody.replaceChildren();
  const frag = document.createDocumentFragment();
  for (const b of rows) {
    const tr = document.createElement("tr");
    const t = cell(tr, "", "t"); t.dir = "auto";
    const a = document.createElement("a"); a.href = "https://shamela.ws/book/" + b.id; a.textContent = b.title; a.target = "_blank"; a.rel = "noopener"; t.append(a);
    cell(tr, b.author || "", "a").dir = "auto";
    cell(tr, b.death == null ? "" : b.death > 0 ? b.death : (-b.death) + " BH", "n"); cell(tr, b.wave, "n");
    const pg = cell(tr, ""); const d = document.createElement("div"); d.className = "pg";
    const track = document.createElement("div"); track.className = "track"; track.title = `${fmt(b.done)} of ${fmt(b.pages)} pages`;
    const fill = document.createElement("div"); fill.className = "fill"; fill.style.width = (b.pct * 100) + "%"; track.append(fill);
    const p = document.createElement("span"); p.className = "p"; p.textContent = b.pct >= 1 ? "100%" : b.done ? (b.pct * 100).toFixed(b.pct > .99 ? 1 : 0) + "%" : "–";
    d.append(track, p); pg.append(d);
    pg.setAttribute("aria-label", `${fmt(b.done)} of ${fmt(b.pages)} pages screened`);
    cell(tr, fmt(b.reports), "n");
    frag.append(tr);
  }
  tbody.append(frag);
  const reps = rows.reduce((s, b) => s + b.reports, 0);
  document.getElementById("count").textContent = `${fmt(rows.length)} books · ${fmt(reps)} reports`;
  for (const th of document.querySelectorAll("thead th")) th.setAttribute("aria-sort", th.dataset.k === sortK ? (sortDir > 0 ? "ascending" : "descending") : "none");
}
for (const th of document.querySelectorAll("thead th")) th.onclick = () => {
  if (sortK === th.dataset.k) sortDir = -sortDir; else { sortK = th.dataset.k; sortDir = ["reports", "pct"].includes(sortK) ? -1 : 1; }
  render();
};
for (const id of ["q", "wave", "status", "cat"]) document.getElementById(id).addEventListener("input", render);
const params = new URLSearchParams(location.search);
if (params.get("q")) document.getElementById("q").value = params.get("q");
if (params.get("wave")) document.getElementById("wave").value = params.get("wave");
render();
</script></body></html>"""


def books_page(db: str) -> str:
    books = [{k: b[k] for k in ("id", "title", "author", "death", "category", "wave", "pages", "done", "reports")}
             for b in load(db)["books"]]
    return (BOOKS.replace("__STYLE__", STYLE).replace("__HEADER__", _header("/books")).replace("__FOOTER__", FOOTER)
            .replace("__DATA__", _json(books)))


def books_csv(db: str) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["shamela_id", "title", "author", "death_ah", "category", "wave", "pages", "pages_screened", "reports",
                "url"])
    for b in load(db)["books"]:
        w.writerow([b["id"], b["title"], b["author"], b["death"], b["category"], b["wave"], b["pages"], b["done"],
                    b["reports"], f"https://shamela.ws/book/{b['id']}"])
    return "﻿" + out.getvalue()  # BOM so Excel opens the Arabic correctly


# --- changelog -------------------------------------------------------------------------------------------------

REPO = Path(__file__).resolve().parent.parent
CHANGELOG_MD = REPO / "CHANGELOG.md"
VERSION_FILE = REPO / ".claude" / "skills" / "icma-report" / "VERSION"


def _inline(text: str) -> str:
    """Escape a line of Markdown and turn `code`, **bold** and [links](url) into HTML."""
    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*)\)",
                  lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', out)


def markdown(md: str) -> str:
    """The small part of Markdown the changelog uses: headings, paragraphs and nested '-' lists whose items may
    run on over indented lines."""
    out: list[str] = []
    para: list[str] = []
    lists: list[int] = []  # indent of each open <ul>; each one has an open <li>

    def close_para():
        if para:
            out.append(f"<p>{_inline(' '.join(para))}</p>")
            para.clear()

    def close_lists(to: int = -1):
        while lists and lists[-1] > to:
            lists.pop()
            out.append("</li></ul>")

    for raw in md.splitlines():
        line = raw.rstrip()
        indent = len(line) - len(line.lstrip(" "))
        body = line.strip()
        if not body:
            close_para()
            continue
        head = re.match(r"(#{1,4})\s+(.*)", body)
        item = re.match(r"[-*]\s+(.*)", body)
        if head and indent == 0:
            close_para(), close_lists()
            level = len(head.group(1))
            slug = re.sub(r"[^0-9a-z.]+", "-", head.group(2).lower()).strip("-").split("-")[0]
            out.append(f'<h{level} id="v{html.escape(slug)}">{_inline(head.group(2))}</h{level}>' if level == 2
                       else f"<h{level}>{_inline(head.group(2))}</h{level}>")
        elif item:
            close_para()
            close_lists(indent)
            if lists and lists[-1] == indent:
                out.append("</li><li>")
            else:
                lists.append(indent)
                out.append("<ul><li>")
            out.append(_inline(item.group(1)))
        elif lists and indent > 0:
            out.append(" " + _inline(body))
        else:
            close_lists()
            para.append(body)
    close_para(), close_lists()
    return "\n".join(out)


def latest_change() -> tuple[str, str]:
    """The newest changelog heading, e.g. ('1.5.0', '2026-12-12')."""
    try:
        m = re.search(r"^## (\S+) \(([^)]+)\)", CHANGELOG_MD.read_text(encoding="utf-8"), re.M)
    except OSError:
        m = None
    return (m.group(1), m.group(2)) if m else ("", "")


CHANGES = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>What changed: ICMA hadith analysis</title>
<meta name="description" content="Every change to the ICMA skill, the connector and the hadith database.">
<style>__STYLE__
.doc{max-width:860px}.doc>h1{margin-top:36px}.doc .lead{font-size:19px;color:var(--ink2);margin:0 0 24px}
.log h2{font-size:23px;margin:38px 0 8px;padding-top:18px;border-top:1px solid var(--line)}
.log h2:first-child{border-top:0;padding-top:0;margin-top:8px}
.log p,.log li{max-width:780px}.log ul{padding-left:22px;margin:6px 0 12px}.log li{margin:3px 0}
</style></head><body>
__HEADER__
<main class="wrap doc">
<h1>What changed</h1>
<p class="lead">Every change to the skill, this connector and the hadith database, newest first. The connector always
runs the latest version; in Claude Code, <code>setup_db.py</code> tells you when your copy is behind.
Databases are on the <a href="https://github.com/moe2239/icma-skill/releases">releases page</a>.</p>
<section class="card log">
__LOG__
</section>
</main>
__FOOTER__
</body></html>"""


def changelog_page() -> str:
    text = CHANGELOG_MD.read_text(encoding="utf-8") if CHANGELOG_MD.exists() else ""
    first = text.find("\n## ")
    log = markdown(text[first + 1:] if first >= 0 else text)
    return (CHANGES.replace("__STYLE__", STYLE).replace("__HEADER__", _header("/changelog"))
            .replace("__FOOTER__", FOOTER).replace("__LOG__", log))


# --- versions of a report --------------------------------------------------------------------------------------

DATED = re.compile(r"^(.+)-(\d{4}-\d{2}-\d{2})$")




def report_versions(reports: Path, rid: str) -> list[dict]:
    """The versions of a report: the live one at /r/<base> and the older ones kept at /r/<base>-YYYY-MM-DD.
    Each folder may hold a meta.json with its date and a note (skill and database version)."""
    m = DATED.match(rid)
    base = m.group(1) if m and (reports / m.group(1) / "index.html").exists() else rid
    found = []
    for folder in [reports / base, *reports.glob(f"{base}-????-??-??")]:
        if not (folder / "index.html").exists():
            continue
        try:
            meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
        d = DATED.match(folder.name)
        day = meta.get("date") or (d.group(2) if d else "")
        found.append({"id": folder.name, "date": day, "note": meta.get("note", ""), "latest": folder.name == base})
    found.sort(key=lambda v: (v["latest"], v["date"]), reverse=True)
    return found if len(found) > 1 else []


VERSION_BAR = """<div id="icma-versions" style="font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;background:#1f4d3a;color:#fff;padding:8px 16px;display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center">
<label for="icma-version" style="font-weight:600">Version of this report</label>
<select id="icma-version" onchange="location.href='/r/'+this.value" style="font:inherit;padding:3px 6px;border-radius:6px;border:0">__OPTIONS__</select>
__OLD__<a href="/changelog" style="color:#cfe9da;margin-left:auto">What changed →</a></div>"""


def version_bar(versions: list[dict], rid: str) -> str:
    def label(v):
        day = v["date"] and _day(v["date"])
        text = (day or v["id"]) + (" (latest)" if v["latest"] else "")
        return text + (f" · {v['note']}" if v["note"] else "")
    options = "".join(f'<option value="{html.escape(v["id"])}"{" selected" if v["id"] == rid else ""}>'
                      f'{html.escape(label(v))}</option>' for v in versions)
    latest = next(v for v in versions if v["latest"])
    old = "" if rid == latest["id"] else (
        f'<span>An older version, kept for comparison. <a href="/r/{html.escape(latest["id"])}" '
        f'style="color:#fff;font-weight:600">See the latest →</a></span>')
    return VERSION_BAR.replace("__OPTIONS__", options).replace("__OLD__", old)


def _day(iso: str) -> str:
    try:
        y, mo, d = (int(x) for x in iso.split("-"))
        return f"{d} {['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][mo - 1]} {y}"
    except (ValueError, IndexError):
        return iso
