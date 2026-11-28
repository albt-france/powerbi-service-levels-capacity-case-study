"""PDF kit (same look as the earlier case studies): 1600 x 900 px pages, #F4F4F2 background, flat white cards (1px #E1E0D9 border,
8px radius, no shadow), title = conclusion, source tag in each card, 3-zone footer, Segoe UI, rendered by Edge headless.

render() also:
  * measures every .page / .grid / .card / .kpi in the browser and lists those whose content overflows
    (clipped text or charts); the build FAILS if any overflows (set ALLOW_OVERFLOW=1 to bypass while drafting);
  * empties the PDF metadata;
  * writes data/output/pdf_checks.json (pages, overflow list).
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
from pathlib import Path

from common import AI, FOOT, OUT, RAW, SITE, PDF_NAME  # noqa: F401  (AI re-exported for the Methods page)

EDGE_CANDIDATES = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                   r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]
BUILD = RAW / "report_build"
BLUE, GREY, RED, GRID, MUTED, INK, ORANGE = "#2A78D6", "#A3A19A", "#D03B3B", "#E1E0D9", "#52514E", "#0B0B0B", "#EB6834"

CSS = """
@page { size: 1600px 900px; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font-family: 'Segoe UI', Arial, sans-serif; color: #0B0B0B; background: #F4F4F2; }
.page { width: 1600px; height: 900px; padding: 28px 44px 20px; display: flex; flex-direction: column; page-break-after: always; overflow: hidden; background: #F4F4F2; }
header { display: flex; justify-content: space-between; align-items: flex-start; gap: 30px; }
h1 { font-size: 25px; margin: 0 0 5px; font-weight: 700; line-height: 1.15; max-width: 1340px; }
.sub { margin: 0; color: #52514E; font-size: 14.5px; max-width: 1340px; }
.tags { display: flex; gap: 6px; }
.tag, .ctag { font-size: 12px; font-weight: 700; letter-spacing: .08em; padding: 5px 10px; border-radius: 4px; white-space: nowrap; color: #52514E; }
.ctag { position: absolute; top: 8px; right: 10px; font-size: 9.5px; padding: 2px 6px; }
.tag-public, .ctag-public { background: #E3EEFB; color: #1C5CAB; } .tag-simulated, .ctag-simulated { background: #FBE9E0; color: #9A3B12; } .tag-overview { color: #52514E; background: #E8E7E2; }
main { flex: 1; display: flex; flex-direction: column; gap: 12px; margin-top: 12px; min-height: 0; }
footer { display: flex; justify-content: space-between; gap: 20px; font-size: 11px; color: #898781; margin-top: 8px; }
.card { position: relative; background: #FFFFFF; border: 1px solid #E1E0D9; border-radius: 8px; padding: 11px 15px; min-height: 0; overflow: hidden; }
.card h2 { font-size: 15.5px; margin: 0 0 5px; padding-right: 90px; }
.card p, .card li { font-size: 13px; line-height: 1.38; margin: 3px 0; color: #2B2A27; }
.card ul, .card ol { padding-left: 18px; margin: 4px 0; }
.fig { padding: 8px 10px 6px; }
.fig { display: flex; flex-direction: column; } .fig figure { flex: 1; min-height: 0; height: auto; }
.fig h2 { margin-bottom: 2px; } .grid3.tall { flex: 1.7 !important; }
.p0 .card p, .p0 .card li { font-size: 16px !important; } .kn li { font-size: 15px !important; margin: 6px 0; } code { font-size: 12px; }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; flex: 1; min-height: 0; }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
.grid4.fill { flex: 1; min-height: 0; }
.grid-2-1 { display: grid; grid-template-columns: 1.75fr 1fr; gap: 12px; flex: 1; min-height: 0; }
.grid-1-1-1 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; flex: 1; min-height: 0; }
.stack { display: flex; flex-direction: column; gap: 12px; min-height: 0; }
figure { margin: 0; height: 100%; display: flex; flex-direction: column; }
figure img { width: 100%; flex: 1; min-height: 0; object-fit: contain; }
figcaption { font-size: 11px; color: #52514E; margin-top: 3px; }
.tile .label { font-size: 12px; font-weight: 700; color: #52514E; letter-spacing: .04em; }
.tile .big { font-size: 38px; font-weight: 700; margin: 2px 0; color: #0B0B0B; }
.tile p { font-size: 13px; color: #52514E; }
.auto { flex: 0 0 auto !important; } .tall { flex: 1.25 !important; }
.qs li { font-size: 14.5px !important; margin: 8px 0; } .reco li { font-size: 13.3px !important; margin: 5px 0; }
table { border-collapse: collapse; width: 100%; font-size: 12.5px; }
th { text-align: left; color: #52514E; font-weight: 600; border-bottom: 1px solid #E1E0D9; padding: 4px 6px; }
td { border-bottom: 1px solid #EFEEE9; padding: 4px 6px; vertical-align: top; }
table.small, .small, .small li { font-size: 12px !important; }
.note { font-size: 11px !important; color: #6B6A65 !important; }
.facts li { font-size: 13px !important; margin: 5px 0; }
.p0 .card p, .p0 .card li { font-size: 15px !important; line-height: 1.45; } .p0 .qs li { font-size: 16.5px !important; margin: 12px 0; }
.p0 .card h2 { font-size: 18px; } .p0 .tile p { font-size: 14px !important; } .p0 .note { font-size: 12.5px !important; }
table.ai { font-size: 14px; } table.ai td, table.ai th { padding: 7px 7px; }
.stack .card li, .stack .card p { font-size: 13.5px !important; }
.st { font-size: 10.5px; font-weight: 700; padding: 2px 6px; border-radius: 3px; }
.st-pass { background: #E1F4EC; color: #0E7A52; } .st-warn { background: #FFF1D6; color: #8A5A00; } .st-fail { background: #FBE3E3; color: #A32626; }
.p0 .qs li { font-size: 19px !important; margin: 18px 0; } .p0 .reco li { font-size: 16.5px !important; margin: 11px 0; }
.p6 .card li, .p6 .card p, .p6 td { font-size: 15px !important; line-height: 1.45; } .p6 .card li { margin: 8px 0; }
"""
TAG = {"pub": '<span class="tag pub">PUBLIC DATA</span>', "sim": '<span class="tag sim">SIMULATED</span>',
       "mix": '<span class="tag mix">PUBLIC + SIMULATED</span>', "ill": '<span class="tag ill">ILLUSTRATIVE</span>', "": ""}

# Runs in the browser before the DOM is dumped: lists every box whose content is taller or wider than the box.
PROBE = """<script>(function(){var bad=[],pages=[].slice.call(document.querySelectorAll('.page'));
[].forEach.call(document.querySelectorAll('.page,main,.grid3,.grid4,.grid-2-1,.grid-1-1-1,.stack,.card'),function(el){
 if(el.scrollHeight>el.clientHeight+2||el.scrollWidth>el.clientWidth+2){var pg=el.closest('.page');
  var h=el.querySelector('h1,h2');bad.push({page:pages.indexOf(pg),box:el.className,
  title:(h?h.textContent:'').slice(0,80),over_px:Math.max(el.scrollHeight-el.clientHeight,el.scrollWidth-el.clientWidth)});}});
var pre=document.createElement('pre');pre.id='__overflow';pre.textContent=JSON.stringify(bad);document.body.appendChild(pre);})();</script>"""


def svg(fig) -> str:
    """Matplotlib figure -> inline SVG (text stays text: sharp and searchable)."""
    import matplotlib.pyplot as plt  # noqa: PLC0415
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", transparent=True)
    plt.close(fig)
    s = buf.getvalue()
    return s[s.find("<svg"):]


def setup_matplotlib() -> None:
    import matplotlib  # noqa: PLC0415
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415
    plt.rcParams.update({"font.family": "Segoe UI", "font.size": 8.5, "svg.fonttype": "none", "axes.spines.top": False,
                         "axes.spines.right": False, "axes.edgecolor": "#999999", "axes.labelcolor": "#444444",
                         "xtick.color": "#444444", "ytick.color": "#444444"})


def page(n: int, title: str, sub: str, tags: list[str], body: str, sources: str, last: int = 6) -> str:
    """Bank-reference layout: title = conclusion (top left), page tags (top right), body, 3-zone footer."""
    tg = "".join(f'<div class="tag tag-{x.lower().split()[0]}">{x}</div>' for x in tags)
    return (f'<section class="page"><header><div><h1>{title}</h1><p class="sub">{sub}</p></div><div class="tags">{tg}</div></header>'
            f'<main>{body}</main><footer><span>{sources}</span><span>{FOOT}</span><span>{n} / {last}</span></footer></section>')


def card(inner: str, cls: str = "", tag: str | None = None) -> str:
    """tag: 'PUBLIC DATA', 'SIMULATED', 'PUBLIC SAMPLE DATA' … shown in the card's top-right corner (every chart has one)."""
    tg = f'<span class="ctag ctag-{tag.lower().split()[0]}">{tag}</span>' if tag else ""
    return f'<div class="card {cls}">{tg}{inner}</div>'


def img(src: str, tag: str, title: str = "", cap: str = "") -> str:
    h = f"<h2>{title}</h2>" if title else ""
    c = f"<figcaption>{cap}</figcaption>" if cap else ""
    return card(f'{h}<figure><img src="{src}"/>{c}</figure>', "fig", tag)


def tile(label: str, value: str, text: str, tag: str) -> str:
    return card(f'<div class="label">{label}</div><div class="big">{value}</div><p>{text}</p>', "tile", tag)


def table(cols: list[str], rows: list[list], cls: str = "small") -> str:
    return (f'<table class="{cls}"><tr>' + "".join(f"<th>{c}</th>" for c in cols) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in rows) + "</table>")


def _edge() -> str:
    for c in EDGE_CANDIDATES:
        if Path(c).exists():
            return c
    raise SystemExit("Microsoft Edge not found: install it or set EDGE_CANDIDATES")


def render(pages: list[str], title: str, expected_pages: int = 7) -> Path:
    from pypdf import PdfReader, PdfWriter  # noqa: PLC0415

    BUILD.mkdir(parents=True, exist_ok=True)
    out = SITE / "report" / PDF_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(pages)
    html = f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head><body>{body}</body></html>'
    src = (BUILD / "report.html").resolve()
    src.write_text(html, encoding="utf-8")
    edge = _edge()

    # 1) overflow probe (same page size as print: 1600 x 900 px)
    probe = (BUILD / "probe.html").resolve()
    probe.write_text(html.replace("</body>", PROBE + "</body>"), encoding="utf-8")
    dom = subprocess.run([edge, "--headless=new", "--disable-gpu", "--window-size=1600,900", "--virtual-time-budget=3000",
                          "--dump-dom", "file:///" + str(probe).replace("\\", "/")],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    m = re.search(r'<pre id="__overflow">(.*?)</pre>', dom, re.S)
    overflow = json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&")) if m else None

    # 2) print
    tmp = (BUILD / "report_raw.pdf").resolve()
    subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw",
                    f"--print-to-pdf={tmp}", "file:///" + str(src).replace("\\", "/")], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rd, wr = PdfReader(str(tmp)), PdfWriter()
    for pg in rd.pages:
        wr.add_page(pg)
    wr.add_metadata({"/Producer": "", "/Creator": "", "/Title": "", "/Author": "", "/Subject": "", "/Keywords": ""})
    with open(out, "wb") as f:
        wr.write(f)

    checks = {"pages": len(rd.pages), "expected_pages": expected_pages,
              "overflow": overflow if overflow is not None else "probe failed"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pdf_checks.json").write_text(json.dumps(checks, indent=1), encoding="utf-8")
    print(f"saved {out.relative_to(SITE.parent)}: {len(rd.pages)} pages")
    problems = []
    if len(rd.pages) != expected_pages:
        problems.append(f"{len(rd.pages)} pages instead of {expected_pages} (a page spilled over: shorten its content)")
    if overflow is None:
        problems.append("overflow probe failed (Edge --dump-dom returned nothing)")
    elif overflow:
        for o in overflow:
            problems.append(f"overflow page {o['page']} [{o['box']}] '{o['title']}' by {o['over_px']} px")
    if problems:
        print("PDF PROBLEMS:\n  " + "\n  ".join(problems))
        if not os.environ.get("ALLOW_OVERFLOW"):
            raise SystemExit(1)
    return out
