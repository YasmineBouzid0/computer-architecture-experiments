#!/usr/bin/env python3
"""
Assemble the final Colab report.

1. Reads report/report.md.
2. Replaces each '> _**[FILL IN — auto-generated: `report/_tables/NAME.md`]**_' line
   with the corresponding generated table (produced by analyze.py), if present.
3. Renders a self-contained, print-ready report/report.html (embeds figures as
   base64 so the single file is portable).

To get report.pdf: open report.html in a browser and "Save as PDF" (A4, default
margins). If you have pandoc + a LaTeX engine you can instead run:
    pandoc report/report.md -o report/report.pdf --resource-path=report:figures

Dependencies: markdown  (pip install markdown)
"""
from __future__ import annotations
import base64
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT_DIR = os.path.join(HERE, "..", "report")
TABLES_DIR = os.path.join(REPORT_DIR, "_tables")
FIGS_DIR = os.path.join(HERE, "..", "figures")
MD = os.path.join(REPORT_DIR, "report.md")
HTML = os.path.join(REPORT_DIR, "report.html")

CSS = """
body{font:11pt/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
     max-width:820px;margin:2.2em auto;padding:0 1.2em;color:#111}
h1{font-size:1.9em;border-bottom:2px solid #333;padding-bottom:.2em}
h2{font-size:1.4em;margin-top:1.6em;border-bottom:1px solid #ccc;padding-bottom:.15em}
h3{font-size:1.15em;margin-top:1.2em}
code{background:#f4f4f4;padding:.1em .3em;border-radius:3px;font-size:.92em}
pre{background:#f6f8fa;padding:.8em 1em;border-radius:6px;overflow:auto;border:1px solid #e5e5e5}
pre code{background:none;padding:0}
table{border-collapse:collapse;margin:1em 0;font-size:.92em;width:100%}
th,td{border:1px solid #ccc;padding:.4em .6em;text-align:left}
th{background:#f0f0f0}
img{max-width:100%;height:auto;display:block;margin:1em auto;border:1px solid #eee}
blockquote{color:#8a6d00;background:#fff8e1;border-left:4px solid #ffc107;
           margin:1em 0;padding:.4em 1em;border-radius:0 4px 4px 0}
@media print{body{margin:0;max-width:none}h2{page-break-after:avoid}
             table,img,pre{page-break-inside:avoid}}
"""


def inline_tables(text: str) -> str:
    """Replace FILL-IN pointers to generated tables with the table content."""
    pat = re.compile(r"^> _\*\*\[FILL IN — auto-generated: `report/_tables/([\w.]+)`\]\*\*_\s*$",
                     re.MULTILINE)

    def repl(m: "re.Match[str]") -> str:
        name = m.group(1)
        path = os.path.join(TABLES_DIR, name)
        if os.path.exists(path):
            with open(path) as f:
                return f.read().rstrip()
        return m.group(0)  # leave the placeholder if the table isn't generated yet

    return pat.sub(repl, text)


def embed_images(html: str) -> str:
    """Turn <img src="../figures/x.png"> into base64 data URIs for a portable file."""
    def repl(m: "re.Match[str]") -> str:
        src = m.group(1)
        fname = os.path.basename(src)
        path = os.path.join(FIGS_DIR, fname)
        if os.path.exists(path):
            with open(path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
            return f'<img src="data:image/png;base64,{b64}" alt="{fname}">'
        return (f'<p style="color:#b00"><em>[figure {fname} not generated yet — '
                f'run analyze.py]</em></p>')

    return re.sub(r'<img[^>]*src="[^"]*?([^"/]+\.png)"[^>]*>',
                  lambda m: repl(re.match(r'.*?([^"/]+\.png)', m.group(0))) or m.group(0),
                  html)


def main() -> int:
    try:
        import markdown
    except ImportError:
        print("Install the 'markdown' package: pip install markdown", file=sys.stderr)
        return 1
    if not os.path.exists(MD):
        print("report.md not found at", MD, file=sys.stderr)
        return 1
    with open(MD) as f:
        text = f.read()
    text = inline_tables(text)
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc", "sane_lists"])
    body = embed_images(body)
    html = (f"<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>Colab GPU vs TPU — report</title><style>{CSS}</style></head>"
            f"<body>{body}</body></html>")
    with open(HTML, "w") as f:
        f.write(html)
    print("Wrote", os.path.normpath(HTML))
    print("Open it in a browser and 'Save as PDF' to produce report.pdf.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
