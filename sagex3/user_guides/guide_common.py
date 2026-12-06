"""Shared look for the step-by-step guides made on 6 Dec (Estimate -> Sage X3, Tracker Sage X3): the same CSS as the
other Sage X3 guides (make_x3_search_guide.py), screenshots embedded as JPEG so each file can be emailed."""
import base64
import datetime as dt
import html
import io
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None

TODAY = dt.date.today().strftime("%-d %B %Y")

CSS = """
:root{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--gb:#e3f4e8;--a:#a06400;--ab:#fff1c7;--r:#b42318}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff8d84}}
:root[data-theme="dark"]{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff8d84}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}
a{color:#1d5fa8}
header{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}
.w{max-width:1040px;margin:0 auto;padding:0 16px}header .w{padding-top:24px;padding-bottom:20px}
.brand{color:var(--y);font-weight:800;font-size:12px}h1{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}
.sub{color:#d2d4d0;margin:0}main.w{padding-top:22px;padding-bottom:40px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}
h2{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}h3{font-size:15px;margin:12px 0 4px}
.n{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}
.where{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}
figure{margin:12px 0 4px}figure img{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}
figure.narrow img{max-width:460px}
figcaption{color:var(--muted);font-size:13px;margin-top:6px}ul,ol{margin:6px 0 0 20px;padding:0}li{margin:3px 0}
table{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}th,td{border-top:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}
th{background:var(--ink);color:#fff;font-weight:600}.tw{overflow-x:auto}
.state{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}
.state div{border:1px solid var(--line);border-radius:10px;padding:10px 12px}.state .t{display:block;font-weight:700}
.ok{border-top:4px solid var(--g)!important}.next{border-top:4px solid var(--a)!important}.later{border-top:4px solid var(--muted)!important}
.pill{display:inline-block;border-radius:99px;padding:0 8px;font-size:12px;font-weight:800}
.p-ok{background:var(--gb);color:var(--g)}.p-no{background:#fdecea;color:var(--r)}.p-w{background:var(--ab);color:var(--a)}
@media (max-width:700px){.state{grid-template-columns:1fr}}
.muted{color:var(--muted)}code{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:13px;white-space:nowrap}
footer{color:var(--muted);font-size:13px;padding:0 16px 30px}
@page{size:A4;margin:12mm}
@media print{body{background:#fff;font-size:12.5px}.card{break-inside:avoid;border:0;padding:0 0 10px}figure{break-inside:avoid}
  header,th,.n,.pill{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""


def img(folder, name, width=1600):
    p = Path(folder) / name
    if Image is None:
        return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()
    im = Image.open(p).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def fig(folder, name, cap, alt, narrow=False):
    return (f'<figure{" class=narrow" if narrow else ""}><img src="{img(folder, name, 900 if narrow else 1600)}" '
            f'alt="{html.escape(alt)}"><figcaption>{cap}</figcaption></figure>')


def page(title, h1, sub, body, footer):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title><style>{CSS}</style></head>'
            f'<body><header><div class="w"><div class="brand">we.are.sdi · Sage X3</div><h1>{h1}</h1><p class="sub">{sub} '
            f'{TODAY}.</p></div></header><main class="w">{body}</main><footer class="w">{footer} · {TODAY}</footer></body></html>')
