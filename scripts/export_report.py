"""Publish the saved outputs of the trusted lab notebook without running it."""
import base64
from html import escape
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import mistune
import nbformat

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = mistune.create_markdown(plugins=["table"])
# Start new print pages at these narrative boundaries.
BREAKS = {"System Architecture", "AI Inference Service", "Experimental Methodology",
          "Throughput", "Request-Level Latency Distribution", "Tail Latency Investigation",
          "Resource Utilization", "Engineering Trade-offs", "Conclusions"}

CSS = """
* {box-sizing:border-box}
body {margin:auto;max-width:840px;padding:4%;color:#334155;font:16px/1.52 Arial,sans-serif}
h1,h2,h3,strong,th {color:#172554}
h1,h2,h3 {line-height:1.14;break-after:avoid;margin:1em 0 .48em}
h1 {font-size:2.35em;letter-spacing:-.035em}
h2 {font-size:1.55em}
h3 {font-size:1.16em;color:#08766e}
h1,.start {border-top:4px solid #0d9488;border-image:linear-gradient(90deg,#0d9488 33%,#2563eb 33% 66%,#7c3aed 66%) 1;padding-top:.65em}
hr {border:0;border-top:1px solid #cbd5e1}
p,ul {margin:.62em 0}
ul {padding-left:1.35em}
li::marker {color:#2563eb}
table {border-collapse:collapse;width:100%;margin:1em 0;font-size:.89em;line-height:1.25;
       font-variant-numeric:tabular-nums;break-inside:avoid;text-align:left}
td,th {padding:.48em .6em;border-bottom:1px solid #dbe3ee;overflow-wrap:anywhere}
.incidents tr > :first-child {width:23mm;white-space:nowrap;overflow-wrap:normal}
thead,tr:nth-child(even) {background:#f1f5f9}
.dataframe td,.dataframe thead th {text-align:right}
.dataframe th:first-child {text-align:left}
img {display:block;width:100%;height:auto;margin:1em auto;break-inside:avoid}
.result {white-space:pre-line;background:#effaf8;border-left:3px solid #0d9488;padding:.55em 1em;break-inside:avoid}
@page {size:A4;margin:15mm 16mm}
@media print {
 body {padding:0;font-size:10.4pt;line-height:1.34;print-color-adjust:exact}
 .start {break-before:page;margin-top:0}
 h1 {margin-top:0}
 img {max-height:69mm;object-fit:contain;margin:2mm auto}
 img.arch {max-height:137mm}
 table {font-size:9pt;margin:2.5mm 0}
 td,th {padding:1.05mm 1.2mm}
 p,ul {margin:2mm 0}

 /* Reserve space for interpretation on the two densest A4 pages. */
 .service,.resources {font-size:10pt;line-height:1.23;break-before:page}
 .service .start,.resources .start {break-before:auto;padding-top:2mm}
 .service h3,.service h2:not(.start) {margin:3mm 0 1.5mm}
 .service p,.resources p {margin:1.2mm 0}
 .service table,.resources table {margin:1.5mm 0;line-height:1.16}
 .service :is(td,th),.resources :is(td,th) {padding:.55mm 1.2mm}
 .resources img {max-height:59mm}
 .interpretation {break-inside:avoid}
}
"""


def dataframe(html):
    # Keep row spans, merge pandas' separate index heading into the column row.
    table = ET.fromstring(html[html.index("<table"):html.index("</table>")+8])
    table.attrib.pop("border", None)
    head = table.find("thead")
    head[0].attrib.clear()
    if len(head) == 2:
        for column, index in zip(head[0], head[1]):
            if index.text:
                column.text = index.text
        head.remove(head[1])
    for th in table.iter("th"):
        th.attrib.pop("valign", None)
        label = (th.text or "").replace("_", " ")
        for key, unit in [(" mib", " (MiB)"), (" ms", " (ms)"),
                          (" pct", " (%)"), (" rps", " (req/s)")]:
            label = label.removesuffix(key) + unit if label.endswith(key) else label
        th.text = label[:1].upper() + label[1:].replace("rss", "RSS")
        if th.text.startswith("Vm "):
            th.text = "VM " + th.text[3:]
    if head[0][0].text == "Mode" and head[0][1].text == "Native":
        head[0][0].text = "Metric"
    return ET.tostring(table, encoding="unicode", method="html")


def render():
    notebook = nbformat.read(ROOT / "technical_report.ipynb", as_version=4)
    nbformat.validate(notebook)
    asset = ROOT / "assets/architecture_diagram.png"
    if not asset.exists():
        asset = ROOT / "assets/architecture.svg"
    mime = "png" if asset.suffix == ".png" else "svg+xml"
    encoded = base64.b64encode(asset.read_bytes()).decode()
    parts = []
    charts = 0
    heading = ""
    for cell in notebook.cells:
        if cell.cell_type == "markdown":
            # Repository references stay readable even in an offline copy.
            source = re.sub(r"(?<!!)\[([^]]+)\]\((?:docs|results|scripts)/[^)]*\)", r"\1", cell.source)
            html = re.sub(
                r'src="assets/(?:architecture_diagram\.png|architecture\.svg)"',
                f'class="arch" src="data:image/{mime};base64,{encoded}"',
                MARKDOWN(source),
            )
            for level, title in re.findall(r"<(h[123])>(.*?)</h[123]>", html):
                heading = title
                if title in BREAKS:
                    html = html.replace(f"<{level}>{title}", f'<{level} class="start">{title}')
            if heading == "Diagnostic Investigations":
                html = html.replace("<table>", '<table class="incidents">')
            parts.append(html)
        elif cell.cell_type == "code":
            if cell.execution_count is None:
                raise ValueError("Execute the notebook before exporting")
            for output in cell.outputs:
                data = output.get("data", {})
                if "image/png" in data:
                    charts += 1
                    png = "".join(data["image/png"].split())
                    parts.append(f'<img alt="{heading}, figure {charts}" src="data:image/png;base64,{png}">')
                elif "text/html" in data:
                    parts.append(dataframe(data["text/html"]))
                elif output.get("name") == "stdout":
                    parts.append(f'<p class="result">{escape(output.text.strip())}</p>')
                else:
                    raise ValueError("Unexpected notebook output. Check execution before publication.")
    body = "\n".join(parts)
    if charts != 7 or body.count('class="arch"') != 1 or body.count("<table") != 10:
        raise ValueError("Expected architecture, seven charts and ten tables")
    # Wrap the two dense pages and keep each final summary with its commentary.
    for title, following, name, summary in [
        ("AI Inference Service", "Experimental Methodology", "service", '<table class="dataframe">'),
        ("Resource Utilization", "Engineering Trade-offs", "resources", '<p class="result">'),
    ]:
        start = body.index(f'<h2 class="start">{title}</h2>')
        end = body.index(f'<h2 class="start">{following}</h2>', start)
        notes = body.index(summary, start, end)
        body = (body[:start] + f'<section class="{name}">' + body[start:notes]
                + '<div class="interpretation">' + body[notes:end] + '</div></section>' + body[end:])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Infrastructure &amp; Diagnostics Lab</title>
<style>{CSS}</style></head><body><main>{body}</main></body></html>
"""


if __name__ == "__main__":
    (ROOT / "technical_report.html").write_text(render(), encoding="utf-8")
