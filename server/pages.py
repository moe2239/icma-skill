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
import sqlite3
from pathlib import Path

ASCRIPTION = {  # key in the database -> (label, explanation)
    "marfu": ("Marfūʿ", "attributed to the Prophet ﷺ"),
    "mawquf": ("Mawqūf", "a Companion's saying or deed"),
    "maqtu": ("Maqṭūʿ", "a Successor's or later authority's saying"),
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
:root{color-scheme:light;--bg:#f5f7f5;--surface:#ffffff;--ink:#17231c;--ink2:#56645b;--ink3:#7b877f;--line:#e2e8e4;
 --brand:#1f4d3a;--brand-ink:#ffffff;--accent:#1d8558;--track:#d3ebdd;--hover:#eef5f0;--code:#eef3f0;--shadow:0 1px 2px rgba(0,0,0,.05)}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0f1512;--surface:#17201b;--ink:#e7eee9;--ink2:#a5b3aa;--ink3:#7f8d84;
 --line:#2a3630;--brand:#173a2c;--brand-ink:#e7eee9;--accent:#3fa877;--track:#24392d;--hover:#1e2a23;--code:#22302a;--shadow:none}}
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
    links = [("/", "Home"), ("/books", "Books"), ("/r/niyyat", "Example report"),
             ("https://github.com/moe2239/icma-skill", "GitHub")]
    nav = "".join(f'<a href="{u}"{" aria-current=page" if u == active else ""}>{t}</a>' for u, t in links)
    return f'<header class="top"><div class="wrap"><a class="name" href="/">ICMA hadith analysis</a><nav>{nav}</nav></div></header>'


FOOTER = """<footer><div class="wrap">This server only searches the database and builds the report pages; the analysis
is done by Claude in your own chat. Report pages are public to anyone with the link. Texts from
<a href="https://shamela.ws">al-Maktaba al-Shāmila</a>. Code MIT, data CC BY 4.0 ·
<a href="https://github.com/moe2239/icma-skill">GitHub</a> ·
<a href="https://www.youtube.com/@MuhammadfromGOD">YouTube @MuhammadfromGOD</a></div></footer>"""


# --- homepage --------------------------------------------------------------------------------------------------

HOME = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ICMA hadith analysis for Claude</title>
<meta name="description" content="Isnad-cum-matn analysis of any hadith in Claude, on __REPORTS__ screened hadith reports from the early collections.">
<style>__STYLE__
.hero{padding:44px 0 26px}
.hero .lead{font-size:19px;color:var(--ink2);max-width:700px;margin:0 0 22px}
.connect{display:flex;flex-wrap:wrap;gap:14px;align-items:center}
.endpoint{display:flex;align-items:center;gap:0;border:1px solid var(--line);border-radius:10px;background:var(--surface);overflow:hidden}
.endpoint code{background:none;font-size:16px;padding:10px 14px}
.endpoint button{border:0;border-left:1px solid var(--line);background:var(--hover);color:var(--ink);font:inherit;font-size:14px;padding:10px 14px;cursor:pointer}
.endpoint button:hover{background:var(--track)}
.steps{margin:14px 0 0;padding-left:20px;color:var(--ink2)}.steps li{margin:3px 0}
.figures{display:grid;grid-template-columns:1.4fr repeat(4,1fr);gap:14px;margin:8px 0 18px}
.figures .card{padding:18px 20px}
.figures .label{font-size:14px;color:var(--ink2)}
.figures .value{font-size:28px;font-weight:650;line-height:1.15;margin-top:4px}
.figures .heroval{font-size:52px;font-weight:700;line-height:1.05;margin-top:6px}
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
.hbar{display:grid;grid-template-columns:200px 1fr;align-items:center;gap:12px;margin:0 0 12px;outline:none}
.hbar .nm{font-size:15px;line-height:1.25}.hbar .nm span{display:block;font-size:12.5px;color:var(--ink2)}
.hbar .row{display:flex;align-items:center;gap:8px}
.hbar .b{height:20px;background:var(--accent);border-radius:0 4px 4px 0;min-width:2px}
.hbar .v{font-size:14px;font-weight:600;white-space:nowrap}
.hbar:hover .b,.hbar:focus .b{filter:brightness(1.15)}.hbar:focus-visible{outline:2px solid var(--ink);outline-offset:3px;border-radius:4px}
.how{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:18px}
.how h3{margin:0 0 6px;font-size:17px}.how p{margin:0;color:var(--ink2);font-size:15px}
@media (max-width:860px){.figures{grid-template-columns:1fr 1fr}.figures .hero-card{grid-column:1/3}.grid2,.how{grid-template-columns:1fr}h1{font-size:28px}}
</style></head><body>
__HEADER__
<main class="wrap">
<section class="hero">
  <h1>Trace a hadith back to the person who first spread it</h1>
  <p class="lead">Ask Claude for an isnad-cum-matn analysis (ICMA) of any hadith. It searches every chain in a screened
  database of the early collections, finds the common link and the partial common links, compares the wordings,
  and gives you a page with the ICMA chart and a presentation of how the hadith came to be.</p>
  <div class="connect">
    <div class="endpoint"><code id="ep">__ENDPOINT__</code><button type="button" id="copy">Copy</button></div>
    <a href="/r/niyyat">See an example report →</a>
  </div>
  <ol class="steps">
    <li>In Claude Desktop or claude.ai, open <b>Settings → Connectors</b> and choose <b>Add custom connector</b>.</li>
    <li>Name it <b>ICMA</b> and paste the address above.</li>
    <li>Ask: <i>Make an ICMA report of «إنما الأعمال بالنيات».</i> Nothing to install, no key.</li>
  </ol>
</section>

<section aria-label="The database in numbers">
  <div class="figures">
    <div class="card hero-card"><div class="label">Hadith reports with their chains</div><div class="heroval" id="f-reports"></div></div>
    <div class="card"><div class="label">Complete chains</div><div class="value" id="f-full"></div></div>
    <div class="card"><div class="label">Attributed to the Prophet ﷺ</div><div class="value" id="f-marfu"></div></div>
    <div class="card"><div class="label">Books with reports</div><div class="value" id="f-books"></div></div>
    <div class="card"><div class="label">Narrator links</div><div class="value" id="f-links"></div></div>
  </div>
  <p class="small">Database built <span id="f-built"></span>. Every report was read page by page from the
  hadith-bearing books of al-Maktaba al-Shāmila and split into its chain of narrators and its text.
  <a href="/books">See every book and how much of it was screened →</a></p>
</section>

<section class="card" style="margin-top:22px">
  <h2>Where the reports come from</h2>
  <p class="sub">Reports by the death date of the book's author, in 20-year periods. The database is screened in four
  waves, each covering authors up to a cut-off year.</p>
  <svg id="chart" role="img" aria-labelledby="chart-desc"><desc id="chart-desc"></desc></svg>
  <details><summary>Show as a table</summary><table class="data" id="bins-table"><thead><tr>
    <th>Authors who died</th><th class="n">Books</th><th class="n">Reports</th></tr></thead><tbody></tbody></table></details>
</section>

<div class="grid2">
  <section class="card">
    <h2>Screening progress</h2>
    <p class="sub">Share of each wave's pages that have been read.</p>
    <ul class="meters" id="waves"></ul>
  </section>
  <section class="card">
    <h2>Who the reports go back to</h2>
    <p class="sub">The last authority in each chain, as classified during screening.</p>
    <div class="hbars" id="asc"></div>
  </section>
</div>

<section class="how">
  <div class="card"><h3>1 · Collect</h3><p>Claude searches every wording of the hadith, including chains that only say
  «مثله» or «نحوه», and keeps the full and partial reports.</p></div>
  <div class="card"><h3>2 · Analyse</h3><p>The chains are drawn as a tree. Claude merges spellings of one narrator,
  finds the common link and partial common links, and tests the texts line by line.</p></div>
  <div class="card"><h3>3 · Present</h3><p>You get a page with the ICMA chart, a step-by-step presentation, the
  wording compared, and every source linked to its page on Shamela.</p></div>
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
    sp.textContent = `authors d. ${prev ? (prev + 1) + "–" + w.max_death : "by " + w.max_death} AH · ${fmt(w.books)} books · ${fmt(w.reports)} reports`;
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
    const note = document.createElement("span"); note.textContent = a.note; nm.append(note);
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


def home_page(db: str, endpoint: str) -> str:
    data = load(db)
    slim = {k: v for k, v in data.items() if k != "books"}
    return (HOME.replace("__STYLE__", STYLE).replace("__HEADER__", _header("/")).replace("__FOOTER__", FOOTER)
            .replace("__TIP_JS__", TIP_JS).replace("__ENDPOINT__", html.escape(endpoint))
            .replace("__REPORTS__", f"{data['meta']['reports']:,}").replace("__DATA__", _json(slim)))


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
