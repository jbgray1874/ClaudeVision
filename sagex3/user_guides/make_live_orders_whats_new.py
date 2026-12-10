import base64, html, sys
from pathlib import Path
D = Path(sys.argv[1]); OUT = Path(sys.argv[2])
img = lambda n: "data:image/png;base64," + base64.b64encode((D / n).read_bytes()).decode()
def fig(n, cap, alt):
    return (f'<figure><img src="{img(n)}" alt="{html.escape(alt)}"><figcaption>{cap}</figcaption></figure>')
B = lambda n: f'<span class="b">{n}</span>'
page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Live Orders - what's new on WO Suggestions</title>
<style>
:root{{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--blue:#2563eb;color-scheme:light}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}}
.w{{max-width:1040px;margin:0 auto;padding:0 20px}}header .w{{padding-top:24px;padding-bottom:20px}}
.brand{{color:var(--y);font-weight:800;font-size:12px}}h1{{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}}
.sub{{color:#d2d4d0;margin:0}}main.w{{padding-top:22px;padding-bottom:40px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}}
.n{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}}
.b{{display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;background:var(--blue);color:#fff;font-weight:700;font-size:11.5px;vertical-align:1px}}
.where{{background:#f7f7f4;border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
.where b{{white-space:nowrap}}figure{{margin:12px 0 4px}}figure img{{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}}
figcaption{{color:var(--muted);font-size:13px;margin-top:6px}}.q{{background:#fff8d6;border:1px solid #efd77a}}
ol.steps{{margin:6px 0 0 18px;padding:0}}ol.steps li{{margin:3px 0}}.muted{{color:var(--muted)}}footer{{color:var(--muted);font-size:13px;padding:0 20px 30px}}
kbd{{border:1px solid #c9cac6;border-bottom-width:2px;border-radius:4px;padding:0 5px;font:12px Consolas,monospace;background:#fff}}
@media print{{body{{background:#fff}}.card{{break-inside:avoid;border:0;padding:0 0 10px}}header{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · Production</div><h1>Live Orders: what's new on WO Suggestions</h1>
<p class="sub">Your seven points from 30 November, where to see each one, with screenshots. Updated 1 December 2026.</p></div></header>
<main class="w">
<section class="card"><h2>Before you start</h2>
<ol class="steps"><li>Open <b>SDI Intelligence</b> (<b>https://sdi-app01.sdi.local:8443</b>) and choose <b>Live Orders</b> from the menu.</li>
<li>Press <kbd>Ctrl</kbd> + <kbd>F5</kbd> once, so your browser loads the new version.</li>
<li>Everything below is on the <b>WO Suggestions</b> tab, except the dashboard tiles, which are on <b>Overview</b> (both circled).</li></ol>
{fig("0_tabs.png", "The Live Orders page: the <b>Overview</b> and <b>WO Suggestions</b> tabs are circled.", "Live Orders tabs with Overview and WO Suggestions circled")}
</section>
<section class="card"><h2>The new columns at a glance</h2>
<p>The numbers in blue match the points below.</p>
{fig("1_wo_suggestions_columns.png", f"WO Suggestions: {B(1)} SO loaded, {B(2)} Loaded by, {B(3)} Live order date, {B(4)} Drawing, {B(5)} Comments.", "WO Suggestions table with five columns numbered")}
</section>
<section class="card"><h2><span class="n">1</span> When the order was loaded</h2>
<div class="where">Where: the <b>SO loaded</b> column {B(1)}, right after "Sales order".</div>
<p>The date the sales order was entered in Sage X3, to help spot odd suggestions and check jobs are loaded to the dates given.</p></section>
<section class="card"><h2><span class="n">2</span> Who loaded it</h2>
<div class="where">Where: the <b>Loaded by</b> column {B(2)}, next to SO loaded.</div>
<p>The Sage X3 user who entered the sales order. If this column is empty, Sage X3 isn't giving us that detail yet. James is chasing it.</p></section>
<section class="card"><h2><span class="n">3</span> "Suggested start" is now "Live order date"</h2>
<div class="where">Where: the <b>Live order date</b> column {B(3)}.</div>
<p>Same date as before: the sales order's due date less the 14-day lead time. It shows in red if it has already passed.</p></section>
<section class="card"><h2><span class="n">4</span> Drawing number</h2>
<div class="where">Where: the <b>Drawing</b> column {B(4)}, right after "Part".</div></section>
<section class="card"><h2><span class="n">5</span> Comments, e.g. "don't raise"</h2>
<div class="where">Where: the yellow <b>✎ Comments</b> column {B(5)}, at the far right.</div>
<ol class="steps"><li>Click the comment cell on the line.</li><li>Type your comment, for example "Don't raise – customer cancelling".</li>
<li>Press <kbd>Enter</kbd> to save (<kbd>Esc</kbd> to cancel). The first time, it asks your name once.</li></ol>
{fig("3_comment_typing.png", "Typing a comment on the third line.", "Typing a comment in the Comments column")}
<p>Everyone sees it straight away. Point at the cell to see who wrote it and when. It stays with the line (sales order and part) after every refresh.</p>
{fig("4_comment_saved.png", "Saved: pointing at the cell shows who wrote it and when.", "A saved comment with its author and time")}</section>
<section class="card"><h2><span class="n">6</span> The dashboard now counts the suggestions too</h2>
<div class="where">Where: the <b>Overview</b> tab, the two tiles circled below.</div>
<p>Before, one tile counted works orders only, so it said 0 while WO Suggestions had lines with no BOM or route. Now there are two:
"works orders: no BOM / route" and "suggestions: no BOM / route".</p>
{fig("2_overview_tiles.png", "Overview: the two no-BOM / no-route tiles are circled.", "Overview tiles with the two no-BOM tiles circled")}</section>
<section class="card"><h2><span class="n">+</span> In the spreadsheet too</h2>
<div class="where">Where: <b>📂 Workbooks</b> (top of the page) → the latest workbook → the <b>WO Suggestions</b> sheet.</div>
<p>It has the same <b>SO Created</b>, <b>SO Loaded By</b>, Live order date, Drawing No and <b>Comments</b> columns. Type comments on the page, not in the spreadsheet:
the spreadsheet is a copy made at each refresh.</p>
{fig("5_workbook.png", "The workbook's WO Suggestions sheet (some columns hidden for the picture).", "Workbook WO Suggestions sheet")}</section>
<section class="card q"><h2><span class="n">7</span> A question for you: OS in Shops</h2>
<p>What does <b>OS</b> mark in the Access report? Is it work sent out to a subcontractor? Sage X3 doesn't have an outsourced work centre yet,
so we need to know what to look for before we can show it. Please reply to James.</p></section>
</main>
<footer class="w">The screenshots use sample data (made-up parts and orders), so the numbers on your screen will differ. Live Orders reads Sage X3;
it never changes anything in it.</footer></body></html>"""
OUT.write_text(page, encoding="utf-8")
print(OUT, round(OUT.stat().st_size / 1024), "KB")
